# -*- coding: utf-8 -*-
"""用 Playwright 生成报告用功能截图（附录 A，浅色主题为主，2x 高清）。

运行（先确保 Flask 已启动 http://127.0.0.1:5000）：
    python scripts/screenshot_appendix.py

截图保存到 docs/shots/。浅色「晨雾」为主，仅最后一张深色用于展示双主题。
"""
import os
import sys
from pathlib import Path

BASE = "http://127.0.0.1:5000"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "shots"
OUT.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(ROOT / ".pw-browsers"))

from playwright.sync_api import sync_playwright  # noqa: E402


def screenshot(page, name, full=False):
    f = OUT / f"{name}.png"
    page.wait_for_timeout(400)
    page.screenshot(path=str(f), full_page=full)
    print(f"  [OK] {f.name}")
    return f


def login(page, username, password):
    page.goto(f"{BASE}/login", wait_until="networkidle", timeout=30000)
    page.fill("#username", username)
    page.fill("#password", password)
    page.click("#submitBtn")
    page.wait_for_load_state("networkidle", timeout=30000)
    page.wait_for_timeout(600)


def light(page):
    page.evaluate("window.LvjiTheme && window.LvjiTheme.set('light', false)")
    page.wait_for_timeout(300)


def main():
    with sync_playwright() as p:
        # 用本机 Chrome（channel="chrome"），无需额外下载 playwright chromium
        browser = p.chromium.launch(headless=True, channel="chrome")
        ctx = browser.new_context(
            viewport={"width": 1440, "height": 900},
            device_scale_factor=2,  # 2x 高清
            locale="zh-CN",
        )
        page = ctx.new_page()

        # ---------- 未登录页（浅色） ----------
        page.goto(f"{BASE}/login", wait_until="networkidle", timeout=30000)
        light(page)
        screenshot(page, "B01-login-light")
        page.click(".auth-tab[data-tab='register']")
        page.wait_for_timeout(400)
        screenshot(page, "B02-register-light")

        # ---------- 管理员登录，全程浅色 ----------
        login(page, "admin", "admin123")
        light(page)
        screenshot(page, "B03-plan-empty-light")

        # B04 多轮会话 + 保存条：加载最近的规划会话（含多轮 plan 卡片与保存按钮）
        items = page.locator(".session-item")
        if items.count() > 0:
            items.first.click()
            page.wait_for_timeout(1500)
            page.locator("#planFlow").evaluate("el => el.scrollTop = el.scrollHeight")
            page.wait_for_timeout(400)
            screenshot(page, "B04-plan-multiturn-light")

        # B05a 知识问答空态（像素夜景 + 3 个案例按钮）
        page.click(".nav-btn[data-view='chat']")
        page.wait_for_timeout(600)
        screenshot(page, "B05a-chat-empty-light")

        # B05b 知识问答：真实提问，等引用块出现
        page.fill("#chatInput", "去高原旅行要注意什么？")
        page.click("#chatSend")
        try:
            page.wait_for_selector(".msg.bot .cite, .msg.bot", timeout=90000)
            page.wait_for_timeout(6000)  # 等流式收尾
        except Exception:
            pass
        screenshot(page, "B05-chat-rag-light")

        # B06 我的行程列表
        page.click(".nav-btn[data-view='trips']")
        page.wait_for_timeout(800)
        screenshot(page, "B06-trips-list-light")

        # B07 行程详情（天 tab 滚动区 + 操作按钮）
        cards = page.locator(".trip-item")
        if cards.count() > 0:
            cards.first.click()
            page.wait_for_timeout(1200)
            screenshot(page, "B07-trip-detail-light")

        # B08/B09 模型对比：真实跑一次（flash vs deepseek，快且便宜）
        page.click(".nav-btn[data-view='compare']")
        page.wait_for_timeout(400)
        page.select_option("#modelA", "qwen4-max")
        page.select_option("#modelB", "deepseek-v4.1-flash")
        page.fill("#compareInput", "2天苏州，喜欢园林和面食，人均1200")
        page.click("#compareForm .send-btn")
        try:
            page.wait_for_selector(".radar-card", timeout=240000)
            page.wait_for_timeout(800)
            # B08 上半区：双列模型卡片 + VS + 指标对比表
            page.locator(".compare-box").evaluate("el => el.scrollTop = 0")
            page.wait_for_timeout(300)
            screenshot(page, "B08-compare-metrics-light")
            # B09 下半区：左评审说明 / 右五维雷达图
            page.locator(".cmp-bottom-row").scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            screenshot(page, "B09-compare-radar-light")
        except Exception as e:
            print(f"  [!!] 对比页截图失败：{e}")

        # B10 用量统计（含免费额度倒计时）
        page.click(".nav-btn[data-view='usage']")
        page.wait_for_timeout(1500)
        screenshot(page, "B10-usage-light")
        try:
            page.locator(".usage-view").evaluate("el => el.scrollTop = el.scrollHeight")
            page.wait_for_timeout(500)
            screenshot(page, "B10b-usage-quota-light")
        except Exception as e:
            print(f"  [!!] 额度区截图失败：{e}")

        # B11 用户管理（管理员）
        page.click(".nav-btn[data-view='admin']")
        page.wait_for_timeout(1200)
        screenshot(page, "B11-admin-users-light")

        # B12 观测抽屉
        page.click("#logsBtn")
        page.wait_for_timeout(800)
        screenshot(page, "B12-logs-drawer-light")
        page.click("#logsClose")

        # B13 文档管理弹层
        page.click("#docsBtn")
        page.wait_for_timeout(800)
        screenshot(page, "B13-docs-modal-light")
        page.click("#docsClose")

        # B14 只读分享页（含二维码）
        import requests
        s = requests.Session()
        s.post(f"{BASE}/api/auth/login", json={"username": "admin", "password": "admin123"})
        plans = s.get(f"{BASE}/api/plans").json()["plans"]
        if plans:
            pid = plans[0]["id"]
            tk = s.post(f"{BASE}/api/plans/{pid}/share").json().get("token")
            if tk:
                page.goto(f"{BASE}/s/{tk}", wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(1200)
                screenshot(page, "B14-share-light")

        # B15 深色主题展示（仅一张，体现双主题）
        page.goto(BASE, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(800)
        page.evaluate("window.LvjiTheme && window.LvjiTheme.set('dark', false)")
        page.wait_for_timeout(400)
        screenshot(page, "B15-home-dark")

        # ---------- 移动端（浅色） ----------
        browser.close()
        browser = p.chromium.launch(headless=True, channel="chrome")
        ctx2 = browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=2,
            locale="zh-CN",
            has_touch=True,
        )
        page2 = ctx2.new_page()
        login(page2, "demo", "demo123")
        light(page2)
        screenshot(page2, "B16-mobile-light")
        browser.close()

        print(f"\n[DONE] {len(list(OUT.glob('B*.png')))} 张截图 → {OUT}")


if __name__ == "__main__":
    main()
