# -*- coding: utf-8 -*-
"""SQLite 数据访问层：建表、幂等迁移、调用日志（含 token 与成本）。

表设计说明：
- users：账号与角色（admin / user）、启停状态（active / disabled）；
- sessions / messages：多轮对话（问答与规划两种模式）与会话持久化，按 user_id 隔离；
- documents / chunks：知识库文档与切分块（向量缓存在内存 + JSON 文件）；
- plans：结构化行程（含工具轨迹、预算快照、AI 评审结果、只读分享 token）；
- api_logs：模型调用观测（耗时/状态/token/估算成本），支撑「用量统计」页与工程质量加分项。
"""
import sqlite3
from contextlib import contextmanager

import config

DB_PATH = config.DATA_DIR / "travel.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'user',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT '新会话',
    mode TEXT NOT NULL DEFAULT 'chat',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    meta_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL UNIQUE,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    FOREIGN KEY (doc_id) REFERENCES documents(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);

CREATE TABLE IF NOT EXISTS plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    title TEXT NOT NULL,
    destination TEXT NOT NULL,
    days INTEGER NOT NULL DEFAULT 1,
    budget_cny INTEGER,
    payload_json TEXT NOT NULL,
    budget_json TEXT NOT NULL DEFAULT '{}',
    trace_json TEXT NOT NULL DEFAULT '[]',
    requirement_json TEXT NOT NULL DEFAULT '{}',
    review_json TEXT NOT NULL DEFAULT '{}',
    share_token TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_plans_dest ON plans(destination);

CREATE TABLE IF NOT EXISTS api_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint TEXT NOT NULL,
    model TEXT NOT NULL,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""

# 增量列：(表名, 列名, 列定义)。SQLite 不支持 ADD COLUMN IF NOT EXISTS，用 PRAGMA 判断后逐条补。
MIGRATIONS = [
    ("sessions", "user_id", "INTEGER"),
    ("plans", "user_id", "INTEGER"),
    ("plans", "share_token", "TEXT"),
    ("plans", "review_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("plans", "requirement_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("api_logs", "user_id", "INTEGER"),
    ("api_logs", "session_id", "INTEGER"),
    ("api_logs", "tokens_in", "INTEGER NOT NULL DEFAULT 0"),
    ("api_logs", "tokens_out", "INTEGER NOT NULL DEFAULT 0"),
    ("api_logs", "cost_cny", "REAL NOT NULL DEFAULT 0"),
]


def connect():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _columns(conn, table):
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def init_db():
    """建表 + 幂等迁移。旧库升级时把无主数据归给管理员账号。"""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.executescript(SCHEMA)
        for table, column, ddl in MIGRATIONS:
            if column not in _columns(conn, table):
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_plans_user ON plans(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_plans_share ON plans(share_token)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_user ON api_logs(user_id)")

    import auth  # 延迟导入避免循环依赖
    auth.seed_users()
    with get_db() as conn:
        admin = conn.execute("SELECT id FROM users WHERE role = 'admin' ORDER BY id LIMIT 1").fetchone()
        if admin:
            conn.execute("UPDATE sessions SET user_id = ? WHERE user_id IS NULL", (admin["id"],))
            conn.execute("UPDATE plans SET user_id = ? WHERE user_id IS NULL", (admin["id"],))
            conn.execute("UPDATE api_logs SET user_id = ? WHERE user_id IS NULL", (admin["id"],))


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


def log_api_call(endpoint, model, latency_ms, status, detail="",
                 tokens_in=0, tokens_out=0, cost=0.0, user_id=None, session_id=None):
    """记录一次模型调用；日志失败不影响主流程。"""
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO api_logs (endpoint, model, latency_ms, status, detail, "
                "tokens_in, tokens_out, cost_cny, user_id, session_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (endpoint, model or "-", int(latency_ms), status, (detail or "")[:300],
                 int(tokens_in or 0), int(tokens_out or 0), float(cost or 0),
                 user_id, session_id),
            )
    except Exception:
        pass
