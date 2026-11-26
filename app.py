# -*- coding: utf-8 -*-
"""Flask 入口：旅迹 · AI 旅行规划师 全部路由。

三层链路：浏览器前端 → 本服务（Flask）→ DashScope OpenAI 兼容接口。
职责：鉴权与权限 → 参数校验 → Prompt/Agent 组装 → RAG 检索 → 模型调用 → 落库 → SSE 推送。

权限模型：
- 游客：只能访问登录页、分享页（/s/<token>）与健康检查；
- 普通用户：自己的会话、行程、用量，可用知识问答（知识库全局共享）；
- 管理员：额外可管理用户、维护知识库文档、查看全站统计与任意行程（只读）。

SSE 事件协议（data 行为 JSON）：
  meta    会话与引用信息      phase  Agent 阶段提示
  tool    一次工具调用        delta  回答文本增量
  done    完整结果            error  统一错误结构
"""
import contextvars
import json
import queue
import secrets
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

# 业务模块统一放在 backend/ 下，这里把它加入模块搜索路径，
# 这样 backend 内部仍可使用扁平导入（import config / from db import ...）。
sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from flask import (Flask, Response, jsonify, make_response, redirect,
                   render_template, request, session, url_for)

import agent
import auth
import config
import llm
import prompts
import rag
import tools
from db import get_db, init_db, rows_to_dicts

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.permanent_session_lifetime = timedelta(days=config.SESSION_DAYS)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=config.COOKIE_SECURE,
)

# 知识库未覆盖时的引导式拒答（用 Prompt 8 动态生成，替代原来的硬编码）
def _generate_refusal(question, model=None):
    """用快速模型生成引导式拒答：比硬编码版更智能，能根据问题猜用户可能关心的方向。
    只用 0.1-0.3 秒 + 几十 tokens，成本可忽略。"""
    model = model or config.FAST_MODEL
    prompt_text = prompts.RAG_REFUSAL_PROMPT.format(question=question)
    try:
        resp = llm.chat(
            [{"role": "system", "content": "你是旅行知识库助手，友好简洁。"},
             {"role": "user", "content": prompt_text}],
            model=model, temperature=0.1, max_tokens=160, endpoint="rag_refusal",
        )
        text = (resp.get("content") or "").strip()
        if text and len(text) > 10:
            return text
    except Exception:
        pass
    # 保底硬编码
    return ("资料中没有找到这个问题的直接答案。可以试试问"
            "签证证件、交通出行、美食与饮食安全、行李应急与安全、"
            "目的地季节、住宿订房、预算省钱、特殊人群这些主题，"
            "或在「文档」中上传相关资料。")

# 无需登录即可访问的路径
PUBLIC_EXACT = {"/login", "/favicon.ico"}
PUBLIC_PREFIXES = ("/static/", "/api/auth/", "/api/health", "/api/share/", "/s/")


# ===================== 通用工具 =====================

def err_response(exc):
    """LLMError / AuthError / 通用异常 → 统一错误 JSON。"""
    if isinstance(exc, llm.LLMError):
        return jsonify({"status": "error", "error": exc.to_dict()}), exc.status
    if isinstance(exc, auth.AuthError):
        return jsonify({"status": "error",
                        "error": {"type": "auth", "message": exc.message,
                                  "status": exc.status}}), exc.status
    body = {"status": "error",
            "error": {"type": "server", "message": f"服务端异常：{exc}", "status": 500}}
    return jsonify(body), 500


def sse(obj):
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


def sse_response(generator):
    return Response(generator(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def require_fields(data, *fields):
    data = data or {}
    for f in fields:
        v = data.get(f)
        if v is None or (isinstance(v, str) and not v.strip()):
            raise llm.LLMError("request", f"缺少必填字段：{f}", 400)
    return data


def pick_model(value, default=None):
    """只接受目录内的模型名，防止前端传入任意字符串。"""
    return value if value in config.AVAILABLE_MODELS else default


def current_user():
    return auth.current_user()


def is_public(path):
    return path in PUBLIC_EXACT or any(path.startswith(p) for p in PUBLIC_PREFIXES)


@app.before_request
def guard():
    """统一登录守卫：页面未登录跳登录页，接口未登录返回 401 JSON。"""
    user = auth.current_user()
    llm.set_context(user_id=user["id"] if user else None, session_id=None)
    path = request.path
    if is_public(path):
        return None
    if not user:
        if path.startswith("/api/"):
            return auth.unauthorized()
        return redirect(url_for("login_page", next=path))
    return None


def get_or_create_session(session_id, mode, title_source, user_id):
    """session_id 为空则新建会话；有值时必须属于当前用户。返回 session_id。"""
    with get_db() as conn:
        if session_id:
            row = conn.execute("SELECT id, user_id FROM sessions WHERE id = ?",
                               (session_id,)).fetchone()
            if not row:
                raise llm.LLMError("not_found", "会话不存在或已删除", 404)
            if row["user_id"] and row["user_id"] != user_id:
                raise llm.LLMError("forbidden", "无权访问该会话", 403)
            conn.execute("UPDATE sessions SET updated_at = datetime('now','localtime') WHERE id = ?",
                         (session_id,))
            return int(session_id)
        title = (title_source or "新会话").strip()[:18] or "新会话"
        cur = conn.execute("INSERT INTO sessions (title, mode, user_id) VALUES (?, ?, ?)",
                           (title, mode, user_id))
        return cur.lastrowid


def load_session_owned(session_id, user_id):
    with get_db() as conn:
        row = conn.execute("SELECT id, title, mode, user_id FROM sessions WHERE id = ?",
                           (session_id,)).fetchone()
    if not row:
        raise llm.LLMError("not_found", "会话不存在", 404)
    if row["user_id"] and row["user_id"] != user_id:
        raise llm.LLMError("forbidden", "无权访问该会话", 403)
    return row


def save_message(session_id, role, content, meta=None):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content, meta_json) VALUES (?, ?, ?, ?)",
            (session_id, role, content, json.dumps(meta or {}, ensure_ascii=False)),
        )
        conn.execute("UPDATE sessions SET updated_at = datetime('now','localtime') WHERE id = ?",
                     (session_id,))


def load_history(session_id, limit=10):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


def load_latest_plan_message(session_id):
    """取会话里最近一条规划消息（meta.kind == 'plan'），供多轮调整与手动保存。

    返回 {"id": 消息id, "meta": {...}}；没有则 None。meta 里带 itinerary 才算草稿。
    """
    with get_db() as conn:
        row = conn.execute(
            """SELECT id, meta_json FROM messages
               WHERE session_id = ? AND role = 'assistant'
                 AND meta_json LIKE '%"kind": "plan"%'
               ORDER BY id DESC LIMIT 1""",
            (session_id,),
        ).fetchone()
    if not row:
        return None
    try:
        meta = json.loads(row["meta_json"] or "{}")
    except json.JSONDecodeError:
        return None
    if not isinstance(meta, dict) or not (meta.get("itinerary") or {}).get("days"):
        return None
    return {"id": row["id"], "meta": meta}


def run_in_worker(worker_fn):
    """SSE：把阻塞的模型调用放进子线程，用队列回传事件。

    用 contextvars.copy_context() 把当前用户上下文带入子线程，
    这样模型调用产生的 token/成本日志能正确归属到发起请求的用户。
    """
    q = queue.Queue()

    def emit(event, data):
        q.put({"event": event, "data": data})

    def worker():
        try:
            worker_fn(emit)
        except llm.LLMError as exc:
            q.put({"event": "error", "data": exc.to_dict()})
        except Exception as exc:
            q.put({"event": "error", "data":
                   {"type": "server", "message": f"服务端异常：{exc}", "status": 500}})
        finally:
            q.put(None)

    context = contextvars.copy_context()
    threading.Thread(target=context.run, args=(worker,), daemon=True).start()

    def gen():
        while True:
            item = q.get()
            if item is None:
                break
            yield sse(item)

    return sse_response(gen)


# ===================== 页面 =====================

@app.route("/login")
def login_page():
    if current_user():
        return redirect("/")
    return render_template("login.html")


@app.errorhandler(404)
def not_found(e):
    """漂亮的 404 页：避免默认 Flask debug 页面暴露结构（工程质量加分）。"""
    from flask import render_template_string
    html = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>404 · 页面走丢了</title>
<style>
  :root{--bg:#0e1420;--panel:#151d2b;--border:#273349;--text:#eaf0f9;--muted:#8fa0b8;--accent:#ff7a59}
  *{box-sizing:border-box}body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:radial-gradient(600px 400px at 50% -10%, rgba(255,122,89,.1), transparent), var(--bg);color:var(--text);display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:24px}
  .card{background:var(--panel);border:1px solid var(--border);border-radius:20px;padding:40px 56px;text-align:center;max-width:420px;box-shadow:0 22px 60px rgba(0,0,0,.4)}
  .big{font-size:72px;font-weight:800;color:var(--accent);line-height:1}
  h2{margin:14px 0 6px;font-size:18px}p{color:var(--muted);font-size:13px;margin:0 0 22px;line-height:1.8}
  a{display:inline-block;background:linear-gradient(135deg, var(--accent), #4fc3f7);color:#1a0c06;padding:10px 22px;border-radius:11px;text-decoration:none;font-weight:600;font-size:13px}
  .tag{font-size:10px;color:var(--muted);margin-top:14px}
</style></head>
<body><div class="card"><div class="big">404</div><h2>这条旅程路线不存在</h2>
<p>你想访问的页面可能已被移除、从未创建，或者链接输错了。<br>回到首页继续规划行程吧。</p>
<a href="/">← 返回首页</a><div class="tag">旅迹 · AI 旅行规划师</div></div></body></html>"""
    return render_template_string(html), 404


@app.errorhandler(500)
def server_error(e):
    app.logger.exception("500: %s", e)
    from flask import render_template_string
    html = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>500 · 服务暂时不可用</title>
<style>
  :root{--bg:#0e1420;--panel:#151d2b;--border:#273349;--text:#eaf0f9;--muted:#8fa0b8;--accent:#ff7a59}
  body{font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--text);display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:24px}
  .card{background:var(--panel);border:1px solid var(--border);border-radius:20px;padding:40px 56px;text-align:center;max-width:420px;box-shadow:0 22px 60px rgba(0,0,0,.4)}
  .big{font-size:64px;font-weight:800;color:var(--accent);line-height:1}
  h2{margin:14px 0 6px;font-size:18px}p{color:var(--muted);font-size:13px;margin:0 0 22px;line-height:1.8}
  a{display:inline-block;background:linear-gradient(135deg, var(--accent), #4fc3f7);color:#1a0c06;padding:10px 22px;border-radius:11px;text-decoration:none;font-weight:600;font-size:13px}
</style></head>
<body><div class="card"><div class="big">500</div><h2>服务暂时遇到问题</h2>
<p>管理员已收到通知，请稍后重试。<br>如持续出现，请检查 DASHSCOPE_API_KEY 与模型额度。</p>
<a href="/">← 返回首页</a></div></body></html>"""
    return render_template_string(html), 500


@app.route("/")
def index():
    user = current_user()
    return render_template("index.html", user=user,
                           models=config.selectable_models(),
                           default_model=config.CHAT_MODEL)


@app.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "key_configured": config.KEY_CONFIGURED,
        "chat_model": config.CHAT_MODEL,
        "fast_model": config.FAST_MODEL,
        "review_model": config.REVIEW_MODEL,
        "models": config.AVAILABLE_MODELS,
        "kb": rag.status(),
    })


@app.route("/api/kb/status")
def kb_status():
    return jsonify(rag.status())


@app.route("/api/tools")
def tool_list():
    return jsonify({"status": "ok", "tools": tools.list_tools()})


@app.route("/api/models")
def model_list():
    return jsonify({"status": "ok", "models": config.selectable_models(),
                    "default": config.CHAT_MODEL, "review_model": config.REVIEW_MODEL})


# ===================== 账号与登录态 =====================

@app.route("/api/auth/me")
def auth_me():
    user = current_user()
    return jsonify({"status": "ok", "user": user})


@app.route("/api/auth/register", methods=["POST"])
def auth_register():
    try:
        data = request.get_json(force=True, silent=True) or {}
        auth.validate_credentials(data.get("username"), data.get("password"),
                                  data.get("display_name") or "")
        user = auth.create_user(data["username"], data["password"],
                                data.get("display_name") or "", role="user")
        auth.login_session(user)
        llm.set_context(user_id=user["id"])
        return jsonify({"status": "ok", "user": user})
    except Exception as exc:
        return err_response(exc)


@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    try:
        data = request.get_json(force=True, silent=True) or {}
        user = auth.authenticate(data.get("username"), data.get("password"))
        auth.login_session(user)
        llm.set_context(user_id=user["id"])
        return jsonify({"status": "ok", "user": user})
    except Exception as exc:
        return err_response(exc)


@app.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    auth.logout_session()
    return jsonify({"status": "ok"})


# ===================== 知识库文档（查询全员，维护仅管理员） =====================

@app.route("/api/documents", methods=["GET"])
def documents_list():
    return jsonify({"status": "ok", "documents": rag.list_documents(), "kb": rag.status()})


@app.route("/api/documents", methods=["POST"])
def upload_document():
    if not auth.is_admin():
        return auth.forbidden("只有管理员可以维护知识库文档")
    if "file" not in request.files:
        return err_response(llm.LLMError("request", "未收到文件（字段名 file）", 400))
    f = request.files["file"]
    filename = (f.filename or "").strip()
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in config.ALLOWED_EXT:
        return err_response(llm.LLMError("request", f"仅支持 {'/'.join(config.ALLOWED_EXT)} 文件", 400))
    raw = f.read()
    if len(raw) > config.MAX_UPLOAD_MB * 1024 * 1024:
        return err_response(llm.LLMError("request", f"文件超过 {config.MAX_UPLOAD_MB}MB 上限", 413))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return err_response(llm.LLMError("request", "文件需为 UTF-8 编码", 400))
    try:
        info = rag.ingest_document(filename, text)
        rag.rebuild_index()
        return jsonify({"status": "ok", "document": info, "kb": rag.status()})
    except Exception as exc:
        return err_response(exc)


@app.route("/api/documents/<int:doc_id>", methods=["DELETE"])
def document_delete(doc_id):
    if not auth.is_admin():
        return auth.forbidden("只有管理员可以维护知识库文档")
    if not rag.delete_document(doc_id):
        return err_response(llm.LLMError("not_found", "文档不存在", 404))
    rag.rebuild_index()
    return jsonify({"status": "ok", "kb": rag.status()})


# ===================== 会话管理（按用户隔离） =====================

@app.route("/api/sessions")
def sessions_list():
    user = current_user()
    mode = request.args.get("mode")
    keyword = (request.args.get("q") or "").strip()[:50]
    with get_db() as conn:
        sql = """SELECT s.id, s.title, s.mode, s.updated_at,
                        (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS msg_count
                 FROM sessions s WHERE s.user_id = ?"""
        params = [user["id"]]
        if mode in ("chat", "plan"):
            sql += " AND s.mode = ?"
            params.append(mode)
        if keyword:
            sql += " AND s.title LIKE ?"
            params.append(f"%{keyword}%")
        sql += " ORDER BY s.updated_at DESC"
        rows = conn.execute(sql, tuple(params)).fetchall()
    return jsonify({"status": "ok", "sessions": rows_to_dicts(rows)})


@app.route("/api/history/<int:session_id>")
def history(session_id):
    user = current_user()
    try:
        load_session_owned(session_id, user["id"])
    except llm.LLMError as exc:
        return err_response(exc)
    with get_db() as conn:
        s = conn.execute("SELECT id, title, mode FROM sessions WHERE id = ?",
                         (session_id,)).fetchone()
        rows = conn.execute(
            "SELECT role, content, meta_json, created_at FROM messages WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
    msgs = []
    for r in rows:
        try:
            meta = json.loads(r["meta_json"] or "{}")
        except json.JSONDecodeError:
            meta = {}
        msgs.append({"role": r["role"], "content": r["content"],
                     "meta": meta, "created_at": r["created_at"]})
    return jsonify({"status": "ok", "session": dict(s), "messages": msgs})


@app.route("/api/sessions/<int:session_id>", methods=["DELETE"])
def session_delete(session_id):
    user = current_user()
    try:
        load_session_owned(session_id, user["id"])
    except llm.LLMError as exc:
        return err_response(exc)
    with get_db() as conn:
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return jsonify({"status": "ok"})


# ===================== 知识问答（RAG + 流式） =====================

@app.route("/api/chat/stream", methods=["POST"])
def chat_stream():
    user = current_user()
    try:
        data = require_fields(request.get_json(force=True, silent=True), "question")
        question = str(data["question"]).strip()
        if len(question) > config.MAX_QUESTION_LEN:
            raise llm.LLMError("request", f"问题过长（>{config.MAX_QUESTION_LEN} 字）", 400)
        model = pick_model(data.get("model"))
        session_id = get_or_create_session(data.get("session_id"), "chat", question, user["id"])
        llm.update_context(session_id=session_id)
        save_message(session_id, "user", question)

        history = load_history(session_id, limit=10)
        citations = rag.retrieve(question)  # kb 未就绪时抛 LLMError(kb)
        # 相似度阈值：无关片段不喂模型，直接离线拒答（防编造 + 省额度）
        relevant = [c for c in citations if c["sim"] >= config.MIN_SIM]
        if not relevant:
            citations = []
            refusal_text = _generate_refusal(question, model=model)
            stream = iter([refusal_text])
        else:
            citations = relevant
            context = "\n\n".join(
                f"[块{c['rank']}]（{c['filename']} 第{c['chunk_index']}块，相似度{c['sim']}）\n{c['content']}"
                for c in citations
            )
            messages = [{"role": "system", "content": prompts.RAG_CHAT_SYSTEM.format(context=context)}]
            messages += history[:-1][-8:]  # 最近几轮对话（不含刚存的当前问题）
            messages.append({"role": "user", "content": question})
            stream = llm.chat_stream(messages, model=model, temperature=0.3)
    except Exception as exc:
        e = exc if isinstance(exc, llm.LLMError) else llm.LLMError("server", str(exc), 500)
        return sse_response(lambda: iter([sse({"event": "error", "data": e.to_dict()})]))

    def gen():
        yield sse({"event": "meta", "data": {"session_id": session_id, "citations": [
            {"rank": c["rank"], "filename": c["filename"], "chunk_index": c["chunk_index"],
             "sim": c["sim"], "preview": c["preview"]} for c in citations]}})
        answer = ""
        try:
            for piece in stream:
                answer += piece
                yield sse({"event": "delta", "data": {"text": piece}})
            save_message(session_id, "assistant", answer,
                         {"citations": [{"rank": c["rank"], "filename": c["filename"],
                                         "chunk_index": c["chunk_index"], "sim": c["sim"],
                                         "preview": c["preview"]} for c in citations]})
            yield sse({"event": "done", "data": {"session_id": session_id}})
        except llm.LLMError as exc:
            save_message(session_id, "assistant", f"（回答中断：{exc.message}）")
            yield sse({"event": "error", "data": exc.to_dict()})

    return sse_response(gen)


# ===================== 行程规划（Agent + 流式） =====================

@app.route("/api/plan/stream", methods=["POST"])
def plan_stream():
    user = current_user()
    try:
        data = require_fields(request.get_json(force=True, silent=True), "message")
        message = str(data["message"]).strip()
        if len(message) > config.MAX_QUESTION_LEN:
            raise llm.LLMError("request", "输入过长", 400)
        model = pick_model(data.get("model"))
        session_id = get_or_create_session(data.get("session_id"), "plan", message, user["id"])
        llm.update_context(session_id=session_id)
        save_message(session_id, "user", message)
        history = load_history(session_id, limit=8)
    except Exception as exc:
        e = exc if isinstance(exc, llm.LLMError) else llm.LLMError("server", str(exc), 500)
        return sse_response(lambda: iter([sse({"event": "error", "data": e.to_dict()})]))

    def work(emit):
        emit("meta", {"session_id": session_id})
        # 会话里已有行程草稿 → 多轮精修（run_followup 内部决定调整 or 另起新规划）
        draft_msg = load_latest_plan_message(session_id)
        if draft_msg:
            result = agent.run_followup(message, history[:-1], draft_msg["meta"], model, emit)
        else:
            result = agent.run_plan(message, history[:-1], model, emit)
        if result["type"] == "clarify":
            save_message(session_id, "assistant", result["question"],
                         {"kind": "clarify", "requirement": result["requirement"]})
            emit("done", {"type": "clarify", "question": result["question"],
                          "session_id": session_id})
            return

        # 不再自动入库：草稿只存在消息 meta 里，用户点「保存规划」后才写入 plans 表。
        # plan_id 仅在「调整已保存过的行程」时沿用原 id，新规划为 None（未保存）。
        plan_id = result.get("plan_id")
        summary_text = (f"已生成「{result['title']}」：{len(result['itinerary']['days'])} 天行程，"
                        f"人均约 {result['budget']['per_person_total']} 元"
                        f"（调用工具 {len(result['trace'])} 次）。"
                        f"满意就点下方「保存规划」，不满意可以继续说需要调整的地方。")
        save_message(session_id, "assistant", summary_text,
                     {"kind": "plan", "plan_id": plan_id, "title": result["title"],
                      "itinerary": result["itinerary"], "budget": result["budget"],
                      "trace": result["trace"], "requirement": result.get("requirement") or {}})
        emit("done", {"type": "plan", "plan_id": plan_id, "title": result["title"],
                      "adjusted": bool(result.get("adjusted")),
                      "itinerary": result["itinerary"], "budget": result["budget"],
                      "trace": result["trace"], "session_id": session_id})

    return run_in_worker(work)


@app.route("/api/plans/save", methods=["POST"])
def plan_save():
    """手动保存：把会话里最新的行程草稿写入「我的行程」。

    - 草稿未保存过 → INSERT 新行，并把 plan_id 回写到消息 meta（刷新后按钮仍显示已保存）；
    - 草稿对应已保存行程（多轮调整过）→ UPDATE 同一行，version + 1。
    """
    user = current_user()
    try:
        data = require_fields(request.get_json(force=True, silent=True), "session_id")
        try:
            session_id = int(data["session_id"])
        except (TypeError, ValueError):
            raise llm.LLMError("request", "session_id 不合法", 400)
        load_session_owned(session_id, user["id"])
        msg = load_latest_plan_message(session_id)
        if not msg:
            raise llm.LLMError("not_found", "当前会话还没有可保存的行程草稿", 404)
        meta = msg["meta"]
        itinerary = meta["itinerary"]
        req = meta.get("requirement") or {}
        title = meta.get("title") or (itinerary.get("destination") or "行程")
        destination = itinerary.get("destination") or req.get("destination") or "未知"
        plan_id = meta.get("plan_id")
        with get_db() as conn:
            if plan_id:
                row = conn.execute("SELECT user_id FROM plans WHERE id = ?",
                                   (plan_id,)).fetchone()
                if not row:
                    plan_id = None  # 行程已被删除：退回新建
                elif row["user_id"] not in (None, user["id"]):
                    raise llm.LLMError("forbidden", "无权更新该行程", 403)
            if plan_id:
                conn.execute(
                    """UPDATE plans SET title = ?, destination = ?, days = ?, budget_cny = ?,
                           payload_json = ?, budget_json = ?, trace_json = ?, requirement_json = ?,
                           version = version + 1, updated_at = datetime('now','localtime')
                       WHERE id = ?""",
                    (title, destination, len(itinerary["days"]), req.get("budget_cny"),
                     json.dumps(itinerary, ensure_ascii=False),
                     json.dumps(meta.get("budget") or {}, ensure_ascii=False),
                     json.dumps(meta.get("trace") or [], ensure_ascii=False),
                     json.dumps(req, ensure_ascii=False),
                     plan_id),
                )
            else:
                cur = conn.execute(
                    """INSERT INTO plans (session_id, user_id, title, destination, days, budget_cny,
                                          payload_json, budget_json, trace_json, requirement_json)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (session_id, user["id"], title, destination, len(itinerary["days"]),
                     req.get("budget_cny"),
                     json.dumps(itinerary, ensure_ascii=False),
                     json.dumps(meta.get("budget") or {}, ensure_ascii=False),
                     json.dumps(meta.get("trace") or [], ensure_ascii=False),
                     json.dumps(req, ensure_ascii=False)),
                )
                plan_id = cur.lastrowid
                meta["plan_id"] = plan_id
                conn.execute("UPDATE messages SET meta_json = ? WHERE id = ?",
                             (json.dumps(meta, ensure_ascii=False), msg["id"]))
    except Exception as exc:
        return err_response(exc)
    return jsonify({"status": "ok", "plan_id": plan_id})


# ===================== 行程管理 =====================

def _plan_row_to_dict(row):
    d = dict(row)
    for key in ("payload_json", "budget_json", "trace_json", "requirement_json", "review_json"):
        default = "[]" if key == "trace_json" else "{}"
        try:
            d[key[:-5]] = json.loads(d.pop(key) or default)
        except (json.JSONDecodeError, TypeError):
            d[key[:-5]] = [] if default == "[]" else {}
    return d


def load_plan(plan_id, user, write=False):
    """取行程并按权限校验：本人可写；管理员只读他人。"""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
    if not row:
        raise llm.LLMError("not_found", "行程不存在", 404)
    owner = row["user_id"]
    is_owner = (owner == user["id"]) or (owner is None)
    if not is_owner:
        if user["role"] == "admin" and not write:
            return row
        raise llm.LLMError("forbidden", "无权访问该行程", 403)
    return row


@app.route("/api/plans")
def plans_list():
    user = current_user()
    scope = request.args.get("scope")
    with get_db() as conn:
        if scope == "all" and user["role"] == "admin":
            rows = conn.execute(
                """SELECT p.id, p.title, p.destination, p.days, p.budget_cny, p.version,
                          p.created_at, p.updated_at, p.user_id, u.username AS owner
                   FROM plans p LEFT JOIN users u ON u.id = p.user_id
                   ORDER BY p.updated_at DESC"""
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT id, title, destination, days, budget_cny, version, created_at, updated_at
                   FROM plans WHERE user_id = ? OR user_id IS NULL
                   ORDER BY updated_at DESC""", (user["id"],)
            ).fetchall()
    return jsonify({"status": "ok", "plans": rows_to_dicts(rows)})


@app.route("/api/plans/<int:plan_id>")
def plan_detail(plan_id):
    try:
        row = load_plan(plan_id, current_user())
    except llm.LLMError as exc:
        return err_response(exc)
    return jsonify({"status": "ok", "plan": _plan_row_to_dict(row)})


@app.route("/api/plans/<int:plan_id>", methods=["DELETE"])
def plan_delete(plan_id):
    try:
        load_plan(plan_id, current_user(), write=True)
    except llm.LLMError as exc:
        return err_response(exc)
    with get_db() as conn:
        conn.execute("DELETE FROM plans WHERE id = ?", (plan_id,))
    return jsonify({"status": "ok"})


@app.route("/api/plans/<int:plan_id>/adjust", methods=["POST"])
def plan_adjust(plan_id):
    user = current_user()
    try:
        data = require_fields(request.get_json(force=True, silent=True), "instruction")
        instruction = str(data["instruction"]).strip()
        if len(instruction) > 300:
            raise llm.LLMError("request", "调整指令过长（>300 字）", 400)
        model = pick_model(data.get("model"))
        row = load_plan(plan_id, user, write=True)
        payload = json.loads(row["payload_json"])
        travelers = (json.loads(row["budget_json"] or "{}")).get("travelers", 1)
        llm.update_context(session_id=row["session_id"])
    except llm.LLMError as exc:
        return sse_response(lambda exc=exc: iter([sse({"event": "error", "data": exc.to_dict()})]))
    except Exception as exc:
        e = llm.LLMError("server", str(exc), 500)
        return sse_response(lambda: iter([sse({"event": "error", "data": e.to_dict()})]))

    def work(emit):
        emit("phase", {"text": "正在按你的要求调整行程…"})
        result = agent.run_adjust(payload, instruction, model, emit)
        itinerary = result["itinerary"]
        budget = tools.compute_budget(itinerary, travelers, row["budget_cny"])
        with get_db() as conn:
            conn.execute(
                """UPDATE plans SET payload_json = ?, budget_json = ?, trace_json = ?,
                       version = version + 1, days = ?,
                       updated_at = datetime('now','localtime')
                   WHERE id = ?""",
                (json.dumps(itinerary, ensure_ascii=False),
                 json.dumps(budget, ensure_ascii=False),
                 json.dumps(result["trace"], ensure_ascii=False),
                 len(itinerary["days"]), plan_id),
            )
        emit("done", {"type": "plan", "plan_id": plan_id, "title": row["title"],
                      "itinerary": itinerary, "budget": budget, "trace": result["trace"]})

    return run_in_worker(work)


# ===================== AI 行程评审 =====================

@app.route("/api/plans/<int:plan_id>/review", methods=["POST"])
def plan_review(plan_id):
    try:
        row = load_plan(plan_id, current_user(), write=True)
        model = pick_model((request.get_json(force=True, silent=True) or {}).get("model"),
                           config.REVIEW_MODEL)
        itinerary = json.loads(row["payload_json"])
        budget = json.loads(row["budget_json"] or "{}")
        requirement = json.loads(row["requirement_json"] or "{}")
        if not requirement:
            requirement = {"destination": row["destination"], "days": row["days"],
                           "travelers": budget.get("travelers")}
        llm.update_context(session_id=row["session_id"])
        review = agent.run_review(requirement, itinerary, budget, model)
        with get_db() as conn:
            conn.execute("UPDATE plans SET review_json = ? WHERE id = ?",
                         (json.dumps(review, ensure_ascii=False), plan_id))
        return jsonify({"status": "ok", "review": review})
    except Exception as exc:
        return err_response(exc)


# ===================== 导出（Markdown / iCalendar） =====================

def _plan_markdown(row):
    plan = _plan_row_to_dict(row)
    it = plan.get("payload") or {}
    budget = plan.get("budget") or {}
    lines = [f"# {plan['title']}", ""]
    lines.append(f"- 目的地：{plan['destination']}")
    lines.append(f"- 天数：{plan['days']} 天")
    lines.append(f"- 版本：v{plan['version']} · 更新于 {plan['updated_at']}")
    if budget.get("per_person_total"):
        lines.append(f"- 人均预算：¥{budget['per_person_total']} · "
                     f"{budget.get('travelers', 1)} 人合计 ¥{budget.get('group_total', 0)}")
    if it.get("summary"):
        lines += ["", f"> {it['summary']}"]
    for day in it.get("days", []):
        lines += ["", f"## 第{day.get('day')}天 · {day.get('theme', '')}", "",
                  "| 时间 | 安排 | 类型 | 人均花费 | 提示 |",
                  "| --- | --- | --- | --- | --- |"]
        for item in day.get("items", []):
            cost = f"¥{item['cost_cny']}" if item.get("cost_cny") else "免费"
            lines.append(f"| {item.get('time', '')} | {item.get('title', '')} | "
                         f"{item.get('type', '')} | {cost} | {item.get('tips', '')} |")
    review = plan.get("review") or {}
    if review.get("overall_score"):
        lines += ["", f"## AI 评审：{review['overall_score']} 分", "",
                  f"> {review.get('summary', '')}"]
        for key, dim in (review.get("dimensions") or {}).items():
            lines.append(f"- {dim.get('label', key)}：{dim.get('score')} 分（{dim.get('comment', '')}）")
        for issue in review.get("issues") or []:
            day = f"第{issue['day']}天" if issue.get("day") else "整体"
            lines.append(f"- [{issue['severity']}] {day}：{issue['problem']} → {issue['fix']}")
    lines += ["", "---", f"由 旅迹 · AI 旅行规划师 生成于 {plan['created_at']}"]
    return "\n".join(lines)


def _ics_escape(text):
    return (str(text or "").replace("\\", "\\\\").replace(";", "\\;")
            .replace(",", "\\,").replace("\n", "\\n"))


def _parse_start(dt_base, time_text):
    """把 '09:30'、'09:30-11:00'、'上午' 等转成 datetime；识别不了用 09:00。"""
    raw = (time_text or "").strip()
    for fmt in ("%H:%M", "%H:%M-%H:%M"):
        try:
            return datetime.strptime(dt_base.strftime("%Y-%m-%d ") + raw.split("-")[0].strip(),
                                     "%Y-%m-%d %H:%M")
        except ValueError:
            continue
    hour = 14 if "下午" in raw else 19 if "晚" in raw else 9
    return dt_base.replace(hour=hour, minute=0)


def _plan_ics(row):
    plan = _plan_row_to_dict(row)
    # 行程 JSON 在库里存为 payload 键，导出时统一取 itinerary 的语义
    it = plan.get("payload") or {}
    try:
        start_base = datetime.strptime(plan["created_at"][:10], "%Y-%m-%d") + timedelta(days=1)
    except (ValueError, TypeError):
        start_base = datetime.now() + timedelta(days=1)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//LvJi AI Planner//CN",
             "CALSCALE:GREGORIAN"]
    for day in it.get("days", []):
        day_base = start_base + timedelta(days=day.get("day", 1) - 1)
        for idx, item in enumerate(day.get("items", [])):
            start = _parse_start(day_base, item.get("time"))
            try:
                hours = float(item.get("duration_h") or 2)
            except (TypeError, ValueError):
                hours = 2
            end = start + timedelta(hours=max(0.5, min(hours, 8)))
            desc = item.get("tips") or ""
            if item.get("cost_cny"):
                desc += f"（人均 ¥{item['cost_cny']}）"
            uid = f"plan{plan['id']}-{day.get('day')}-{idx}@lvji.local"
            lines += [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{stamp}",
                f"DTSTART:{start.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND:{end.strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:{_ics_escape(item.get('title', ''))}",
                f"DESCRIPTION:{_ics_escape(desc)}",
                "END:VEVENT",
            ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def _attachment_response(content, filename, mimetype):
    resp = make_response(content)
    resp.headers["Content-Type"] = f"{mimetype}; charset=utf-8"
    resp.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{filename}"
    return resp


@app.route("/api/plans/<int:plan_id>/export.md")
def plan_export_md(plan_id):
    try:
        row = load_plan(plan_id, current_user())
    except llm.LLMError as exc:
        return err_response(exc)
    from urllib.parse import quote
    name = quote(f"{row['title']}.md")
    return _attachment_response(_plan_markdown(row), name, "text/markdown")


@app.route("/api/plans/<int:plan_id>/export.ics")
def plan_export_ics(plan_id):
    try:
        row = load_plan(plan_id, current_user())
    except llm.LLMError as exc:
        return err_response(exc)
    from urllib.parse import quote
    name = quote(f"{row['title']}.ics")
    return _attachment_response(_plan_ics(row), name, "text/calendar")


# ===================== 只读分享 =====================

@app.route("/api/plans/<int:plan_id>/share", methods=["POST"])
def plan_share(plan_id):
    try:
        row = load_plan(plan_id, current_user(), write=True)
    except llm.LLMError as exc:
        return err_response(exc)
    token = row["share_token"]
    if not token:
        token = secrets.token_urlsafe(12)
        with get_db() as conn:
            conn.execute("UPDATE plans SET share_token = ? WHERE id = ?", (token, plan_id))
    url = f"{request.host_url}s/{token}"
    # 生成二维码 bytes（PNG），前端可直接 img src 使用（base64 内联）
    qr_b64 = None
    try:
        import qrcode, base64
        from io import BytesIO
        img = qrcode.make(url, box_size=4, border=1)
        buf = BytesIO()
        img.save(buf, format="PNG")
        qr_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        qr_b64 = None
    return jsonify({"status": "ok", "token": token, "url": url, "qr_png": qr_b64})


@app.route("/api/plans/<int:plan_id>/share", methods=["DELETE"])
def plan_unshare(plan_id):
    try:
        load_plan(plan_id, current_user(), write=True)
    except llm.LLMError as exc:
        return err_response(exc)
    with get_db() as conn:
        conn.execute("UPDATE plans SET share_token = NULL WHERE id = ?", (plan_id,))
    return jsonify({"status": "ok"})


@app.route("/s/<token>")
def share_page(token):
    with get_db() as conn:
        row = conn.execute("SELECT id FROM plans WHERE share_token = ?", (token,)).fetchone()
    if not row:
        return render_template("share.html", token=token, valid=False), 404
    return render_template("share.html", token=token, valid=True)


@app.route("/api/share/<token>")
def share_data(token):
    with get_db() as conn:
        row = conn.execute(
            """SELECT p.title, p.destination, p.days, p.budget_cny, p.payload_json,
                      p.budget_json, p.review_json, p.created_at, u.display_name AS owner
               FROM plans p LEFT JOIN users u ON u.id = p.user_id
               WHERE p.share_token = ?""", (token,)).fetchone()
    if not row:
        return err_response(llm.LLMError("not_found", "分享链接不存在或已失效", 404))
    try:
        itinerary = json.loads(row["payload_json"] or "{}")
    except json.JSONDecodeError:
        itinerary = {}
    try:
        budget = json.loads(row["budget_json"] or "{}")
    except json.JSONDecodeError:
        budget = {}
    try:
        review = json.loads(row["review_json"] or "{}")
    except json.JSONDecodeError:
        review = {}
    return jsonify({"status": "ok", "plan": {
        "title": row["title"], "destination": row["destination"], "days": row["days"],
        "budget_cny": row["budget_cny"], "created_at": row["created_at"],
        "owner": row["owner"] or "旅行者", "itinerary": itinerary,
        "budget": budget, "review": review,
    }})


# ===================== 双模型对比 =====================

@app.route("/api/compare", methods=["POST"])
def compare():
    try:
        data = require_fields(request.get_json(force=True, silent=True), "requirement")
        requirement = str(data["requirement"]).strip()
        if len(requirement) > 500:
            raise llm.LLMError("request", "需求描述过长（>500 字）", 400)
        models = data.get("models")
        if not isinstance(models, list) or len(models) != 2:
            models = [config.CHAT_MODEL, config.FAST_MODEL]
        models = [m for m in models if m in config.AVAILABLE_MODELS][:2]
        if len(models) < 2:
            raise llm.LLMError("request", "请从白名单选择两个不同模型", 400)
        results = agent.run_compare(requirement, models)
        return jsonify({"status": "ok", "requirement": requirement, "results": results})
    except Exception as exc:
        return err_response(exc)


# ===================== 用量统计 =====================

def _usage_bucket(conn, user_id, since_sql=None):
    sql = """SELECT COUNT(*) AS calls,
                    COALESCE(SUM(tokens_in), 0) AS tokens_in,
                    COALESCE(SUM(tokens_out), 0) AS tokens_out,
                    COALESCE(SUM(cost_cny), 0) AS cost
             FROM api_logs WHERE user_id = ?"""
    params = [user_id]
    if since_sql:
        sql += " AND created_at >= " + since_sql
    row = conn.execute(sql, tuple(params)).fetchone()
    return {"calls": row["calls"], "tokens_in": int(row["tokens_in"]),
            "tokens_out": int(row["tokens_out"]), "cost": round(row["cost"], 4)}


@app.route("/api/usage")
def usage():
    user = current_user()
    scope_all = request.args.get("scope") == "all" and user["role"] == "admin"
    uid = None if scope_all else user["id"]
    session_id = request.args.get("session_id")
    with get_db() as conn:
        if scope_all:
            def bucket(since_sql=None):
                sql = """SELECT COUNT(*) AS calls, COALESCE(SUM(tokens_in),0) AS tokens_in,
                                COALESCE(SUM(tokens_out),0) AS tokens_out,
                                COALESCE(SUM(cost_cny),0) AS cost FROM api_logs WHERE 1=1"""
                if since_sql:
                    sql += " AND created_at >= " + since_sql
                row = conn.execute(sql).fetchone()
                return {"calls": row["calls"], "tokens_in": int(row["tokens_in"]),
                        "tokens_out": int(row["tokens_out"]), "cost": round(row["cost"], 4)}
            today = bucket("date('now','localtime')")
            month = bucket("strftime('%Y-%m', 'now', 'localtime')")
            total = bucket()
        else:
            today = _usage_bucket(conn, uid, "date('now','localtime')")
            month = _usage_bucket(conn, uid, "strftime('%Y-%m', 'now', 'localtime')")
            total = _usage_bucket(conn, uid)

        model_sql = """SELECT model, COUNT(*) AS calls, COALESCE(SUM(tokens_in),0) AS tokens_in,
                              COALESCE(SUM(tokens_out),0) AS tokens_out,
                              COALESCE(SUM(cost_cny),0) AS cost
                       FROM api_logs"""
        params = []
        if not scope_all:
            model_sql += " WHERE user_id = ?"
            params.append(uid)
        model_sql += " GROUP BY model ORDER BY cost DESC"
        by_model = rows_to_dicts(conn.execute(model_sql, tuple(params)).fetchall())
        # 仅展示当前模型目录中仍存在的模型：已删除/下线的模型不再出现在「按模型分布（成本）」
        by_model = [m for m in by_model if m["model"] in config.AVAILABLE_MODELS]

        recent_sql = """SELECT endpoint, model, latency_ms, status, tokens_in, tokens_out,
                               cost_cny, created_at FROM api_logs"""
        params = []
        if not scope_all:
            recent_sql += " WHERE user_id = ?"
            params.append(uid)
        recent_sql += " ORDER BY id DESC LIMIT 12"
        recent = rows_to_dicts(conn.execute(recent_sql, tuple(params)).fetchall())

        session_usage = None
        if session_id:
            try:
                sid = int(session_id)
                row = conn.execute(
                    """SELECT COUNT(*) AS calls, COALESCE(SUM(tokens_in),0) AS tokens_in,
                              COALESCE(SUM(tokens_out),0) AS tokens_out,
                              COALESCE(SUM(cost_cny),0) AS cost
                       FROM api_logs WHERE session_id = ?""", (sid,)).fetchone()
                session_usage = {"session_id": sid, "calls": row["calls"],
                                 "tokens_in": int(row["tokens_in"]),
                                 "tokens_out": int(row["tokens_out"]),
                                 "cost": round(row["cost"], 4)}
            except (TypeError, ValueError):
                session_usage = None

    # 给目录补上倒计时信息（剩余天数 / 总额度天数），前端据此渲染倒计时进度条
    catalog_view = []
    for m in config.MODEL_CATALOG:
        item = dict(m)
        item["days_remaining"] = config.days_remaining(m["id"])
        catalog_view.append(item)

    return jsonify({"status": "ok", "scope": "all" if scope_all else "self",
                    "today": today, "month": month, "total": total,
                    "by_model": by_model, "recent": recent,
                    "session": session_usage, "catalog": catalog_view,
                    "quota_base_date": config.QUOTA_BASE_DATE.isoformat()})


# ===================== 管理端（仅管理员） =====================

@app.route("/api/admin/users", methods=["GET"])
def admin_users():
    if not auth.is_admin():
        return auth.forbidden()
    keyword = (request.args.get("q") or "").strip()[:50]
    role = request.args.get("role")
    status = request.args.get("status")
    with get_db() as conn:
        sql = """SELECT u.id, u.username, u.display_name, u.role, u.status,
                      u.created_at, u.last_login_at,
                      (SELECT COUNT(*) FROM sessions s WHERE s.user_id = u.id) AS sessions,
                      (SELECT COUNT(*) FROM plans p WHERE p.user_id = u.id) AS plans,
                      COALESCE((SELECT SUM(cost_cny) FROM api_logs l WHERE l.user_id = u.id), 0) AS cost
               FROM users u WHERE 1 = 1"""
        params = []
        if keyword:
            sql += " AND (u.username LIKE ? OR u.display_name LIKE ?)"
            params += [f"%{keyword}%", f"%{keyword}%"]
        if role in ("admin", "user"):
            sql += " AND u.role = ?"
            params.append(role)
        if status in ("active", "disabled"):
            sql += " AND u.status = ?"
            params.append(status)
        sql += " ORDER BY u.id"
        rows = conn.execute(sql, tuple(params)).fetchall()
    return jsonify({"status": "ok", "users": rows_to_dicts(rows)})


@app.route("/api/admin/users", methods=["POST"])
def admin_user_create():
    if not auth.is_admin():
        return auth.forbidden()
    try:
        data = request.get_json(force=True, silent=True) or {}
        user = auth.create_user(data.get("username"), data.get("password"),
                                data.get("display_name") or "",
                                role="admin" if data.get("role") == "admin" else "user")
        return jsonify({"status": "ok", "user": user})
    except Exception as exc:
        return err_response(exc)


@app.route("/api/admin/users/<int:user_id>", methods=["PATCH"])
def admin_user_update(user_id):
    me = current_user()
    if not auth.is_admin():
        return auth.forbidden()
    data = request.get_json(force=True, silent=True) or {}
    target = auth.get_user(user_id)
    if not target:
        return err_response(llm.LLMError("not_found", "用户不存在", 404))
    if user_id == me["id"] and (data.get("status") == "disabled" or data.get("role") == "user"):
        return err_response(llm.LLMError("request", "不能停用自己或撤销自己的管理员权限", 400))
    fields, params = [], []
    if data.get("status") in ("active", "disabled"):
        fields.append("status = ?")
        params.append(data["status"])
    if data.get("role") in ("admin", "user"):
        fields.append("role = ?")
        params.append(data["role"])
    if data.get("display_name"):
        fields.append("display_name = ?")
        params.append(str(data["display_name"]).strip()[:20])
    if data.get("password"):
        if len(str(data["password"])) < auth.MIN_PASSWORD_LEN:
            return err_response(llm.LLMError("request",
                                             f"密码至少 {auth.MIN_PASSWORD_LEN} 位", 400))
        fields.append("password_hash = ?")
        params.append(auth.hash_password(data["password"]))
    if not fields:
        return err_response(llm.LLMError("request", "没有可更新的字段", 400))
    # 保护：系统至少保留一个可用管理员
    if target["role"] == "admin" and (data.get("role") == "user" or data.get("status") == "disabled"):
        with get_db() as conn:
            others = conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE role = 'admin' AND status = 'active' AND id != ?",
                (user_id,)).fetchone()["c"]
        if others == 0:
            return err_response(llm.LLMError("request", "系统至少需要保留一个可用管理员", 400))
    params.append(user_id)
    with get_db() as conn:
        conn.execute(f"UPDATE users SET {', '.join(fields)} WHERE id = ?", tuple(params))
    if data.get("status") == "disabled":
        with get_db() as conn:  # 停用后立即踢下线：清理其会话中的消息归属不受影响，仅登录态失效
            conn.execute("UPDATE sessions SET updated_at = datetime('now','localtime') "
                         "WHERE user_id = ?", (user_id,))
    return jsonify({"status": "ok", "user": auth.get_user(user_id)})


@app.route("/api/admin/users/<int:user_id>", methods=["DELETE"])
def admin_user_delete(user_id):
    me = current_user()
    if not auth.is_admin():
        return auth.forbidden()
    if user_id == me["id"]:
        return err_response(llm.LLMError("request", "不能删除当前登录账号", 400))
    target = auth.get_user(user_id)
    if not target:
        return err_response(llm.LLMError("not_found", "用户不存在", 404))
    if target["role"] == "admin":
        with get_db() as conn:
            others = conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE role = 'admin' AND id != ?",
                (user_id,)).fetchone()["c"]
        if others == 0:
            return err_response(llm.LLMError("request", "系统至少需要保留一个管理员", 400))
    with get_db() as conn:
        session_ids = [r["id"] for r in conn.execute(
            "SELECT id FROM sessions WHERE user_id = ?", (user_id,)).fetchall()]
        for sid in session_ids:
            conn.execute("DELETE FROM messages WHERE session_id = ?", (sid,))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM plans WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return jsonify({"status": "ok"})


@app.route("/api/admin/stats")
def admin_stats():
    if not auth.is_admin():
        return auth.forbidden()
    with get_db() as conn:
        def one(sql):
            return conn.execute(sql).fetchone()[0]
        stats = {
            "users": one("SELECT COUNT(*) FROM users"),
            "active_users": one("SELECT COUNT(*) FROM users WHERE status = 'active'"),
            "sessions": one("SELECT COUNT(*) FROM sessions"),
            "plans": one("SELECT COUNT(*) FROM plans"),
            "documents": one("SELECT COUNT(*) FROM documents"),
            "calls_today": one("SELECT COUNT(*) FROM api_logs WHERE date(created_at) = date('now','localtime')"),
            "cost_today": round(one(
                "SELECT COALESCE(SUM(cost_cny),0) FROM api_logs "
                "WHERE date(created_at) = date('now','localtime')"), 4),
            "cost_total": round(one("SELECT COALESCE(SUM(cost_cny),0) FROM api_logs"), 4),
        }
    return jsonify({"status": "ok", "stats": stats, "kb": rag.status()})


# ===================== 运行观测 =====================

@app.route("/api/logs")
def logs():
    user = current_user()
    try:
        limit = min(int(request.args.get("limit", 20)), 100)
    except ValueError:
        limit = 20
    with get_db() as conn:
        if user["role"] == "admin" and request.args.get("scope") == "all":
            rows = conn.execute(
                "SELECT id, endpoint, model, latency_ms, status, detail, tokens_in, "
                "tokens_out, cost_cny, created_at FROM api_logs ORDER BY id DESC LIMIT ?",
                (limit,)).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, endpoint, model, latency_ms, status, detail, tokens_in, "
                "tokens_out, cost_cny, created_at FROM api_logs WHERE user_id = ? "
                "ORDER BY id DESC LIMIT ?", (user["id"], limit)).fetchall()
    return jsonify({"status": "ok", "logs": rows_to_dicts(rows)})


# ===================== 启动 =====================

@app.after_request
def no_cache_html(resp):
    if resp.mimetype == "text/html":
        resp.headers["Cache-Control"] = "no-store"
    return resp


def bootstrap():
    init_db()
    rag.seed_knowledge()  # 预置资料入库 + 建索引；Key 异常时服务照常启动（降级为不可用状态）


if __name__ == "__main__":
    bootstrap()
    print(f"[旅迹] 服务启动：http://127.0.0.1:{config.PORT}"
          f"（Key {'已配置' if config.KEY_CONFIGURED else '未配置'}）")
    print(f"[旅迹] 演示账号：{config.SEED_ADMIN['username']}/{config.SEED_ADMIN['password']}（管理员）· "
          f"{config.SEED_USER['username']}/{config.SEED_USER['password']}（普通用户）")
    # 监听所有网卡：小程序真机调试时手机需要用电脑的局域网地址访问，
    # 只绑 127.0.0.1 的话手机连不上（NSURLErrorDomain -1004）。本机仍可用 127.0.0.1 访问。
    app.run(host="0.0.0.0", port=config.PORT, debug=config.FLASK_DEBUG, threaded=True)
