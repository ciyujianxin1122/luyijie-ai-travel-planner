// share.js — 只读分享页：拉取数据并渲染行程（不含会话与工具细节）
(function () {
  const themeBtn = document.getElementById("themeBtn");
  const syncIcon = () => {
    themeBtn.title = window.LvjiTheme.current() === "light" ? "切换到深色" : "切换到浅色";
  };
  syncIcon();
  themeBtn.onclick = () => { window.LvjiTheme.toggle(); syncIcon(); };
  document.addEventListener("themechange", syncIcon);

  const titleEl = document.getElementById("shareTitle");
  const metaEl = document.getElementById("shareMeta");
  const bodyEl = document.getElementById("shareBody");

  fetch("/api/share/" + encodeURIComponent(window.SHARE_TOKEN), { credentials: "same-origin" })
    .then(r => r.json())
    .then(j => {
      if (j.status !== "ok") {
        metaEl.textContent = j.error?.message || "分享链接不存在或已失效";
        titleEl.textContent = "链接已失效";
        return;
      }
      const p = j.plan;
      document.title = p.title + " · 旅迹";
      titleEl.textContent = p.title;
      metaEl.innerHTML = `${esc(p.destination)} · ${p.days} 天 · 创建于 ${esc(p.created_at)}
        · 分享者 ${esc(p.owner)}`;
      bodyEl.appendChild(renderItinerary(p.title, p.itinerary, p.budget));
      const rc = renderReviewCard(p.review);
      if (rc) bodyEl.appendChild(rc);
    })
    .catch(() => { metaEl.textContent = "网络错误，请稍后重试"; });
})();
