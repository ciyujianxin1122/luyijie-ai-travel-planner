#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""本地演示后端：静态页面 + POST /api/login

用法：
    cd 草稿
    python server.py
    浏览器打开 http://127.0.0.1:8080/

接口契约：
    POST /api/login  请求 {username, password}
    成功 200  {success: true,  code: 0,   message, token}
    失败 401  {success: false, code: 401, message}
"""

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

PORT = 8080  # 避开 Django 默认的 8000

# 演示账号：以后换成数据库查询即可，前端契约完全不用改
USERS = {
    "admin": {"password": "admin123", "token": "demo-token-0001"},
}


class Handler(SimpleHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, status, body):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self._cors()
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        path = self.path.split("?")[0]
        if path != "/api/login":
            self._send_json(404, {"success": False, "code": 404, "message": "Not Found"})
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(payload, dict):
                payload = {}
        except (ValueError, TypeError):
            payload = {}

        username = str(payload.get("username", ""))
        password = str(payload.get("password", ""))

        user = USERS.get(username)
        if user and user["password"] == password:
            self._send_json(200, {
                "success": True,
                "code": 0,
                "message": "登录成功",
                "token": user["token"],
            })
        else:
            self._send_json(401, {
                "success": False,
                "code": 401,
                "message": "用户名或密码不正确",
            })


if __name__ == "__main__":
    print("演示后端已启动: http://127.0.0.1:%d/" % PORT)
    print("接口地址: POST /api/login")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
