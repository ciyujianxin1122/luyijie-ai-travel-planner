// plan.js — 智能规划（Agent SSE：phase/tool/done）+ 行程列表/详情/评审/导出/分享/调整 + 模型对比
const Plan = {
  sessionId: +localStorage.getItem("plan_session_id") || null,
  running: false,

  flowEl: () => document.getElementById("planFlow"),

  scrollBottom() {
    const el = this.flowEl();
    el.scrollTop = el.scrollHeight;
  },

  addMsg(role, text) {
    const div = document.createElement("div");
    div.className = `msg ${role}`;
    if (role === "bot") {
      div.classList.add("rendered");
      div.innerHTML = md(text);
    } else {
      div.textContent = text;
    }
    this.flowEl().appendChild(div);
    this.scrollBottom();
    return div;
  },

  addPhase(text) {
    const div = document.createElement("div");
    div.className = "phase";
    div.textContent = text;
    this.flowEl().appendChild(div);
    this.scrollBottom();
    return div;
  },

  async send(message) {
    if (this.running || !message) return;
    this.running = true;
    document.getElementById("planSend").disabled = true;
    document.getElementById("planEmpty")?.remove();
    this.addMsg("user", message);
    let phaseEl = null;

    try {
      await API.stream("/api/plan/stream",
        { message, session_id: this.sessionId, model: currentModel() }, (event, data) => {
          if (event === "meta") {
            this.sessionId = data.session_id;
            localStorage.setItem("plan_session_id", this.sessionId);
          } else if (event === "phase") {
            phaseEl = this.addPhase(data.text);
          } else if (event === "tool") {
            phaseEl = null;
            const card = document.createElement("div");
            card.className = "tool-card";
            card.innerHTML = `调用工具 <b>${esc(data.tool)}</b>（${esc(JSON.stringify(data.args))}）`
              + (data.reason ? ` — ${esc(data.reason)}` : "")
              + `<br>结果：${data.ok ? "✓ 成功" : "✗ 失败"} · ${data.latency_ms}ms`
              + `<div class="tool-preview">${esc(data.preview || "")}</div>`;
            this.flowEl().appendChild(card);
            this.scrollBottom();
          } else if (event === "done") {
            if (data.type === "clarify") {
              this.addMsg("bot", data.question);
            } else if (data.type === "plan") {
              this.flowEl().appendChild(
                renderItinerary(data.title, data.itinerary, data.budget));
              if (data.trace?.length) {
                const t = document.createElement("div");
                t.className = "phase";
                t.textContent = `本次规划共调用 ${data.trace.length} 个工具`;
                this.flowEl().appendChild(t);
              }
              // 不自动入库：渲染「保存规划」按钮，用户满意后才写入我的行程
              this.flowEl().appendChild(this.renderSaveBar(data));
              document.getElementById("planInput").placeholder = "继续对话调整";
            }
            this.scrollBottom();
            App.loadSessions();
          } else if (event === "error") {
            const b = this.addMsg("bot", `⚠ ${data.message || "规划失败"}`);
            b.classList.add("error");
          }
        });
    } catch (e) {
      const b = this.addMsg("bot", `⚠ ${e.message}`);
      b.classList.add("error");
    }
    this.running = false;
    document.getElementById("planSend").disabled = false;
  },

  // 规划结果下方的保存条：保存前行程只是草稿，不进入「我的行程」
  renderSaveBar(plan) {
    const bar = document.createElement("div");
    bar.className = "plan-save-bar";
    const btn = document.createElement("button");
    btn.className = "save-btn";
    const tip = document.createElement("span");
    tip.className = "save-tip";
    if (plan.saved && plan.plan_id) {
      // 历史消息：已保存过
      btn.textContent = "已保存到我的行程";
      btn.classList.add("saved");
      tip.textContent = "";
    } else if (plan.plan_id) {
      btn.textContent = "保存更新";
      tip.textContent = "";
      btn.onclick = () => this.savePlan(btn, tip);
    } else {
      btn.textContent = "保存到我的行程";
      tip.textContent = "";
      btn.onclick = () => this.savePlan(btn, tip);
    }
    bar.appendChild(btn);
    bar.appendChild(tip);
    return bar;
  },

  async savePlan(btn, tip) {
    if (!this.sessionId) return;
    btn.disabled = true;
    const r = await API.post("/api/plans/save", { session_id: this.sessionId });
    if (r.status !== "ok") {
      btn.disabled = false;
      toast(r.error?.message || "保存失败", true);
      return;
    }
    btn.textContent = "已保存到我的行程";
    btn.classList.add("saved");
    tip.textContent = "";
    Trips.refreshCount();
    toast("已保存到「我的行程」");
  },

  async loadHistory(sessionId) {
    const r = await API.get(`/api/history/${sessionId}`);
    if (r.status !== "ok") {
      // 常见于换了账号后 localStorage 还留着上个用户的会话 id：静默清掉，不打扰用户
      if ([403, 404].includes(r.error?.status)) {
        this.sessionId = null;
        localStorage.removeItem("plan_session_id");
        this.flowEl().innerHTML = "";
        location.reload();
        return;
      }
      toast(r.error?.message || "会话加载失败", true);
      return;
    }
    this.sessionId = sessionId;
    localStorage.setItem("plan_session_id", sessionId);
    this.flowEl().innerHTML = "";
    for (const m of r.messages) {
      if (m.role === "user") this.addMsg("user", m.content);
      else if (m.meta?.kind === "plan" && m.meta.itinerary) {
        if (m.meta.trace?.length) {
          const wrap = document.createElement("div");
          wrap.innerHTML = renderTraceCards(m.meta.trace);
          wrap.childNodes.forEach(n => this.flowEl().appendChild(n));
        }
        this.flowEl().appendChild(
          renderItinerary(m.meta.title, m.meta.itinerary, m.meta.budget));
        this.flowEl().appendChild(
          this.renderSaveBar({ plan_id: m.meta.plan_id, saved: !!m.meta.plan_id }));
      } else {
        this.addMsg("bot", m.content);
      }
    }
    this.scrollBottom();
  },

  reset() {
    this.sessionId = null;
    localStorage.removeItem("plan_session_id");
    this.flowEl().innerHTML = "";
    location.reload();
  },
};

// ============ 我的行程 ============
const Trips = {
  currentPlanId: null,
  currentPlan: null,
  allPlans: [],       // 完整数据，拉一次存起来
  filters: { q: "", day: "", dest: "" },

  async refreshCount() {
    const r = await API.get("/api/plans");
    if (r.status === "ok")
      document.getElementById("planCount").textContent = r.plans.length || "";
  },

  async loadList() {
    const box = document.getElementById("tripsList");
    const detail = document.getElementById("tripDetail");
    detail.classList.add("hidden");
    box.style.display = "";
    const r = await API.get("/api/plans");
    if (r.status !== "ok") { toast("行程加载失败", true); return; }
    this.allPlans = r.plans;
    document.getElementById("planCount").textContent = this.allPlans.length || "";
    // 初始化筛选控件：目的地下拉的选项从实际数据动态生成
    this._initFilters();
    this._bindFilters();
    this._renderList();
  },

  _initFilters() {
    const sel = document.getElementById("tripDestFilter");
    if (!sel || sel.dataset.inited) return;
    sel.dataset.inited = "1";
    // 取所有不重复目的地，按字母序排列（去空值）
    const dests = [...new Set(this.allPlans.map(p => p.destination).filter(Boolean))].sort();
    for (const d of dests) {
      const opt = document.createElement("option");
      opt.value = d; opt.textContent = d;
      sel.appendChild(opt);
    }
    // 从 localStorage 恢复上次筛选
    try {
      const saved = JSON.parse(localStorage.getItem("tripFilters") || "{}");
      if (saved) {
        document.getElementById("tripSearch").value = saved.q || "";
        document.getElementById("tripDayFilter").value = saved.day || "";
        document.getElementById("tripDestFilter").value = saved.dest || "";
        this.filters = { q: saved.q || "", day: saved.day || "", dest: saved.dest || "" };
      }
    } catch (e) {}
  },

  _bindFilters() {
    if (this._filtersBound) return;
    this._filtersBound = true;
    const self = this;
    const save = () => localStorage.setItem("tripFilters", JSON.stringify(self.filters));
    document.getElementById("tripSearch").addEventListener("input", e => {
      self.filters.q = e.target.value.trim().toLowerCase(); save(); self._renderList();
    });
    document.getElementById("tripDayFilter").addEventListener("change", e => {
      self.filters.day = e.target.value; save(); self._renderList();
    });
    document.getElementById("tripDestFilter").addEventListener("change", e => {
      self.filters.dest = e.target.value; save(); self._renderList();
    });
  },

  _renderList() {
    const box = document.getElementById("tripsList");
    const { q, day, dest } = this.filters;
    // 筛选逻辑：纯前端，数据量小时无压力
    const filtered = this.allPlans.filter(p => {
      if (q) {
        const hay = ((p.title || "") + " " + (p.destination || "")).toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (day) {
        if (day === "1-3" && !(p.days >= 1 && p.days <= 3)) return false;
        if (day === "4-7" && !(p.days >= 4 && p.days <= 7)) return false;
        if (day === "8+"  && !(p.days >= 8)) return false;
      }
      if (dest && p.destination !== dest) return false;
      return true;
    });
    // 统计栏：显示筛选后 / 总数
    const bar = document.getElementById("tripsFilterBar");
    let counter = bar.querySelector(".trip-filter-count");
    if (!counter) {
      counter = document.createElement("span");
      counter.className = "trip-filter-count";
      bar.appendChild(counter);
    }
    counter.textContent = this.allPlans.length
      ? `共 ${filtered.length} / ${this.allPlans.length} 条`
      : "";

    if (!this.allPlans.length) {
      box.innerHTML = `<div class="empty-state"><div class="empty-icon"><span data-px="tent" class="px-ico xl"></span></div>
        <p>还没有行程，去「智能规划」生成第一份吧</p></div>`;
      window.PxIcon?.fill(box);
      return;
    }
    if (!filtered.length) {
      box.innerHTML = `<div class="empty-state"><p>没有匹配的行程，换个筛选条件试试</p></div>`;
      return;
    }
    box.innerHTML = "";
    for (const p of filtered) {
      const item = document.createElement("div");
      item.className = "trip-item";
      const updated = String(p.updated_at || "").slice(0, 16);
      item.innerHTML = `<div class="ti-main">
        <div class="ti-head"><h3>${esc(p.title)}</h3></div>
        <div class="ti-meta">
          <span class="ti-tag">${esc(p.destination || "未指定目的地")}</span>
          <span class="ti-tag">${p.days} 天</span>
          <span class="ti-tag">v${p.version}</span>
          ${updated ? `<span class="ti-tag">更新于 ${esc(updated)}</span>` : ""}
        </div>
      </div>
      <div class="ti-actions">
        <button class="mini-btn primary" data-act="open">打开</button>
        <button class="mini-btn danger" data-act="del">删除</button>
      </div>`;
      item.querySelector('[data-act="open"]').onclick = (e) => { e.stopPropagation(); this.openDetail(p.id); };
      item.querySelector('[data-act="del"]').onclick = async (e) => {
        e.stopPropagation();
        if (!confirm(`删除行程「${p.title}」？`)) return;
        await API.del(`/api/plans/${p.id}`);
        toast("已删除");
        this.loadList();
      };
      item.onclick = () => this.openDetail(p.id);
      box.appendChild(item);
    }
  },

  async openDetail(planId) {
    const r = await API.get(`/api/plans/${planId}`);
    if (r.status !== "ok") { toast(r.error?.message || "加载失败", true); return; }
    this.currentPlanId = planId;
    this.currentPlan = r.plan;
    document.getElementById("tripsList").style.display = "none";
    const detail = document.getElementById("tripDetail");
    detail.classList.remove("hidden");
    const body = document.getElementById("tripDetailBody");
    body.innerHTML = "";
    if (r.plan.trace?.length) {
      const t = document.createElement("div");
      t.innerHTML = `<div class="phase" style="align-self:flex-start">规划时调用了 ${r.plan.trace.length} 个工具：</div>` + renderTraceCards(r.plan.trace);
      body.appendChild(t);
    }
    body.appendChild(renderItinerary(r.plan.title, r.plan.payload, r.plan.budget));
    const rc = renderReviewCard(r.plan.review);
    if (rc) body.appendChild(rc);
    this.refreshShareInfo(r.plan);
  },

  refreshShareInfo(plan) {
    const info = document.getElementById("shareInfo");
    if (!info) return;
    if (plan && plan.share_token) {
      const url = location.origin + "/s/" + plan.share_token;
      let html = `分享链接：<a href="/s/${esc(plan.share_token)}" target="_blank">${esc(url)}</a>`;
      if (plan.share_qr)
        html += `<div style="margin-top:6px"><img src="${plan.share_qr}" alt="分享二维码"
          style="width:110px;height:110px;border-radius:8px;border:1px solid var(--border);background:#fff;padding:6px">
          <span class="price-note" style="display:block">手机扫码直达分享页</span></div>`;
      html += `<button class="mini-btn" id="unshareBtn" style="margin-left:6px">取消分享</button>`;
      info.innerHTML = html;
      document.getElementById("unshareBtn").onclick = () => this.unshare();
    } else { info.textContent = ""; }
  },

  async review() {
    if (!this.currentPlanId) return;
    const btn = document.getElementById("reviewBtn");
    btn.disabled = true;
    btn.textContent = "评审中…";
    const body = document.getElementById("tripDetailBody");
    const tip = renderPhaseEl("第二模型正在逐条挑毛病（约 10-30 秒）…");
    body.appendChild(tip);
    body.scrollTop = body.scrollHeight;
    const r = await API.post(`/api/plans/${this.currentPlanId}/review`, {});
    tip.remove();
    btn.disabled = false;
    btn.textContent = "AI 评审";
    if (r.status !== "ok") { toast(r.error?.message || "评审失败", true); return; }
    this.currentPlan.review = r.review;
    const card = renderReviewCard(r.review);
    if (card) { body.appendChild(card); body.scrollTop = body.scrollHeight; }
    toast(`评审完成：${r.review.overall_score} 分`);
  },

  async share() {
    if (!this.currentPlanId) return;
    const r = await API.post(`/api/plans/${this.currentPlanId}/share`, {});
    if (r.status !== "ok") { toast(r.error?.message || "生成失败", true); return; }
    this.currentPlan.share_token = r.token;
    this.refreshShareInfo(this.currentPlan);
    const url = location.origin + r.url;
    try {
      await navigator.clipboard.writeText(url);
      toast("分享链接已复制：" + url);
    } catch (e) {
      toast("分享链接：" + url);
    }
  },

  async unshare() {
    if (!this.currentPlanId) return;
    await API.del(`/api/plans/${this.currentPlanId}/share`);
    this.currentPlan.share_token = null;
    this.refreshShareInfo(this.currentPlan);
    toast("已取消分享，原链接立即失效");
  },

  exportFile(kind) {
    if (!this.currentPlanId) return;
    window.location.href = `/api/plans/${this.currentPlanId}/export.${kind}`;
  },

  async adjust(instruction) {
    if (!this.currentPlanId || !instruction) return;
    const btn = document.getElementById("adjustSend");
    btn.disabled = true;
    const body = document.getElementById("tripDetailBody");
    body.appendChild(renderPhaseEl("正在按你的要求调整行程…"));
    body.scrollTop = body.scrollHeight;
    try {
      await API.stream(`/api/plans/${this.currentPlanId}/adjust`,
        { instruction, model: currentModel() }, (event, data) => {
          if (event === "phase") body.appendChild(renderPhaseEl(data.text));
          else if (event === "tool")
            body.appendChild(renderToolCard(data));
          else if (event === "done") {
            toast("行程已更新");
            this.openDetail(this.currentPlanId);
          } else if (event === "error") {
            body.appendChild(renderPhaseEl("⚠ " + (data.message || "调整失败")));
          }
          body.scrollTop = body.scrollHeight;
        });
    } catch (e) {
      toast(e.message, true);
    }
    btn.disabled = false;
  },
};

function renderPhaseEl(text) {
  const d = document.createElement("div");
  d.className = "phase";
  d.textContent = text;
  return d;
}
function renderToolCard(t) {
  const card = document.createElement("div");
  card.className = "tool-card";
  card.innerHTML = `调用工具 <b>${esc(t.tool)}</b>（${esc(JSON.stringify(t.args))}）· ${t.ok ? "✓" : "✗"}`;
  return card;
}

// ============ 模型对比 ============
const Compare = {
  async run(requirement) {
    const a = document.getElementById("modelA").value;
    const b = document.getElementById("modelB").value;
    if (a === b) { toast("请选择两个不同模型", true); return; }
    const box = document.getElementById("compareResult");
    box.innerHTML = `<div class="phase">两个模型正在依次生成行程，随后由评审模型五维打分，全程约 1-2 分钟…</div>`;
    const r = await API.post("/api/compare", { requirement, models: [a, b] });
    if (r.status !== "ok") {
      box.innerHTML = `<div class="msg bot error">⚠ ${esc(r.error?.message || "对比失败")}</div>`;
      return;
    }
    box.innerHTML = "";

    // ========== 上半区：双列对称 ==========
    const sideA = renderModelSideCard(r.results[0], "A");
    const sideB = renderModelSideCard(r.results[1], "B");

    // VS 分隔 + 胜者判定
    let vsWinner = "";
    const okA = r.results[0].ok && r.results[0].review;
    const okB = r.results[1].ok && r.results[1].review;
    if (okA && okB) {
      const sA = r.results[0].review.overall_score ?? 0;
      const sB = r.results[1].review.overall_score ?? 0;
      vsWinner = sA === sB ? "平局" : (sA > sB ? "A 胜出" : "B 胜出");
    } else if (okA && !okB) vsWinner = "A 胜出";
    else if (!okA && okB) vsWinner = "B 胜出";

    const vsDiv = document.createElement("div");
    vsDiv.className = "cmp-vs-col";
    vsDiv.innerHTML = `<div class="vs-line"></div>
      <div class="vs-badge ${vsWinner ? "has-winner" : ""}">
        <span class="vs-letter">VS</span>
        ${vsWinner ? `<span class="vs-winner">${vsWinner}</span>` : ""}
      </div>
      <div class="vs-line bottom"></div>`;

    const topSection = document.createElement("div");
    topSection.className = "cmp-top-row";
    topSection.appendChild(sideA);
    topSection.appendChild(vsDiv);
    topSection.appendChild(sideB);
    box.appendChild(topSection);

    // 上半区继续：指标对比表格（占满上层，与侧卡同宽）
    const metric = renderMetricCompare(r.results);
    if (metric) box.appendChild(metric);

    // ========== 下半区：左下文字 + 右下雷达图 ==========
    const textCard = renderTextCompare(r.results);
    const radar = renderRadarCompare(r.results);
    if (textCard || radar) {
      const bottomSection = document.createElement("div");
      bottomSection.className = "cmp-bottom-row";
      if (textCard) bottomSection.appendChild(textCard);
      if (radar) bottomSection.appendChild(radar);
      box.appendChild(bottomSection);
    }
  },
};
