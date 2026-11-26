# -*- coding: utf-8 -*-
"""模型服务客户端：DashScope OpenAI 兼容接口封装。

统一处理：
- 鉴权 Key 缺失、HTTP 错误分级（401/400/429/5xx）、网络与超时；
- 对话（普通 / 流式）、向量化（自动分批）；
- 模型输出 JSON 的宽松解析（剥离围栏、截取首尾大括号、去尾逗号）；
- 每次调用写 api_logs（token / 估算成本 / 所属用户），支撑「用量统计」页。

请求上下文用 contextvars 传递 user_id / session_id：SPA 的 SSE 在子线程执行，
路由层用 contextvars.copy_context() 把上下文带进工作线程，避免逐层传参。
"""
import contextvars
import json
import re
import time

import requests

import config
from db import log_api_call

_CTX = contextvars.ContextVar("lvji_request_ctx", default={})


def set_context(user_id=None, session_id=None):
    _CTX.set({"user_id": user_id, "session_id": session_id})


def update_context(**kwargs):
    ctx = dict(_CTX.get() or {})
    ctx.update(kwargs)
    _CTX.set(ctx)


def get_context():
    return dict(_CTX.get() or {})


class LLMError(Exception):
    """带类型与 HTTP 状态码的业务异常，路由层统一转成 JSON。"""

    def __init__(self, type_, message, status=502):
        super().__init__(message)
        self.type = type_
        self.message = message
        self.status = status

    def to_dict(self):
        return {"type": self.type, "message": self.message, "status": self.status}


def _headers():
    if not config.API_KEY:
        raise LLMError("config", "未配置 DASHSCOPE_API_KEY，请设置环境变量后重启服务", 503)
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config.API_KEY}",
    }


def _classify_http(status, text):
    """把上游 HTTP 错误翻译成可行动的中文提示。"""
    detail = (text or "")[:300]
    # 账号欠费/停服：DashScope 用 400 + type=Arrearage 返回，需单独识别（易被误判为参数错误）
    if "Arrearage" in detail or "overdue-payment" in detail:
        return LLMError("arrears",
                        "模型服务不可用：DashScope 账号欠费或额度已用尽（Arrearage）。"
                        "请登录阿里云百炼控制台充值后重试，代码无需改动。", 402)
    if status == 401:
        return LLMError("auth", f"API Key 无效或未生效（401）。请检查 DASHSCOPE_API_KEY。{detail}", 502)
    if status == 400:
        return LLMError("request", f"模型请求参数有误（400）：{detail}", 502)
    if status == 404:
        return LLMError("request", f"模型或接口不存在（404），请检查模型名与 BASE_URL。{detail}", 502)
    if status == 429:
        return LLMError("rate_limit", "调用过于频繁或额度不足（429），请稍后重试。", 502)
    if status >= 500:
        return LLMError("server", f"模型服务暂时不可用（{status}），请稍后重试。{detail}", 502)
    return LLMError("server", f"模型调用失败（{status}）：{detail}", 502)


def _clamp_temperature(model, temperature):
    """按模型目录的 temp_min / temp_max 钳制温度。

    月之暗面同系列模型（如 kimi-k3.1-pro）拒绝 temperature < 0.6
    （400 InvalidParameter），约束写在 MODEL_CATALOG 里，请求前统一钳制，
    调用方无需感知差异。
    """
    item = config.MODEL_INDEX.get(model) or {}
    t = temperature
    if item.get("temp_min") is not None:
        t = max(t, item["temp_min"])
    if item.get("temp_max") is not None:
        t = min(t, item["temp_max"])
    return t


def _payload(messages, model, temperature, max_tokens, stream=False):
    """统一构造请求体；按开关注入思考模式控制（关闭可大幅降延迟与 token）。

    逐模型覆盖：部分推理模型（如 MiniMax-M2.5）的 enable_thinking 只接受 True，
    传 False 会被服务端以 400 拒绝，因此在目录里用 force_thinking 标记后强制开启。
    """
    body = {
        "model": model,
        "messages": messages,
        "temperature": _clamp_temperature(model, temperature),
        "max_tokens": max_tokens,
    }
    if stream:
        body["stream"] = True
        # 让流式响应在最后一块带上 usage，用于精确统计 token 与成本
        body["stream_options"] = {"include_usage": True}
    item = config.MODEL_INDEX.get(model) or {}
    body["enable_thinking"] = True if item.get("force_thinking") else config.ENABLE_THINKING
    return body


def _record(endpoint, model, latency_ms, status, detail="", usage=None, estimated=False):
    """落库：带 token、估算成本、当前用户/会话。"""
    usage = usage or {}
    tokens_in = int(usage.get("prompt_tokens") or 0)
    tokens_out = int(usage.get("completion_tokens") or 0)
    cost = config.estimate_cost(model, tokens_in, tokens_out)
    ctx = get_context()
    note = detail
    if estimated:
        note = f"{detail} tokens估算".strip()
    log_api_call(endpoint, model, latency_ms, status, note,
                 tokens_in=tokens_in, tokens_out=tokens_out, cost=cost,
                 user_id=ctx.get("user_id"), session_id=ctx.get("session_id"))


def chat(messages, model=None, temperature=0.4, max_tokens=1600, endpoint="chat"):
    """一次非流式对话，返回 content / usage / cost / latency。"""
    model = model or config.CHAT_MODEL
    headers = _headers()
    payload = _payload(messages, model, temperature, max_tokens)
    started = time.time()
    try:
        resp = requests.post(
            f"{config.BASE_URL}/chat/completions",
            json=payload,
            headers=headers,
            timeout=120,
        )
    except requests.exceptions.Timeout:
        latency = int((time.time() - started) * 1000)
        _record(endpoint, model, latency, "timeout")
        raise LLMError("timeout", "模型响应超时，请稍后重试或减少题量", 504)
    except requests.exceptions.RequestException as exc:
        latency = int((time.time() - started) * 1000)
        _record(endpoint, model, latency, "network", str(exc))
        raise LLMError("network", "无法连接模型服务，请检查网络或 BASE_URL", 502)

    latency = int((time.time() - started) * 1000)
    if resp.status_code != 200:
        err = _classify_http(resp.status_code, resp.text)
        _record(endpoint, model, latency, err.type, resp.text[:200])
        raise err

    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        _record(endpoint, model, latency, "bad_response", resp.text[:200])
        raise LLMError("server", "模型返回格式异常（缺少 choices/message 字段）", 502)

    usage = data.get("usage") or {}
    cost = config.estimate_cost(model, int(usage.get("prompt_tokens") or 0),
                                int(usage.get("completion_tokens") or 0))
    _record(endpoint, model, latency, "ok", f"tokens={usage.get('total_tokens', '?')}", usage)
    return {
        "content": content or "",
        "model": model,
        "latency_ms": latency,
        "usage": usage,
        "cost_cny": cost,
    }


def chat_stream(messages, model=None, temperature=0.4, max_tokens=1800, endpoint="chat_stream",
                usage_out=None):
    """流式对话，返回生成器（逐个 yield 文本增量）。

    usage_out 传入一个 dict 可回填 usage（流式收尾时记录）；上游未返回 usage 时按字符数估算。
    """
    model = model or config.CHAT_MODEL
    headers = _headers()
    payload = _payload(messages, model, temperature, max_tokens, stream=True)
    started = time.time()
    try:
        resp = requests.post(
            f"{config.BASE_URL}/chat/completions",
            json=payload,
            headers=headers,
            timeout=(15, 180),
            stream=True,
        )
    except requests.exceptions.Timeout:
        _record(endpoint, model, int((time.time() - started) * 1000), "timeout")
        raise LLMError("timeout", "模型连接超时，请稍后重试", 504)
    except requests.exceptions.RequestException as exc:
        _record(endpoint, model, int((time.time() - started) * 1000), "network", str(exc))
        raise LLMError("network", "无法连接模型服务，请检查网络或 BASE_URL", 502)

    if resp.status_code != 200:
        text = resp.text[:300]
        err = _classify_http(resp.status_code, text)
        _record(endpoint, model, int((time.time() - started) * 1000), err.type, text)
        resp.close()
        raise err

    # 兼容模式响应头常常不带 charset，requests 会退回 ISO-8859-1，导致中文乱码
    resp.encoding = "utf-8"

    def generate():
        usage = {}
        output_chars = 0
        try:
            for raw in resp.iter_lines(decode_unicode=True):
                if raw is None:
                    continue
                line = raw.strip()
                if not line or line.startswith(":"):
                    continue
                if not line.startswith("data:"):
                    continue
                payload_text = line[5:].strip()
                if payload_text in ("[DONE]", ""):
                    break
                try:
                    obj = json.loads(payload_text)
                except json.JSONDecodeError:
                    continue
                if obj.get("usage"):
                    usage = obj["usage"]
                choices = obj.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                text = delta.get("content")
                if text:
                    output_chars += len(text)
                    yield text
        finally:
            resp.close()
            estimated = not usage
            if estimated:
                # 经验值：中文约 0.7 token/字；输入侧按消息总字数估算
                prompt_chars = sum(len(m.get("content") or "") for m in messages)
                usage = {"prompt_tokens": int(prompt_chars * 0.7),
                         "completion_tokens": int(output_chars * 0.7)}
            if usage_out is not None:
                usage_out.update(usage)
                usage_out["estimated"] = estimated
            _record(endpoint, model, int((time.time() - started) * 1000), "ok",
                    f"tokens={usage.get('prompt_tokens', 0)}+{usage.get('completion_tokens', 0)}",
                    usage, estimated)

    return generate()


def embed(texts, model=None, endpoint="embedding"):
    """批量向量化。DashScope 单次 batch 有上限，这里按 10 条一批。"""
    model = model or config.EMBED_MODEL
    if not texts:
        return []
    headers = _headers()
    vectors = []
    started = time.time()
    total_tokens = 0
    for i in range(0, len(texts), 10):
        batch = texts[i:i + 10]
        payload = {"model": model, "input": batch, "encoding_format": "float"}
        try:
            resp = requests.post(
                f"{config.BASE_URL}/embeddings",
                json=payload,
                headers=headers,
                timeout=90,
            )
        except requests.exceptions.Timeout:
            _record(endpoint, model, int((time.time() - started) * 1000), "timeout")
            raise LLMError("timeout", "向量化请求超时，请稍后重试", 504)
        except requests.exceptions.RequestException as exc:
            _record(endpoint, model, int((time.time() - started) * 1000), "network", str(exc))
            raise LLMError("network", "无法连接向量化服务，请检查网络", 502)

        if resp.status_code != 200:
            err = _classify_http(resp.status_code, resp.text)
            _record(endpoint, model, int((time.time() - started) * 1000), err.type, resp.text[:200])
            raise err

        try:
            body = resp.json()
            data = body.get("data") or []
            data = sorted(data, key=lambda item: item.get("index", 0))
            vectors.extend(item["embedding"] for item in data)
            total_tokens += int((body.get("usage") or {}).get("total_tokens") or 0)
        except (ValueError, KeyError, TypeError):
            _record(endpoint, model, int((time.time() - started) * 1000), "bad_response")
            raise LLMError("server", "向量化返回格式异常（缺少 data/embedding）", 502)

    if len(vectors) != len(texts):
        raise LLMError("server", f"向量数量不匹配：期望 {len(texts)}，实际 {len(vectors)}", 502)
    _record(endpoint, model, int((time.time() - started) * 1000), "ok", f"batch={len(texts)}",
            {"prompt_tokens": total_tokens})
    return vectors


def parse_json_loose(text):
    """宽松解析模型 JSON：剥围栏、截取首尾大括号、去尾逗号。"""
    if not text or not text.strip():
        raise LLMError("structured", "模型没有返回内容，请重试", 502)
    raw = text.strip()
    raw = re.sub(r"^```(?:json|JSON)?\s*", "", raw)
    raw = re.sub(r"\s*```\s*$", "", raw)
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise LLMError("structured", "模型输出不是 JSON 对象，请重试", 502)
    candidate = raw[start:end + 1]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        fixed = re.sub(r",\s*([}\]])", r"\1", candidate)
        try:
            return json.loads(fixed)
        except json.JSONDecodeError:
            raise LLMError("structured", "模型输出的 JSON 无法解析，请重试", 502)
