// login.js — 登录 / 注册切换与提交
(function () {
  let mode = "login";

  const tabs = document.querySelectorAll(".auth-tab");
  const form = document.getElementById("authForm");
  const errEl = document.getElementById("authError");
  const submitBtn = document.getElementById("submitBtn");

  function setMode(next) {
    mode = next;
    tabs.forEach(t => t.classList.toggle("active", t.dataset.tab === next));
    document.querySelectorAll(".register-only").forEach(el => {
      el.style.display = next === "register" ? "" : "none";
    });
    submitBtn.textContent = next === "register" ? "注册并进入" : "登录";
    errEl.textContent = "";
    document.getElementById("password").autocomplete =
      next === "register" ? "new-password" : "current-password";
  }
  tabs.forEach(t => { t.onclick = () => setMode(t.dataset.tab); });

  // 主题切换
  const themeBtn = document.getElementById("themeBtn");
  const syncIcon = () => {
    themeBtn.title = window.LvjiTheme.current() === "light" ? "切换到深色" : "切换到浅色";
  };
  syncIcon();
  themeBtn.onclick = () => { window.LvjiTheme.toggle(); syncIcon(); };
  document.addEventListener("themechange", syncIcon);

  function showError(msg) {
    errEl.textContent = msg || "";
  }

  form.onsubmit = async (e) => {
    e.preventDefault();
    showError("");
    const username = document.getElementById("username").value.trim();
    const password = document.getElementById("password").value;
    if (!username || !password) { showError("请输入用户名和密码"); return; }
    if (mode === "register") {
      if (password.length < 6) { showError("密码至少 6 位"); return; }
      if (password !== document.getElementById("password2").value) {
        showError("两次输入的密码不一致");
        return;
      }
    }
    submitBtn.disabled = true;
    submitBtn.textContent = mode === "register" ? "注册中…" : "登录中…";
    const url = mode === "register" ? "/api/auth/register" : "/api/auth/login";
    const body = { username, password };
    if (mode === "register") body.display_name = document.getElementById("displayName").value.trim();
    try {
      const r = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify(body),
      });
      const j = await r.json();
      if (j.status === "ok") {
        const next = new URLSearchParams(location.search).get("next");
        location.href = next && next.startsWith("/") ? next : "/";
        return;
      }
      showError(j.error?.message || "操作失败，请重试");
    } catch (err) {
      showError("网络错误，请确认后端已启动");
    }
    submitBtn.disabled = false;
    submitBtn.textContent = mode === "register" ? "注册并进入" : "登录";
  };

  // 已登录时直接回主界面
  fetch("/api/auth/me", { credentials: "same-origin" })
    .then(r => r.json())
    .then(j => { if (j.user) location.href = "/"; })
    .catch(() => {});
})();
