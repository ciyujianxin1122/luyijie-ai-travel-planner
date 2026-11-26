# -*- coding: utf-8 -*-
"""集中配置：模型目录、鉴权、路径、检索参数。

设计原则：
- 所有可变项通过环境变量覆盖，换模型/换供应商只改这里（答辩常问题）；
- API Key 只从服务端环境变量读取，绝不进入前端或代码；
- 模型单价只用于「用量估算」展示，实际账单以阿里云百炼控制台为准。
"""
import os
import secrets
from pathlib import Path

# 本文件位于 <项目根>/backend/，因此项目根是上一级目录
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
KNOWLEDGE_DIR = BASE_DIR / "knowledge"


def _load_dotenv():
    """读取项目根目录 .env，仅补全「尚未设置」的环境变量。

    好处：本地开发不用每次手动 set 环境变量；.env 只在本地存在，
    Key 不会写死在启动脚本里，方便演示与分发。
    """
    path = BASE_DIR / ".env"
    if not path.exists():
        return
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except Exception:
        pass


_load_dotenv()

# ===== 模型服务（OpenAI 兼容接口） =====
API_KEY = os.getenv("DASHSCOPE_API_KEY", "").strip()
BASE_URL = os.getenv(
    "DASHSCOPE_BASE_URL",
    "https://dashscope.aliyuncs.com/compatible-mode/v1",
).rstrip("/")

# 默认模型：主模型负责复杂规划，快模型负责拒答生成/对比基线，评审模型用于交叉评审
CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen4-max")
FAST_MODEL = os.getenv("FAST_MODEL", "deepseek-v4.1-flash")
EMBED_MODEL = os.getenv("EMBED_MODEL", "qwen3.7-text-embedding-flash")
REVIEW_MODEL = os.getenv("REVIEW_MODEL", "deepseek-v4.1-flash")

# 思考模式开关。主模型默认开启深度思考会显著增加延迟与 token，
# 故默认关闭；确需更深推理时设 ENABLE_THINKING=1。
ENABLE_THINKING = os.getenv("ENABLE_THINKING", "0") == "1"

# ===== 模型目录（前端下拉 + 用量计价 + 免费额度倒计时） =====
# price_in / price_out：人民币元 / 1K tokens，仅作额度估算，非官方账单
# quota_days：免费额度剩余天数（从 QUOTA_BASE_DATE 起自动递减，过期自动归零）
# status: "active" 正常可用；"deprecated" 已下线（不进下拉，但保留计价历史）
# replaced_by：该模型到期后的替代模型 id，方便后续一键切换
# role: "chat" 对话模型（默认）；"embed" 向量模型（不进对话下拉，仅展示额度）
# 说明：单价为本地估算，仅用于用量页展示；实际账单以服务商控制台为准。
from datetime import date
QUOTA_BASE_DATE = date(2026, 11, 11)  # 额度起始日：换模型/续期时改这里，days_remaining 自动重算
MODEL_CATALOG = [
    {"id": "qwen4-max", "label": "通义千问 4 Max", "vendor": "阿里云百炼",
     "tier": "旗舰", "price_in": 0.020, "price_out": 0.060,
     "quota_days": 30, "status": "active",
     "note": "综合能力最强，默认主模型，适合多日复杂行程"},
    {"id": "qwen3.8-27b", "label": "通义千问 3.8 27B", "vendor": "阿里云百炼",
     "tier": "均衡", "price_in": 0.004, "price_out": 0.012,
     "quota_days": 45, "status": "active",
     "note": "大参数均衡模型，性价比高"},
    {"id": "deepseek-v4.1-flash", "label": "DeepSeek V4.1 Flash", "vendor": "深度求索",
     "tier": "轻量", "price_in": 0.001, "price_out": 0.002,
     "quota_days": 32, "status": "active",
     "note": "延迟最低，用于拒答生成与对比基线，并作跨厂商评审官"},
    {"id": "MiniMax-M2.5", "label": "MiniMax M2.5", "vendor": "MiniMax",
     "tier": "均衡", "price_in": 0.003, "price_out": 0.009,
     "quota_days": 40, "status": "active",
     # 推理模型：enable_thinking 只接受 True，传 False 会被服务端拒绝（400 InvalidParameter）
     "force_thinking": True,
     "note": "推理模型，多厂商对比候选（思考强制开启，延迟与 token 偏高）"},
    {"id": "kimi-k3.1-pro", "label": "Kimi K3.1 Pro", "vendor": "月之暗面",
     "tier": "均衡", "price_in": 0.004, "price_out": 0.012,
     "quota_days": 83, "status": "active",
     # 月之暗面同系列模型拒绝 temperature < 0.6（400 InvalidParameter），请求前自动钳制
     "temp_min": 0.6,
     "note": "长上下文见长，适合长行程与资料整理（由 kimi-k3 升级而来）"},
    {"id": "qwen3.7-text-embedding-flash", "label": "通义千问 3.7 Embedding Flash", "vendor": "阿里云百炼",
     "tier": "向量", "role": "embed", "price_in": 0.0007, "price_out": 0.0,
     "quota_days": 19, "status": "active",
     "note": "知识库向量化专用，1024 维"},
]

AVAILABLE_MODELS = [m["id"] for m in MODEL_CATALOG]
MODEL_INDEX = {m["id"]: m for m in MODEL_CATALOG}
if REVIEW_MODEL not in AVAILABLE_MODELS:
    REVIEW_MODEL = "deepseek-v4.1-flash"


def days_remaining(model):
    """返回该模型免费额度的剩余天数（从 QUOTA_BASE_DATE 起递减，过期返回 0）。

    用法：换模型或续期时，只需改 MODEL_CATALOG 里的 quota_days 和 QUOTA_BASE_DATE，
    用量统计页的倒计时进度条会自动更新。
    """
    item = MODEL_INDEX.get(model)
    if not item or item.get("quota_days") is None:
        return None
    elapsed = (date.today() - QUOTA_BASE_DATE).days
    return max(0, item["quota_days"] - max(0, elapsed))


def selectable_models():
    """前端下拉可选的对话模型：状态为 active 且非向量模型。"""
    return [m for m in MODEL_CATALOG if m.get("status") == "active" and m.get("role", "chat") == "chat"]


def price_of(model):
    """返回 (输入单价, 输出单价)，单位：元 / 1K tokens。未知模型按旗舰价保守估算。"""
    item = MODEL_INDEX.get(model)
    if not item:
        return 0.020, 0.060
    return item["price_in"], item["price_out"]


def estimate_cost(model, tokens_in, tokens_out):
    """按目录单价估算一次调用成本（元）。"""
    p_in, p_out = price_of(model)
    return round((max(0, tokens_in) * p_in + max(0, tokens_out) * p_out) / 1000, 6)


# ===== RAG 检索参数 =====
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "420"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "60"))
TOP_K = int(os.getenv("TOP_K", "4"))
# 相似度下限：低于此值的片段视为不相关，直接拒答（避免拿无关资料硬答 + 节省模型额度）
MIN_SIM = float(os.getenv("MIN_SIM", "0.35"))

# ===== Agent 参数 =====
MAX_TOOL_CALLS = int(os.getenv("MAX_TOOL_CALLS", "5"))  # 单次规划最多工具调用数

# ===== 上传限制 =====
MAX_UPLOAD_MB = 2
ALLOWED_EXT = {".txt", ".md"}
MAX_QUESTION_LEN = 2000


# ===== 鉴权与登录态 =====
def _load_secret_key():
    """优先环境变量；否则在 data/ 生成并持久化，避免每次重启登录态失效。"""
    env = os.getenv("FLASK_SECRET_KEY", "").strip()
    if env:
        return env
    path = DATA_DIR / ".secret_key"
    try:
        if path.exists():
            existing = path.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        key = secrets.token_hex(32)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(key, encoding="utf-8")
        return key
    except Exception:
        return "lvji-dev-fallback-change-me"


SECRET_KEY = _load_secret_key()
SESSION_DAYS = 7
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"  # 公网 HTTPS 部署时可置 1

# 种子账号（首次建库写入；登录页有提示，便于老师/助教直接体验）
SEED_ADMIN = {"username": "admin", "password": "admin123", "display_name": "管理员"}
SEED_USER = {"username": "demo", "password": "demo123", "display_name": "体验用户"}

# ===== 运行参数 =====
PORT = int(os.getenv("PORT", "5000"))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

KEY_CONFIGURED = bool(API_KEY)
