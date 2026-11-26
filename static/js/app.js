// app.js — 视图切换 / 会话列表 / 知识库状态 / 文档 / 观测 / 用量 / 管理端 / 主题 / 响应式
const App = {
  view: "plan",
  user: window.CURRENT_USER || null,

  async init() {
    this.bindNav();
    this.bindSidebar();
    this.bindForms();
    this.bindDrawer();
    this.bindTopbar();
    if (Plan.sessionId) Plan.loadHistory(Plan.sessionId);
    if (Chat.sessionId) Chat.loadHistory(Chat.sessionId);
    else Chat.renderEmpty();
    await this.loadHealth();
    await this.loadSessions();
    Trips.refreshCount();
  },

  // ---------- 顶栏：主题 / 用户菜单 / 模型选择 ----------
  bindTopbar() {
    const themeBtn = document.getElementById("themeBtn");
    const syncIcon = () => {
      const light = window.LvjiTheme?.current() === "light";
      themeBtn.title = light ? "切换到深色" : "切换到浅色";
    };
    syncIcon();
    themeBtn.onclick = () => {
      window.LvjiTheme.toggle();
      syncIcon();
    };
    document.addEventListener("themechange", syncIcon);

    const chip = document.getElementById("userChip");
    const menu = document.getElementById("userMenu");
    chip.onclick = (e) => {
      if (e.target.closest("#userMenu")) return;
      menu.classList.toggle("open");
    };
    document.addEventListener("click", (e) => {
      if (!chip.contains(e.target)) menu.classList.remove("open");
    });
    menu.querySelectorAll("[data-go]").forEach(btn => {
      btn.onclick = () => { menu.classList.remove("open"); this.switchView(btn.dataset.go); };
    });
    document.getElementById("logoutBtn").onclick = async () => {
      await API.post("/api/auth/logout", {});
      location.href = "/login";
    };

    const sel = document.getElementById("modelSelect");
    const saved = localStorage.getItem("lvji_model");
    if (saved && [...sel.options].some(o => o.value === saved)) sel.value = saved;
    sel.onchange = () => localStorage.setItem("lvji_model", sel.value);
  },

  bindNav() {
    document.querySelectorAll(".nav-btn").forEach(btn => {
      btn.onclick = () => this.switchView(btn.dataset.view);
    });
    document.getElementById("newSessionBtn").onclick = () => {
      if (this.view === "chat") Chat.reset();
      else Plan.reset();
      this.loadSessions();
    };
    // 会话搜索：输入防抖后按标题查询
    const search = document.getElementById("sessionSearch");
    search.oninput = () => {
      clearTimeout(this._searchTimer);
      this._searchTimer = setTimeout(() => this.loadSessions(), 300);
    };
  },

  // ---------- 侧边栏：收起/展开、边缘拖拽调宽、移动端滑动手势 ----------
  bindSidebar() {
    const app = document.getElementById("app");
    const sidebar = document.getElementById("sidebar");
    const mask = document.getElementById("sidebarMask");
    const toggle = document.getElementById("sidebarToggle");
    const resizer = document.getElementById("sidebarResizer");
    const isMobile = () => window.matchMedia("(max-width: 760px)").matches;

    // 恢复上次宽度与桌面端收起状态
    const savedW = +localStorage.getItem("lvji_sidebar_w");
    if (savedW >= 210 && savedW <= 380) app.style.setProperty("--sidebar-w", savedW + "px");
    if (!isMobile() && localStorage.getItem("lvji_sidebar") === "0") {
      app.classList.add("sidebar-collapsed");
    }

    toggle.onclick = () => {
      if (isMobile()) {
        const open = sidebar.classList.toggle("open");
        mask.classList.toggle("show", open);
      } else {
        const collapsed = app.classList.toggle("sidebar-collapsed");
        localStorage.setItem("lvji_sidebar", collapsed ? "0" : "1");
      }
    };
    mask.onclick = () => {
      sidebar.classList.remove("open");
      mask.classList.remove("show");
    };

    // 拖拽右缘调宽（双击恢复默认）
    resizer.addEventListener("mousedown", (e) => {
      if (app.classList.contains("sidebar-collapsed")) return;
      e.preventDefault();
      const startX = e.clientX;
      const startW = sidebar.getBoundingClientRect().width;
      resizer.classList.add("active");
      document.body.style.cursor = "col-resize";
      const onMove = (ev) => {
        const w = Math.min(380, Math.max(210, startW + ev.clientX - startX));
        app.style.setProperty("--sidebar-w", w + "px");
      };
      const onUp = () => {
        resizer.classList.remove("active");
        document.body.style.cursor = "";
        document.removeEventListener("mousemove", onMove);
        document.removeEventListener("mouseup", onUp);
        localStorage.setItem("lvji_sidebar_w", String(Math.round(sidebar.getBoundingClientRect().width)));
      };
      document.addEventListener("mousemove", onMove);
      document.addEventListener("mouseup", onUp);
    });
    resizer.addEventListener("dblclick", () => {
      app.style.removeProperty("--sidebar-w");
      localStorage.removeItem("lvji_sidebar_w");
    });

    // 移动端手势：左缘右滑打开、左滑关闭
    let sx = 0, sy = 0, tracking = false;
    document.addEventListener("touchstart", (e) => {
      if (!isMobile()) return;
      sx = e.touches[0].clientX;
      sy = e.touches[0].clientY;
      tracking = true;
    }, { passive: true });
    document.addEventListener("touchend", (e) => {
      if (!tracking || !isMobile()) return;
      tracking = false;
      const dx = e.changedTouches[0].clientX - sx;
      const dy = e.changedTouches[0].clientY - sy;
      if (Math.abs(dx) < 40 || Math.abs(dy) > 60) return;
      if (dx > 0 && sx < 60) {
        sidebar.classList.add("open");
        mask.classList.add("show");
      } else if (dx < 0 && sidebar.classList.contains("open")) {
        sidebar.classList.remove("open");
        mask.classList.remove("show");
      }
    }, { passive: true });

    // 从窄屏切回宽屏时清理遮罩
    window.addEventListener("resize", () => {
      if (!isMobile()) {
        sidebar.classList.remove("open");
        mask.classList.remove("show");
      }
    });
  },

  switchView(view) {
    this.view = view;
    document.querySelectorAll(".nav-btn").forEach(b =>
      b.classList.toggle("active", b.dataset.view === view));
    document.querySelectorAll(".view").forEach(v =>
      v.classList.toggle("active", v.id === "view-" + view));
    const titles = {
      plan: "智能规划", chat: "知识问答", trips: "我的行程",
      compare: "模型对比", usage: "用量统计", admin: "用户管理",
    };
    document.getElementById("viewTitle").textContent = titles[view] || "";
    document.getElementById("sessionLabel").textContent =
      view === "chat" ? "问答会话" : "规划会话";
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebarMask").classList.remove("show");
    document.getElementById("userMenu").classList.remove("open");
    if (view === "trips") Trips.loadList();
    if (view === "usage") this.loadUsage();
    if (view === "admin") this.loadAdmin();
    this.loadSessions();
  },

  async loadHealth() {
    try {
      const r = await API.get("/api/health");
      const badge = document.getElementById("kbBadge");
      if (!r.key_configured) {
        badge.className = "kb-badge err";
        badge.textContent = "知识库未配置";
      } else if (r.kb.ready) {
        badge.className = "kb-badge ok";
        badge.textContent = `知识库就绪 · ${r.kb.documents} 篇`;
      } else {
        badge.className = "kb-badge err";
        badge.textContent = `知识库未就绪`;
      }
      // 对比页模型下拉
      const selA = document.getElementById("modelA"), selB = document.getElementById("modelB");
      const meta = await API.get("/api/models");
      const list = (meta.models || []).map(m => ({ id: m.id, label: `${m.label}（${m.vendor}）` }));
      selA.innerHTML = selB.innerHTML = "";
      list.forEach(m => {
        selA.add(new Option(m.label, m.id));
        selB.add(new Option(m.label, m.id));
      });
      if (selB.options.length > 1) selB.selectedIndex = 1;
      // 默认选中主模型
      if (selA.options.length) selA.value = r.chat_model;
    } catch (e) {
      toast("无法连接后端服务", true);
    }
  },

  async loadSessions() {
    if (this.view === "usage" || this.view === "admin") return;
    const mode = this.view === "chat" ? "chat" : "plan";
    const keyword = (document.getElementById("sessionSearch")?.value || "").trim();
    const url = `/api/sessions?mode=${mode}` + (keyword ? `&q=${encodeURIComponent(keyword)}` : "");
    const r = await API.get(url);
    const list = document.getElementById("sessionList");
    if (!list) return;
    list.innerHTML = "";
    const cur = mode === "chat" ? Chat.sessionId : Plan.sessionId;
    for (const s of (r.sessions || [])) {
      const item = document.createElement("div");
      item.className = "session-item" + (s.id === cur ? " active" : "");
      item.innerHTML = `<span>${esc(s.title)}（${s.msg_count}）</span>
        <button class="del" title="删除">✕</button>`;
      item.onclick = () => {
        if (mode === "chat") { this.switchView("chat"); Chat.loadHistory(s.id); }
        else { this.switchView("plan"); Plan.loadHistory(s.id); }
      };
      item.querySelector(".del").onclick = async (e) => {
        e.stopPropagation();
        if (!confirm(`删除会话「${s.title}」？`)) return;
        await API.del(`/api/sessions/${s.id}`);
        if (cur === s.id) { mode === "chat" ? Chat.reset() : Plan.reset(); }
        this.loadSessions();
      };
      list.appendChild(item);
    }
    if (!(r.sessions || []).length) {
      const hint = document.createElement("div");
      hint.className = "side-empty";
      hint.textContent = keyword ? "没有匹配的会话" : "暂无会话";
      list.appendChild(hint);
    }
  },

  bindForms() {
    document.getElementById("planForm").onsubmit = (e) => {
      e.preventDefault();
      const input = document.getElementById("planInput");
      const v = input.value.trim();
      if (v) { input.value = ""; Plan.send(v); }
    };
    document.getElementById("chatForm").onsubmit = (e) => {
      e.preventDefault();
      const input = document.getElementById("chatInput");
      const v = input.value.trim();
      if (v) { input.value = ""; Chat.send(v); }
    };
    document.querySelectorAll(".chip").forEach(c => {
      c.onclick = () => { Plan.send(c.dataset.q); };
    });
    document.getElementById("adjustForm").onsubmit = (e) => {
      e.preventDefault();
      const input = document.getElementById("adjustInput");
      const v = input.value.trim();
      if (v) { input.value = ""; Trips.adjust(v); }
    };
    document.getElementById("tripBack").onclick = () => Trips.loadList();
    document.getElementById("reviewBtn").onclick = () => Trips.review();
    document.getElementById("exportMdBtn").onclick = () => Trips.exportFile("md");
    document.getElementById("exportIcsBtn").onclick = () => Trips.exportFile("ics");
    document.getElementById("shareBtn").onclick = () => Trips.share();
    document.getElementById("compareForm").onsubmit = (e) => {
      e.preventDefault();
      const v = document.getElementById("compareInput").value.trim();
      if (v) Compare.run(v);
    };
  },

  bindDrawer() {
    const drawer = document.getElementById("logsDrawer");
    document.getElementById("logsBtn").onclick = async () => {
      drawer.classList.add("open");
      const r = await API.get("/api/logs?limit=30");
      document.getElementById("logsBody").innerHTML = (r.logs || []).map(l =>
        `<div class="log-row">
          <span class="${l.status === "ok" ? "ok" : "bad"}">●</span>
          ${esc(l.created_at)} · <b>${esc(l.endpoint)}</b> · ${esc(l.model)}<br>
          耗时 ${l.latency_ms}ms · 状态 ${esc(l.status)} · ${l.tokens_in || 0}+${l.tokens_out || 0} tokens · ${money(l.cost_cny)}${l.detail ? ` · ${esc(l.detail)}` : ""}
        </div>`).join("") || "暂无日志";
    };
    document.getElementById("logsClose").onclick = () => drawer.classList.remove("open");

    const isAdmin = this.user && this.user.role === "admin";
    const modal = document.getElementById("docsModal");
    document.getElementById("docsBtn").onclick = async () => {
      modal.classList.remove("hidden");
      const r = await API.get("/api/documents");
      const rows = (r.documents || []).map(d =>
        `<div class="doc-row"><span>${esc(d.filename)} <small>${d.chunk_count} 块</small></span>
         ${isAdmin ? `<button class="mini-btn" data-id="${d.id}">删除</button>` : ""}</div>`
      ).join("") || "暂无文档";
      document.getElementById("docsBody").innerHTML = rows;
      document.querySelectorAll("#docsBody .mini-btn").forEach(btn => {
        btn.onclick = async () => {
          await API.del(`/api/documents/${btn.dataset.id}`);
          toast("已删除并重建索引");
          modal.classList.add("hidden");
          this.loadHealth();
        };
      });
      document.getElementById("uploadForm").style.display = isAdmin ? "" : "none";
    };
    document.getElementById("docsClose").onclick = () => modal.classList.add("hidden");
    modal.onclick = (e) => { if (e.target === modal) modal.classList.add("hidden"); };
    document.getElementById("uploadForm").onsubmit = async (e) => {
      e.preventDefault();
      const f = document.getElementById("uploadFile").files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append("file", f);
      const r = await fetch("/api/documents", { method: "POST", body: fd, credentials: "same-origin" });
      if (r.status === 401) return API.redirectLogin();
      const j = await r.json();
      if (j.status === "ok") { toast("上传成功，索引已重建"); this.loadHealth(); }
      else toast(j.error?.message || "上传失败", true);
    };
  },

  // ---------- 用量统计 ----------
  async loadUsage() {
    const box = document.getElementById("usageView");
    box.innerHTML = `<div class="phase">正在统计用量…</div>`;
    const r = await API.get("/api/usage");
    if (r.status !== "ok") { box.innerHTML = `<div class="msg bot error">⚠ ${esc(r.error?.message || "加载失败")}</div>`; return; }
    const card = (label, value, sub, cls) => `
      <div class="stat-card ${cls || ""}"><div class="sc-label">${label}</div>
        <div class="sc-value">${value}</div><div class="sc-sub">${sub}</div></div>`;
    const bucketSub = b => `${b.calls} 次调用 · ${b.tokens_in + b.tokens_out} tokens`;
    const maxCost = Math.max(0.0001, ...(r.by_model || []).map(m => m.cost || 0));
    const bars = (r.by_model || []).map(m => `
      <div class="bar-row"><span class="bar-name">${esc(m.model)}</span>
        <span class="bar-track"><span class="bar-fill" style="width:${Math.max(3, (m.cost / maxCost) * 100)}%"></span></span>
        <span class="bar-val">${money(m.cost)} · ${m.calls} 次</span></div>`).join("")
      || `<div class="price-note">还没有调用记录，去生成一份行程吧。</div>`;
    const recent = (r.recent || []).map(l => `
      <div class="log-row">${esc(l.created_at)} · <b>${esc(l.endpoint)}</b> · ${esc(l.model)}
        · ${l.tokens_in}+${l.tokens_out} tokens · ${money(l.cost_cny)}
        <span class="${l.status === "ok" ? "ok" : "bad"}">${esc(l.status)}</span></div>`).join("")
      || `<div class="price-note">暂无调用记录</div>`;
    const catalog = (r.catalog || []).map(m => `
      <div class="price-note">· <b style="color:var(--accent2)">${esc(m.label)}</b>（${esc(m.vendor)}·${esc(m.tier)}）
       输入 ¥${m.price_in}/1K · 输出 ¥${m.price_out}/1K — ${esc(m.note)}</div>`).join("");
    // 免费额度倒计时：模型/额度完全由后端 config.MODEL_CATALOG 驱动，改一处全链路自动更新
    const quotaBars = (r.catalog || [])
      .filter(m => m.quota_days != null && m.quota_days > 0)
      .map(m => {
        const total = m.quota_days;
        const left = m.days_remaining ?? 0;
        const pct = Math.max(2, Math.min(100, (left / total) * 100));
        // 颜色级别：后端只给数值，前端按规则分级 → 改规则只改一处
        let cls = "q-expired", tag = "已过期";
        if (left > 30) { cls = "q-plenty";  tag = "充裕"; }
        else if (left > 7) { cls = "q-warn";   tag = "注意"; }
        else if (left > 0) { cls = "q-urgent"; tag = "即将到期"; }
        return `<div class="bar-row quota-row ${cls}">
          <span class="bar-name">${esc(m.label)}<i class="quota-tag">${tag}</i></span>
          <span class="bar-track"><span class="bar-fill quota-fill" style="width:${pct}%"></span></span>
          <span class="bar-val">剩余 ${left} / ${total} 天</span></div>`;
      }).join("")
      || `<div class="price-note">暂无额度数据</div>`;
    box.innerHTML = `
      <div class="section-title">额度估算</div>
      <div class="stat-grid">
        ${card("今日成本", money(r.today.cost), bucketSub(r.today), "accent")}
        ${card("本月成本", money(r.month.cost), bucketSub(r.month), "cool")}
        ${card("累计成本", money(r.total.cost), bucketSub(r.total))}
        ${card("累计 Token", (r.total.tokens_in + r.total.tokens_out).toLocaleString(), `${r.total.tokens_in} 输入 / ${r.total.tokens_out} 输出`)}
      </div>
      <div class="section-title">免费额度倒计时</div>
      <div>${quotaBars}</div>
      <div class="section-title">按模型分布（成本）</div>
      <div>${bars}</div>
      <div class="section-title">最近调用</div>
      <div>${recent}</div>
      <div class="section-title">模型价目表（估算）</div>
      <div>${catalog}</div>`;
  },

  // ---------- 管理端 ----------
  async loadAdmin() {
    if (!(this.user && this.user.role === "admin")) return;
    const box = document.getElementById("adminView");
    const f = this.adminFilter || (this.adminFilter = { q: "", role: "", status: "" });
    box.innerHTML = `<div class="phase">正在加载用户列表…</div>`;
    const statsRes = await API.get("/api/admin/stats");
    const st = statsRes.status === "ok" ? statsRes.stats : {};
    const statHtml = `
      <div class="stat-grid">
        <div class="stat-card accent"><div class="sc-label">用户总数</div>
          <div class="sc-value">${st.users || 0}</div><div class="sc-sub">启用 ${st.active_users || 0} 个</div></div>
        <div class="stat-card"><div class="sc-label">会话 / 行程</div>
          <div class="sc-value">${st.sessions || 0} / ${st.plans || 0}</div><div class="sc-sub">知识库 ${st.documents || 0} 篇文档</div></div>
        <div class="stat-card cool"><div class="sc-label">今日调用</div>
          <div class="sc-value">${st.calls_today || 0}</div><div class="sc-sub">今日成本 ${money(st.cost_today)}</div></div>
        <div class="stat-card"><div class="sc-label">累计成本</div>
          <div class="sc-value">${money(st.cost_total)}</div><div class="sc-sub">全站模型调用估算</div></div>
      </div>`;

    box.innerHTML = `
      <div class="section-title">全站概览</div>
      ${statHtml}
      <div class="section-title">新建账号</div>
      <form class="inline-form" id="createUserForm">
        <input id="cuUsername" placeholder="用户名" autocomplete="off">
        <input id="cuPassword" type="password" placeholder="初始密码" autocomplete="new-password">
        <input id="cuName" placeholder="昵称（可选）" autocomplete="off">
        <select id="cuRole"><option value="user">普通用户</option><option value="admin">管理员</option></select>
        <button class="mini-btn primary" type="submit">创建</button>
      </form>
      <div class="section-title">用户查询</div>
      <div class="admin-filter">
        <input id="adminSearch" type="search" placeholder="用户名或昵称" value="${esc(f.q)}">
        <select id="adminRole">
          <option value="">全部角色</option>
          <option value="admin"${f.role === "admin" ? " selected" : ""}>管理员</option>
          <option value="user"${f.role === "user" ? " selected" : ""}>普通用户</option>
        </select>
        <select id="adminStatus">
          <option value="">全部状态</option>
          <option value="active"${f.status === "active" ? " selected" : ""}>正常</option>
          <option value="disabled"${f.status === "disabled" ? " selected" : ""}>已停用</option>
        </select>
        <button class="mini-btn" id="adminReset">重置条件</button>
      </div>
      <div id="adminTableWrap"></div>`;

    document.getElementById("createUserForm").onsubmit = async (e) => {
      e.preventDefault();
      const body = {
        username: document.getElementById("cuUsername").value.trim(),
        password: document.getElementById("cuPassword").value,
        display_name: document.getElementById("cuName").value.trim(),
        role: document.getElementById("cuRole").value,
      };
      const r = await API.post("/api/admin/users", body);
      if (r.status === "ok") { toast("账号已创建"); this.loadAdmin(); }
      else toast(r.error?.message || "创建失败", true);
    };

    const search = document.getElementById("adminSearch");
    search.oninput = () => {
      clearTimeout(this._adminTimer);
      this._adminTimer = setTimeout(() => {
        this.adminFilter.q = search.value.trim();
        this.loadAdminUsers();
      }, 300);
    };
    const onFilterChange = () => {
      this.adminFilter.role = document.getElementById("adminRole").value;
      this.adminFilter.status = document.getElementById("adminStatus").value;
      this.loadAdminUsers();
    };
    document.getElementById("adminRole").onchange = onFilterChange;
    document.getElementById("adminStatus").onchange = onFilterChange;
    document.getElementById("adminReset").onclick = () => {
      this.adminFilter = { q: "", role: "", status: "" };
      this.loadAdmin();
    };

    await this.loadAdminUsers();
  },

  // 仅刷新查询结果表格（不重建输入框，避免输入时焦点丢失）
  async loadAdminUsers() {
    const wrap = document.getElementById("adminTableWrap");
    if (!wrap) return;
    const f = this.adminFilter || { q: "", role: "", status: "" };
    const qs = new URLSearchParams();
    if (f.q) qs.set("q", f.q);
    if (f.role) qs.set("role", f.role);
    if (f.status) qs.set("status", f.status);
    const r = await API.get("/api/admin/users" + (qs.toString() ? "?" + qs.toString() : ""));
    if (r.status !== "ok") {
      wrap.innerHTML = `<div class="msg bot error">${esc(r.error?.message || "查询失败")}</div>`;
      return;
    }
    const users = r.users || [];
    if (!users.length) {
      wrap.innerHTML = `<div class="admin-count">共 0 个账号</div><div class="price-note">没有匹配的账号</div>`;
      return;
    }
    const rows = users.map(u => `
      <tr>
        <td>${u.id}</td>
        <td><b>${esc(u.display_name || u.username)}</b><br><small style="color:var(--muted)">${esc(u.username)}</small></td>
        <td><span class="pill ${u.role === "admin" ? "admin" : ""}">${u.role === "admin" ? "管理员" : "普通用户"}</span></td>
        <td><span class="pill ${u.status}">${u.status === "active" ? "正常" : "已停用"}</span></td>
        <td>${u.sessions} / ${u.plans}</td>
        <td>${money(u.cost)}</td>
        <td>${esc(u.last_login_at || "从未登录")}</td>
        <td><div class="row-actions">
          <button class="mini-btn" data-act="toggle" data-id="${u.id}" data-status="${u.status}">${u.status === "active" ? "停用" : "启用"}</button>
          <button class="mini-btn" data-act="reset" data-id="${u.id}">重置密码</button>
          <button class="mini-btn" data-act="role" data-id="${u.id}" data-role="${u.role}">${u.role === "admin" ? "降为普通" : "设为管理员"}</button>
          <button class="mini-btn danger" data-act="del" data-id="${u.id}">删除</button>
        </div></td>
      </tr>`).join("");

    wrap.innerHTML = `<div class="admin-count">共 ${users.length} 个账号</div>
      <table class="admin-table">
        <thead><tr><th>ID</th><th>账号</th><th>角色</th><th>状态</th><th>会话/行程</th><th>累计成本</th><th>最后登录</th><th>操作</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>`;

    wrap.querySelectorAll("[data-act]").forEach(btn => {
      btn.onclick = async () => {
        const id = btn.dataset.id;
        const act = btn.dataset.act;
        if (act === "toggle") {
          const r = await API.patch(`/api/admin/users/${id}`,
            { status: btn.dataset.status === "active" ? "disabled" : "active" });
          if (r.status === "ok") { toast("状态已更新"); this.loadAdminUsers(); }
          else toast(r.error?.message || "操作失败", true);
        } else if (act === "reset") {
          const pwd = prompt("输入新的密码（≥6 位）：");
          if (!pwd) return;
          const r = await API.patch(`/api/admin/users/${id}`, { password: pwd });
          if (r.status === "ok") toast("密码已重置");
          else toast(r.error?.message || "重置失败", true);
        } else if (act === "role") {
          const r = await API.patch(`/api/admin/users/${id}`,
            { role: btn.dataset.role === "admin" ? "user" : "admin" });
          if (r.status === "ok") { toast("角色已更新"); this.loadAdminUsers(); }
          else toast(r.error?.message || "操作失败", true);
        } else if (act === "del") {
          if (!confirm("删除该用户？其会话与行程将一并删除，且不可恢复。")) return;
          const r = await API.del(`/api/admin/users/${id}`);
          if (r.status === "ok") { toast("用户已删除"); this.loadAdmin(); }
          else toast(r.error?.message || "删除失败", true);
        }
      };
    });
  },
};

document.addEventListener("DOMContentLoaded", () => App.init());
