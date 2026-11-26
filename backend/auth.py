# -*- coding: utf-8 -*-
"""账号与权限：注册/登录/登出、会话身份解析、角色校验。

实现选择（答辩可讲）：
- 密码用 werkzeug 的 PBKDF2-SHA256 加盐哈希，数据库只存哈希；
- 登录态用 Flask 签名 Cookie（itsdangerous 签名，服务端无状态），不引入 JWT/Redis；
- 角色只有两种：admin（可管理用户、维护知识库）与 user（只能操作自己的会话与行程）。
"""
import re
from datetime import datetime

from flask import g, jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash

import config
from db import get_db

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
MIN_PASSWORD_LEN = 6


class AuthError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def hash_password(password):
    return generate_password_hash(password, method="pbkdf2:sha256:260000")


def verify_password(password, password_hash):
    try:
        return check_password_hash(password_hash or "", password or "")
    except Exception:
        return False


def validate_credentials(username, password, display_name=""):
    username = (username or "").strip()
    if not USERNAME_RE.match(username):
        raise AuthError("用户名需为 3-20 位字母、数字或下划线")
    if len(password or "") < MIN_PASSWORD_LEN:
        raise AuthError(f"密码至少 {MIN_PASSWORD_LEN} 位")
    if len(display_name or "") > 20:
        raise AuthError("昵称最多 20 个字符")
    return username


def create_user(username, password, display_name="", role="user", status="active"):
    username = validate_credentials(username, password, display_name)
    with get_db() as conn:
        exists = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if exists:
            raise AuthError("该用户名已被占用", 409)
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, display_name, role, status) "
            "VALUES (?, ?, ?, ?, ?)",
            (username, hash_password(password), (display_name or username).strip(),
             role if role in ("admin", "user") else "user",
             status if status in ("active", "disabled") else "active"),
        )
        user_id = int(cur.lastrowid)
    # 事务已提交，另开连接读取才能看到新行
    return get_user(user_id)


def get_user(user_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return None
    user = dict(row)
    user.pop("password_hash", None)
    return user


def find_by_username(username):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return dict(row) if row else None


def seed_users():
    """首次启动写入两个演示账号（登录页有提示，便于直接体验两种角色）。"""
    with get_db() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    if count:
        return
    create_user(config.SEED_ADMIN["username"], config.SEED_ADMIN["password"],
                config.SEED_ADMIN["display_name"], role="admin")
    create_user(config.SEED_USER["username"], config.SEED_USER["password"],
                config.SEED_USER["display_name"], role="user")


def authenticate(username, password):
    """校验账号密码；失败抛 AuthError。成功时更新最后登录时间。"""
    user = find_by_username((username or "").strip())
    if not user or not verify_password(password, user["password_hash"]):
        raise AuthError("用户名或密码错误", 401)
    if user["status"] != "active":
        raise AuthError("账号已被管理员停用，请联系管理员", 403)
    with get_db() as conn:
        conn.execute("UPDATE users SET last_login_at = datetime('now','localtime') WHERE id = ?",
                     (user["id"],))
    user.pop("password_hash", None)
    return user


def login_session(user):
    session.clear()
    session["uid"] = user["id"]
    session["username"] = user["username"]
    session["role"] = user["role"]
    session.permanent = True


def logout_session():
    session.clear()


def current_user():
    """从签名 Cookie 还原当前用户；禁用/删除后立即失效。结果缓存在请求上下文 g。"""
    if hasattr(g, "user"):
        return g.user
    user = None
    uid = session.get("uid")
    if uid:
        user = get_user(uid)
        if user and user["status"] != "active":
            session.clear()
            user = None
    g.user = user
    return user


def is_admin():
    user = current_user()
    return bool(user and user["role"] == "admin")


def unauthorized(message="请先登录"):
    return jsonify({"status": "error",
                    "error": {"type": "auth", "message": message, "status": 401}}), 401


def forbidden(message="没有权限执行该操作"):
    return jsonify({"status": "error",
                    "error": {"type": "forbidden", "message": message, "status": 403}}), 403


def touch_login_time(user_id):
    with get_db() as conn:
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?",
                     (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), user_id))
