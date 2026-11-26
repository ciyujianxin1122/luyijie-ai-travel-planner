# -*- coding: utf-8 -*-
"""规划 Agent：需求抽取 → 工具调用循环（ReAct 式）→ 结构化行程 → 确定性预算核算。

事件流（供 app.py 转 SSE）：
  phase  阶段提示（正在理解需求/正在调用工具/正在生成行程）
  tool   一次工具调用记录（名称/参数/耗时/结果摘要）
  clarify 需求缺关键信息，需要追问用户
  result 最终行程 + 预算
"""
import json
import time
from datetime import datetime

import config
import llm
import prompts
import tools


def _validate_itinerary(data, expected_days):
    """校验并归一化行程 JSON；不合格时抛 LLMError(structured)。"""
    if not isinstance(data, dict):
        raise llm.LLMError("structured", "行程结果不是 JSON 对象，请重试", 502)
    it = data.get("itinerary") if "itinerary" in data else data
    days = it.get("days")
    if not isinstance(days, list) or not days:
        raise llm.LLMError("structured", "行程缺少 days 数组，请重试", 502)

    valid_types = {"景点", "餐饮", "交通", "住宿", "其他"}
    norm_days = []
    for i, day in enumerate(days[: max(1, expected_days or len(days))]):
        items = day.get("items")
        if not isinstance(items, list) or not items:
            continue
        norm_items = []
        for item in items:
            if not isinstance(item, dict) or not item.get("title"):
                continue
            cost = item.get("cost_cny", 0)
            try:
                cost = max(0, int(cost))
            except (TypeError, ValueError):
                cost = 0
            norm_items.append({
                "time": str(item.get("time") or "").strip() or "待定",
                "title": str(item["title"]).strip(),
                "type": item.get("type") if item.get("type") in valid_types else "其他",
                "duration_h": item.get("duration_h"),
                "cost_cny": cost,
                "tips": str(item.get("tips") or "").strip()[:120],
            })
        if norm_items:
            norm_days.append({
                "day": len(norm_days) + 1,
                "theme": str(day.get("theme") or "").strip(),
                "items": norm_items,
            })
    if not norm_days:
        raise llm.LLMError("structured", "行程内容为空或结构不符，请重试", 502)

    it["days"] = norm_days
    it["destination"] = str(it.get("destination") or "").strip()
    it["summary"] = str(it.get("summary") or "").strip()
    return it


def _tool_loop(messages, model, trace, emit, max_calls=None):
    """一轮一个动作的 ReAct 循环；返回最终行程 dict。

    用流式请求生成每一步：非流式请求有整体超时（长行程 JSON 易踩 120s 上限被中断），
    流式按块读取则只在"无数据"时超时，长输出更稳，且能向前端报生成进度。

    防"耗尽工具额度却没机会出结果"（实测过模型连续 5 次调工具）：
    - 相同 (工具, 参数) 的重复调用不再执行，直接提示模型收尾；
    - 达到调用上限后不结束循环，而是明确要求模型输出 final，另留 2 轮收尾机会。

    自修复：final JSON 解析或校验失败时，用 SELF_REPAIR_PROMPT 把错误信息喂回模型，
    让它基于已有工具数据修正输出，最多修复一次就放弃。
    """
    max_calls = max_calls or config.MAX_TOOL_CALLS
    seen = set()
    rounds = 0
    hard_limit = max_calls + 3  # 上限后仍有 3 轮用于产出 final
    repair_used = False
    last_content = None
    last_parse_error = None

    def _generate_step():
        nonlocal last_content
        emit("phase", {"text": "模型正在思考下一步…"})
        gen = llm.chat_stream(messages, model=model, temperature=0.3,
                              max_tokens=2000, endpoint="agent_step")
        buf = []
        length = 0
        for piece in gen:
            buf.append(piece)
            length += len(piece)
            if length // 600 > (length - len(piece)) // 600:
                emit("phase", {"text": f"正在生成内容（已 {length} 字）…"})
        last_content = "".join(buf)
        return last_content

    def _ask_repair(error_msg):
        """把错误信息喂回模型，让它自修复一次。"""
        if repair_used or not last_content:
            return None
        repair_prompt = prompts.SELF_REPAIR_PROMPT.format(error=error_msg)
        messages.append({"role": "assistant", "content": last_content})
        messages.append({"role": "user", "content": repair_prompt})
        emit("phase", {"text": "输出校验未通过，正在自修复…"})
        repair_used = True
        return _generate_step()

    while rounds < hard_limit:
        rounds += 1
        content = _generate_step()

        try:
            step = llm.parse_json_loose(content)
        except llm.LLMError as exc:
            # 首次失败尝试自修复，修复仍失败才走普通纠正
            if not repair_used and last_content:
                repaired = _ask_repair(exc.message)
                if repaired:
                    try:
                        step = llm.parse_json_loose(repaired)
                    except llm.LLMError:
                        messages.append({"role": "assistant", "content": repaired})
                        messages.append({"role": "user", "content":
                            "你的修复输出仍不是合法 JSON。请只输出一个 JSON 对象（tool 或 final）。"})
                        continue
                else:
                    # 修复条件不满足，直接走普通纠正
                    messages.append({"role": "assistant", "content": content})
                    messages.append({"role": "user", "content":
                        "你的输出不是合法 JSON。请只输出一个 JSON 对象（tool 或 final）。"})
                    continue
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content":
                "你的输出不是合法 JSON。请只输出一个 JSON 对象（tool 或 final）。"})
            continue

        action = step.get("action")
        if action == "final":
            return step  # 含 itinerary

        if action == "tool":
            name = str(step.get("tool") or "")
            args = step.get("args") or {}
            key = name + "|" + json.dumps(args, ensure_ascii=False, sort_keys=True)
            if key in seen:
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content":
                    f"工具 {name} 用相同参数已调用过，结果在上文。请勿重复调用，直接输出 final JSON。"})
                continue
            if len(trace) >= max_calls:
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content":
                    f"工具调用已达上限（{max_calls} 次）。请立即基于已有信息输出 final JSON。"})
                continue

            seen.add(key)
            started = time.time()
            result = tools.execute_tool(name, args)
            latency = int((time.time() - started) * 1000)
            record = {
                "tool": name, "args": args,
                "reason": str(step.get("reason") or "")[:80],
                "ok": bool(result.get("ok")), "latency_ms": latency,
                "result": result,
            }
            trace.append(record)
            emit("tool", {"tool": name, "args": args, "ok": record["ok"],
                          "reason": record["reason"], "latency_ms": latency,
                          "preview": json.dumps(result, ensure_ascii=False)[:200]})
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content":
                f"工具 {name} 返回：{json.dumps(result, ensure_ascii=False)}"})
            continue

        # action 非法：回喂纠正
        messages.append({"role": "assistant", "content": content})
        messages.append({"role": "user", "content":
            'action 只能是 "tool" 或 "final"。请重新输出一个 JSON 对象。'})

    raise llm.LLMError("structured", "规划步骤过多或模型未产出最终行程，请换个说法重试", 502)


def extract_requirement(user_text, history, model):
    """需求抽取：结合最近几轮对话，输出结构化需求 JSON。"""
    ctx = ""
    for msg in (history or [])[-6:]:
        role = "用户" if msg["role"] == "user" else "助手"
        ctx += f"{role}：{msg['content']}\n"
    prompt = prompts.REQUIREMENT_EXTRACT
    msgs = [{"role": "system", "content": prompt},
            {"role": "user", "content": (f"对话记录：\n{ctx}\n最新输入：{user_text}"
                                         if ctx else user_text)}]
    resp = llm.chat(msgs, model=model, temperature=0.1,
                    max_tokens=600, endpoint="requirement_extract")
    req = llm.parse_json_loose(resp["content"])
    # 归一化
    try:
        req["days"] = int(req["days"]) if req.get("days") else None
    except (TypeError, ValueError):
        req["days"] = None
    try:
        req["travelers"] = max(1, int(req.get("travelers") or 1))
    except (TypeError, ValueError):
        req["travelers"] = 1
    if not isinstance(req.get("preferences"), list):
        req["preferences"] = []
    if not isinstance(req.get("missing"), list):
        req["missing"] = []
    return req


def run_plan(user_text, history, model, emit):
    """完整规划流程。emit(event, data) 由路由层注入（SSE 或收集器）。

    返回 {"type": "clarify"|"plan", ...}
    """
    model = model or config.CHAT_MODEL

    emit("phase", {"text": "正在理解你的需求…"})
    req = extract_requirement(user_text, history, model)

    if req.get("missing"):
        question = (req.get("reply") or "想去哪里、玩几天呢？告诉我这两个信息就能开始规划。")
        return {"type": "clarify", "question": question, "requirement": req}

    if not req.get("destination") or not req.get("days"):
        return {"type": "clarify", "question": "想去哪里、玩几天呢？", "requirement": req}

    emit("phase", {"text": f"需求确认：{req['destination']} · {req['days']} 天"
                           f" · {req['travelers']} 人，正在调用工具收集信息…"})

    planner_prompt, _ = prompts.build_planner_prompts()
    messages = [
        {"role": "system", "content": planner_prompt},
        {"role": "user", "content": "旅行需求 JSON：" + json.dumps(req, ensure_ascii=False)},
    ]
    trace = []
    final = _tool_loop(messages, model, trace, emit)

    emit("phase", {"text": "工具信息已就绪，正在生成并校验行程…"})
    itinerary = _validate_itinerary(final, req.get("days"))
    budget = tools.compute_budget(itinerary, req.get("travelers"), req.get("budget_cny"))

    title = f"{itinerary['destination'] or req['destination']}{len(itinerary['days'])}日游"
    return {"type": "plan", "title": title, "requirement": req,
            "itinerary": itinerary, "budget": budget, "trace": trace,
            "model": model}


def run_adjust(plan_payload, instruction, model, emit=lambda e, d: None, expected_days=None):
    """行程调整：现有行程 + 一句指令 → 新行程（同一 JSON 契约）。

    expected_days 允许调整后天数多于原行程（如用户说「再加一天」），
    缺省按原行程天数校验。
    """
    model = model or config.CHAT_MODEL
    _, adjuster = prompts.build_planner_prompts()
    messages = [
        {"role": "system", "content": adjuster},
        {"role": "user", "content":
            "现有行程 JSON：\n" + json.dumps(plan_payload, ensure_ascii=False) +
            f"\n\n调整指令：{instruction}"},
    ]
    trace = []
    final = _tool_loop(messages, model, trace, emit)
    itinerary = _validate_itinerary(final, expected_days or len(plan_payload.get("days", [])))
    return {"itinerary": itinerary, "trace": trace}


def _same_place(a, b):
    """粗略判断两个目的地字符串是否指同一处（互相包含即视为相同）。"""
    a, b = (a or "").strip(), (b or "").strip()
    return bool(a) and bool(b) and (a in b or b in a)


def run_followup(user_text, history, draft, model, emit):
    """多轮会话：会话里已有行程草稿时，决定「在草稿上调整」还是「另起新规划」。

    draft：上一条规划消息的 meta（title / itinerary / budget / requirement / plan_id）。
    判定规则：
    - 新输入明确给出「目的地 + 天数」且目的地与草稿不同 → 全新规划（plan_id 置空）；
    - 其余情况（补充偏好 / 改某一天 / 压预算 / 信息不全）→ 在草稿行程上多轮精修，
      plan_id 沿用草稿的（已保存过的行程保存按钮显示「保存更新」）。
    """
    model = model or config.CHAT_MODEL
    emit("phase", {"text": "正在理解你的新需求…"})
    req = extract_requirement(user_text, history, model)

    draft_req = draft.get("requirement") or {}
    draft_itinerary = draft.get("itinerary") or {}
    draft_dest = (draft_itinerary.get("destination")
                  or draft_req.get("destination") or "").strip()
    new_dest = (req.get("destination") or "").strip()

    if new_dest and req.get("days") and not _same_place(new_dest, draft_dest):
        # 明确换了目的地 → 全新规划
        return run_plan(user_text, history, model, emit)

    # 在草稿基础上调整：可合并的新需求字段先合并，供预算核算
    emit("phase", {"text": "在现有行程基础上按你的要求调整…"})
    merged_req = dict(draft_req)
    for key in ("destination", "days", "travelers", "budget_cny"):
        if req.get(key):
            merged_req[key] = req[key]
    if req.get("preferences"):
        merged_req["preferences"] = req["preferences"]

    expected_days = max(len(draft_itinerary.get("days", [])), merged_req.get("days") or 0)
    result = run_adjust(draft_itinerary, user_text, model, emit,
                        expected_days=expected_days or None)
    itinerary = result["itinerary"]
    budget = tools.compute_budget(itinerary, merged_req.get("travelers") or 1,
                                  merged_req.get("budget_cny"))
    dest = (itinerary.get("destination") or merged_req.get("destination")
            or draft_dest or "行程")
    title = f"{dest}{len(itinerary['days'])}日游"
    return {"type": "plan", "title": title, "requirement": merged_req,
            "itinerary": itinerary, "budget": budget,
            "trace": (draft.get("trace") or []) + result["trace"],
            "model": model, "plan_id": draft.get("plan_id"), "adjusted": True}


# ===================== AI 行程评审 =====================

DIMENSIONS = [
    ("feasibility", "可行性"),
    ("budget", "预算"),
    ("pace", "节奏"),
    ("interest_match", "偏好匹配"),
    ("detail", "信息完整度"),
]


def _clamp_score(value, default=75):
    try:
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError):
        return default


def _normalize_review(data):
    """把评审 JSON 收敛成前端可稳定渲染的结构（缺字段给默认值，不抛异常）。"""
    if not isinstance(data, dict):
        raise llm.LLMError("structured", "评审结果不是 JSON 对象，请重试", 502)
    raw_dims = data.get("dimensions") if isinstance(data.get("dimensions"), dict) else {}
    dims = {}
    for key, label in DIMENSIONS:
        item = raw_dims.get(key) if isinstance(raw_dims.get(key), dict) else {}
        dims[key] = {
            "label": label,
            "score": _clamp_score(item.get("score")),
            "comment": str(item.get("comment") or "").strip()[:80],
        }
    issues = []
    for it in (data.get("issues") or []):
        if not isinstance(it, dict):
            continue
        severity = str(it.get("severity") or "medium").lower()
        issues.append({
            "severity": severity if severity in ("high", "medium", "low") else "medium",
            "day": _clamp_score(it.get("day"), 0) if it.get("day") else 0,
            "problem": str(it.get("problem") or "").strip()[:80],
            "fix": str(it.get("fix") or "").strip()[:120],
        })
    suggestions = [str(s).strip()[:100] for s in (data.get("suggestions") or []) if str(s).strip()]
    return {
        "overall_score": _clamp_score(data.get("overall_score")),
        "summary": str(data.get("summary") or "").strip()[:100],
        "dimensions": dims,
        "issues": issues[:8],
        "suggestions": suggestions[:5],
    }


def run_review(requirement, itinerary, budget, model=None):
    """第二模型交叉评审：返回结构化评分 + 问题清单 + 优化建议。"""
    model = model or config.REVIEW_MODEL
    msgs = prompts.build_review_prompts(requirement, itinerary, budget)
    resp = llm.chat(msgs, model=model, temperature=0.2, max_tokens=1500, endpoint="review")
    review = _normalize_review(llm.parse_json_loose(resp["content"]))
    review.update({
        "model": model,
        "latency_ms": resp["latency_ms"],
        "usage": resp["usage"],
        "cost_cny": resp["cost_cny"],
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return review


def _plan_stats(plan):
    """从行程 JSON 提取结构统计，供模型对比页逐项比较。"""
    days = plan.get("days") or []
    by_type = {}
    total_cost = 0
    items = 0
    for d in days:
        for it in (d.get("items") or []):
            t = it.get("type") or "其他"
            by_type[t] = by_type.get(t, 0) + 1
            try:
                total_cost += max(0, int(it.get("cost_cny") or 0))
            except (TypeError, ValueError):
                pass
            items += 1
    return {"days": len(days), "items": items, "by_type": by_type,
            "total_cost": total_cost, "destination": plan.get("destination") or "",
            "summary": plan.get("summary") or ""}


def run_compare(requirement_text, models):
    """双模型对比：同一 Prompt 一次性生成精简行程，返回各自结果/耗时/token。

    用流式累加（非流式长输出易踩整体超时）；流式 usage 通过 usage_out 回填。
    生成结束后追加「AI 评审官」：用 REVIEW_MODEL 对两份行程五维打分，
    供前端渲染雷达图；评审失败不影响对比主流程。
    """
    results = []
    for m in models:
        msgs = [{"role": "user", "content": prompts.COMPARE_ONESHOT.format(requirement=requirement_text)}]
        started = time.time()
        item = {"model": m}
        usage = {}
        try:
            buf = []
            for piece in llm.chat_stream(msgs, model=m, temperature=0.4,
                                         max_tokens=1600, endpoint="compare",
                                         usage_out=usage):
                buf.append(piece)
            content = "".join(buf)
            item["latency_ms"] = int((time.time() - started) * 1000)
            item["chars"] = len(content)
            item["usage"] = usage
            item["cost_cny"] = config.estimate_cost(
                m, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0)
            try:
                item["plan"] = llm.parse_json_loose(content)
                item["ok"] = True
                item["stats"] = _plan_stats(item["plan"])
            except llm.LLMError as exc:
                item["ok"] = False
                item["error"] = exc.message
                item["raw"] = content[:400]
        except llm.LLMError as exc:
            item["ok"] = False
            item["latency_ms"] = int((time.time() - started) * 1000)
            item["error"] = exc.message
        results.append(item)

    # AI 评审官打分：第三个模型交叉评审两份行程，避免同源自评偏高
    for item in results:
        if not item.get("ok"):
            continue
        plan = item["plan"]
        req = {"destination": plan.get("destination") or "",
               "days": len(plan.get("days") or []), "raw": requirement_text}
        try:
            budget = tools.compute_budget(plan, 1, None)
            item["review"] = run_review(req, plan, budget)
        except Exception as exc:
            item["review"] = None
            item["review_error"] = str(exc)
    return results
