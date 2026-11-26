// theme.js — 明暗主题：优先本地记忆，其次跟随系统；在 <head> 内同步执行避免闪白
(function () {
  const KEY = "lvji_theme";
  const mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: light)") : null;

  function stored() {
    try { const v = localStorage.getItem(KEY); return v === "light" || v === "dark" ? v : null; }
    catch (e) { return null; }
  }
  function systemTheme() { return mq && mq.matches ? "light" : "dark"; }
  function apply(theme) {
    document.documentElement.dataset.theme = theme;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "light" ? "#f6f7fb" : "#0e1420");
  }
  apply(stored() || systemTheme());

  window.LvjiTheme = {
    current: () => document.documentElement.dataset.theme || "dark",
    set(theme, remember) {
      apply(theme);
      if (remember !== false) {
        try { localStorage.setItem(KEY, theme); } catch (e) { /* 隐私模式下忽略 */ }
      }
      document.dispatchEvent(new CustomEvent("themechange", { detail: { theme } }));
    },
    toggle() {
      const next = this.current() === "dark" ? "light" : "dark";
      this.set(next);
      return next;
    },
  };

  // 未手动选择过时，跟随系统切换
  if (mq) {
    const onChange = () => { if (!stored()) apply(systemTheme()); };
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
  }
})();
