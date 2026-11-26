// api.js — 请求封装 / SSE 读取 / Toast / 通用渲染
const API = {
  redirectLogin() {
    const next = location.pathname + location.search;
    location.href = "/login?next=" + encodeURIComponent(next);
  },

  handleAuth(resp) {
    if (resp && resp.status === 401) {
      this.redirectLogin();
      return true;
    }
    return false;
  },

  async get(url) {
    const r = await fetch(url, { credentials: "same-origin" });
    if (this.handleAuth(r)) return { status: "error", error: { message: "请先登录" } };
    return r.json();
  },
  async post(url, body) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body || {}),
    });
    if (this.handleAuth(r)) return { status: "error", error: { message: "请先登录" } };
    return r.json();
  },
  async patch(url, body) {
    const r = await fetch(url, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body || {}),
    });
    if (this.handleAuth(r)) return { status: "error", error: { message: "请先登录" } };
    return r.json();
  },
  async del(url) {
    const r = await fetch(url, { method: "DELETE", credentials: "same-origin" });
    if (this.handleAuth(r)) return { status: "error", error: { message: "请先登录" } };
    return r.json();
  },
  // SSE：逐行读取 data: {...}，回调 onEvent(event, data)
  async stream(url, body, onEvent) {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body || {}),
    });
    if (this.handleAuth(resp)) throw new Error("登录已过期，请重新登录");
    if (!resp.ok && !resp.headers.get("content-type")?.includes("event-stream")) {
      const j = await resp.json().catch(() => null);
      throw new Error(j?.error?.message || `请求失败（${resp.status}）`);
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buf = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop();
      for (const line of lines) {
        const t = line.trim();
        if (!t.startsWith("data:")) continue;
        try {
          const obj = JSON.parse(t.slice(5));
          onEvent(obj.event, obj.data || {});
        } catch (e) { /* 忽略半包 */ }
      }
    }
  },
};

function toast(text, isErr = false) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = text;
  el.className = "toast" + (isErr ? " error" : "");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), 3200);
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function money(v) {
  const n = Number(v || 0);
  if (!n) return "¥0";
  return n < 0.01 ? "¥" + n.toFixed(4) : "¥" + n.toFixed(2);
}

// 轻量 Markdown 渲染：先整体转义再解析，天然防 XSS
// 支持 **加粗**、`代码`、# 小标题、- / * 列表、1. 编号、空行分段
// 同时把金额、天数、人数、时长这类关键词高亮出来
function md(text) {
  const raw = String(text ?? "").replace(/\r\n/g, "\n").trim();
  if (!raw) return "";
  const inline = t => t
    .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`\n]+)`/g, "<code>$1</code>");
  const kw = t => t.replace(
    /(¥\s?\d+(?:\.\d+)?|\d+(?:\.\d+)?\s?(?:元|天|人|小时|分钟)|第\s?\d+\s?天)/g,
    '<span class="kw">$1</span>');
  const fmt = t => kw(inline(t));

  const out = [];
  let list = null;
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };

  for (const line of esc(raw).split("\n")) {
    const t = line.trim();
    if (!t) { closeList(); continue; }
    const h = t.match(/^#{1,6}\s*(.+)$/);
    if (h) { closeList(); out.push(`<div class="md-h">${fmt(h[1])}</div>`); continue; }
    const ul = t.match(/^[-*·]\s+(.+)$/);
    const ol = t.match(/^\d+[.、)]\s*(.+)$/);
    if (ul || ol) {
      const kind = ul ? "ul" : "ol";
      if (list !== kind) { closeList(); out.push(`<${kind}>`); list = kind; }
      out.push(`<li>${fmt((ul || ol)[1])}</li>`);
      continue;
    }
    closeList();
    out.push(`<p>${fmt(t)}</p>`);
  }
  closeList();
  return out.join("");
}

function currentModel() {
  const el = document.getElementById("modelSelect");
  return el && el.value ? el.value : null;
}

// 行程渲染（规划结果 / 行程详情 / 历史消息共用）
function renderItinerary(title, itinerary, budget, opts = {}) {
  const days = itinerary?.days || [];
  const tabs = days.map((d, i) =>
    `<button class="day-tab${i === 0 ? " active" : ""}" data-day="${i}">第${i + 1}天</button>`
  ).join("");
  function budgetHtml() {
    if (!budget || !budget.per_person_total) return "";
    const bt = Object.entries(budget.by_type || {})
      .map(([k, v]) => `<span class="btype">${esc(k)} ¥${v}</span>`).join("");
    let status = "";
    if (budget.status === "within") status = `<span class="within">✓ 预算内（剩余 ¥${budget.diff}）</span>`;
    else if (budget.status === "over") status = `<span class="over">⚠ 超预算 ¥${-budget.diff}</span>`;
    return `<div class="budget-bar">
      <span>人均 <b>¥${budget.per_person_total}</b></span>
      <span>${budget.travelers} 人合计 <b>¥${budget.group_total}</b></span>
      <span>日均 ¥${budget.per_day_avg}</span>${status}
      <div class="budget-types">${bt}</div></div>`;
  }
  function dayHtml(i) {
    const d = days[i];
    if (!d) return "";
    const items = (d.items || []).map(it => `
      <div class="tl-item">
        <div class="tl-time">${esc(it.time)}</div>
        <div class="tl-main">
          <div class="tl-title">${esc(it.title)}<span class="ttype">${esc(it.type)}</span></div>
          <div class="tl-meta">${it.duration_h ? `约${it.duration_h}小时 · ` : ""}${it.cost_cny ? `¥${it.cost_cny}/人` : "免费"}</div>
          ${it.tips ? `<div class="tl-tips">${esc(it.tips)}</div>` : ""}
        </div>
      </div>`).join("");
    return `<div class="day-theme">第${d.day}天 · ${esc(d.theme || "")}</div>${items}`;
  }
  const div = document.createElement("div");
  div.className = "trip-card";
  div.innerHTML = `
    <div class="trip-head">
      <span class="trip-title">${esc(title || itinerary?.destination || "行程")}</span>
      <span class="trip-summary">${esc(itinerary?.summary || "")}</span>
    </div>
    ${budgetHtml()}
    <div class="day-tabs">${tabs}</div>
    <div class="day-body">${dayHtml(0)}</div>`;
  div.querySelectorAll(".day-tab").forEach(btn => {
    btn.onclick = () => {
      div.querySelectorAll(".day-tab").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      div.querySelector(".day-body").innerHTML = dayHtml(+btn.dataset.day);
    };
  });
  return div;
}

function renderTraceCards(trace) {
  return (trace || []).map(t =>
    `<div class="tool-card">调用工具 <b>${esc(t.tool)}</b>（${esc(JSON.stringify(t.args))}）
     ${t.reason ? `— ${esc(t.reason)}` : ""} · ${t.ok ? "成功" : "失败"} · ${t.latency_ms}ms</div>`
  ).join("");
}

// ============ 模型对比渲染 ============

// 指标对比卡：六项指标双条形图，自动标注胜者
function renderMetricCompare(results) {
  const [a, b] = results;
  const val = (r, k) => {
    if (!r.ok) return null;
    if (k === "latency") return r.latency_ms;
    if (k === "cost") return r.cost_cny ?? 0;
    if (k === "tokens") return (r.usage?.prompt_tokens || 0) + (r.usage?.completion_tokens || 0);
    if (k === "items") return r.stats?.items ?? 0;
    if (k === "costTotal") return r.stats?.total_cost ?? 0;
    if (k === "score") return r.review ? r.review.overall_score : null;
    return null;
  };
  const metrics = [
    { k: "latency", label: "生成耗时", fmt: v => `${v} ms`, better: "min" },
    { k: "cost", label: "估算成本", fmt: v => money(v), better: "min" },
    { k: "tokens", label: "总 tokens", fmt: v => `${v}`, better: "min" },
    { k: "items", label: "行程条目数", fmt: v => `${v} 项`, better: "max" },
    { k: "costTotal", label: "行程总花费", fmt: v => `¥${v}`, better: null },
    { k: "score", label: "AI 评审总分", fmt: v => `${v} 分`, better: "max" },
  ];
  const rows = metrics.map(m => {
    const va = val(a, m.k), vb = val(b, m.k);
    if (va == null && vb == null) return "";
    const max = Math.max(va ?? 0, vb ?? 0, 1e-9);
    const wa = ((va ?? 0) / max * 100).toFixed(1), wb = ((vb ?? 0) / max * 100).toFixed(1);
    let winA = "", winB = "", badge = "";
    if (m.better && va != null && vb != null && va !== vb) {
      const aWins = m.better === "min" ? va < vb : va > vb;
      if (aWins) winA = " win"; else winB = " win";
      badge = `<span class="win-badge">${aWins ? "A 胜出" : "B 胜出"}</span>`;
    }
    return `<div class="metric-row">
      <div class="metric-label">${m.label}${badge}</div>
      <div class="metric-line"><span class="m-val">${va != null ? m.fmt(va) : "失败"}</span>
        <div class="m-track"><div class="m-bar a${winA}" style="width:${wa}%"></div></div></div>
      <div class="metric-line"><span class="m-val">${vb != null ? m.fmt(vb) : "失败"}</span>
        <div class="m-track"><div class="m-bar b${winB}" style="width:${wb}%"></div></div></div>
    </div>`;
  }).join("");
  const div = document.createElement("div");
  div.className = "cmp-card metric-card";
  div.innerHTML = `<h4>指标对比
      <span class="radar-legend-item"><i style="background:var(--accent)"></i>A · ${esc(a.model)}</span>
      <span class="radar-legend-item"><i style="background:var(--accent2)"></i>B · ${esc(b.model)}</span></h4>${rows}`;
  return div;
}

// AI 评审官雷达图：五维分数双多边形叠加 + 每个维度标注双方数值（纯 SVG）
function renderRadarCompare(results) {
  const okRes = results.filter(r => r.ok && r.review);
  if (okRes.length < 2) return null;
  const dims = ["feasibility", "budget", "pace", "interest_match", "detail"];
  const dimMeta = okRes[0].review.dimensions || {};
  // 方形画布 300×300，轴心居中，四周留足文字空间
  const cx = 150, cy = 150, R = 78;
  const pt = (i, ratio) => {
    const ang = (-90 + i * 72) * Math.PI / 180;
    return [cx + R * ratio * Math.cos(ang), cy + R * ratio * Math.sin(ang)];
  };
  const scoreOf = (r, k) => r.review?.dimensions?.[k]?.score ?? 0;

  // 同心网格
  let grid = "";
  for (const pct of [25, 50, 75, 100]) {
    grid += `<polygon points="${dims.map((_, i) => pt(i, pct / 100).map(n => n.toFixed(1)).join(",")).join(" ")}" class="radar-grid"/>`;
  }
  // 轴线 + 维度标签 + 双方数值（标签在上、数值在下，按方位分侧对齐，避免重叠）
  let axes = "";
  dims.forEach((k, i) => {
    const [x, y] = pt(i, 1);
    const [tx, ty] = pt(i, 1.30);
    const anchor = Math.abs(tx - cx) < 8 ? "middle" : (tx < cx ? "end" : "start");
    const label = esc(dimMeta[k]?.label || k);
    const va = scoreOf(okRes[0], k), vb = scoreOf(okRes[1], k);
    axes += `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" class="radar-grid"/>`;
    axes += `<text x="${tx.toFixed(1)}" y="${(ty - 7).toFixed(1)}" class="radar-label" text-anchor="${anchor}">${label}</text>`;
    axes += `<text x="${tx.toFixed(1)}" y="${(ty + 7).toFixed(1)}" class="radar-value" text-anchor="${anchor}"><tspan fill="var(--accent)">${va}</tspan><tspan fill="var(--muted)"> / </tspan><tspan fill="var(--accent2)">${vb}</tspan></text>`;
  });

  const colors = ["var(--accent)", "var(--accent2)"];
  let polys = "", dots = "", legend = "";
  okRes.forEach((r, idx) => {
    const pts = dims.map((k, i) => pt(i, scoreOf(r, k) / 100));
    polys += `<polygon points="${pts.map(p => p.map(n => n.toFixed(1)).join(",")).join(" ")}" class="radar-poly" style="stroke:${colors[idx]};fill:${colors[idx]}"/>`;
    dots += pts.map(([px, py]) =>
      `<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="2.6" fill="${colors[idx]}" stroke="var(--panel)" stroke-width="1.4"/>`
    ).join("");
    legend += `<span class="radar-legend-item"><i style="background:${colors[idx]}"></i>
      ${esc(r.model)} · 总分 <b style="color:${colors[idx]}">${r.review.overall_score}</b>/100</span>`;
  });

  const div = document.createElement("div");
  div.className = "cmp-card radar-card";
  div.innerHTML = `<h4>五维雷达图 · 评审模型 ${esc(okRes[0].review.model || "")}</h4>
    <div class="radar-wrap">
      <svg viewBox="0 0 300 300" class="radar-svg">${grid}${axes}${polys}${dots}</svg>
      <div class="radar-legend">${legend}</div>
    </div>`;
  return div;
}

// 左下角：评审文字描述（摘要 + 主要问题 + 结论）
function renderTextCompare(results) {
  const okRes = results.filter(r => r.ok && r.review);
  if (!okRes.length) return null;
  const [a, b] = results;
  const colors = { A: "var(--accent)", B: "var(--accent2)" };
  const blocks = okRes.map(r => {
    const letter = r === a ? "A" : "B";
    const rv = r.review;
    const issues = (rv.issues || []).slice(0, 3).map(it => `
      <div class="cmp-issue">
        <span class="sev ${it.severity || "low"}">${it.severity === "high" ? "严重" : it.severity === "medium" ? "中等" : "建议"}</span>
        <span>${it.day ? `第${it.day}天 · ` : ""}${esc(it.problem)}</span>
      </div>`).join("");
    return `<div class="cmp-text-block">
      <div class="ctb-head"><i class="ctb-dot" style="background:${colors[letter]}"></i>
        模型 ${letter} · ${esc(r.model)}
        <span style="color:${colors[letter]}">${rv.overall_score}/100</span></div>
      <div class="ctb-body">${esc(rv.summary || "无评语")}</div>
      ${issues ? `<div class="ctb-sub">主要问题：</div>${issues}` : ""}
    </div>`;
  }).join("");

  // 结论
  let verdict = "";
  if (a.ok && b.ok) {
    const sA = a.review?.overall_score ?? 0, sB = b.review?.overall_score ?? 0;
    verdict = sA === sB
      ? `两个模型评分持平（各 ${sA} 分），可按生成耗时和成本择优。`
      : sA > sB
        ? `模型 A（${esc(a.model)}）综合评分高出 ${sA - sB} 分，推荐优先使用。`
        : `模型 B（${esc(b.model)}）综合评分高出 ${sB - sA} 分，推荐优先使用。`;
  } else if (a.ok) verdict = `模型 B 生成失败，本次仅模型 A（${esc(a.model)}）可用。`;
  else if (b.ok) verdict = `模型 A 生成失败，本次仅模型 B（${esc(b.model)}）可用。`;

  const div = document.createElement("div");
  div.className = "cmp-card cmp-text-card";
  div.innerHTML = `<h4>评审说明</h4>${blocks}${verdict ? `<div class="cmp-verdict">${verdict}</div>` : ""}`;
  return div;
}

// 单模型对比侧卡片：名片 + 评审五维进度条 + 摘要 + 折叠的原始数据
function renderModelSideCard(res, sideLetter) {
  const card = document.createElement("div");
  card.className = `cmp-side-card side-${sideLetter.toLowerCase()}${res.ok ? "" : " fail"}`;
  const color = sideLetter === "A" ? "var(--accent)" : "var(--accent2)";
  if (res.ok) {
    const s = res.stats || {}, u = res.usage || {};
    const review = res.review;
    // 五维进度条（如果有评审）
    let dimBars = "";
    if (review) {
      dimBars = Object.entries(review.dimensions || {}).map(([k, d]) => `
        <div class="sdim-row">
          <span class="sdim-label">${esc(d.label || k)}</span>
          <span class="sdim-bar"><span class="sdim-fill" style="width:${Math.max(2, d.score)}%;background:${color}"></span></span>
          <span class="sdim-score">${d.score}</span>
        </div>`).join("");
    }
    card.innerHTML = `
      <div class="cmp-side-header" style="border-color:${color}">
        <span class="cmp-side-badge" style="background:${color}">模型 ${sideLetter}</span>
        <span class="cmp-side-name">${esc(res.model)}</span>
        ${review ? `<span class="cmp-side-score" style="color:${color}">${review.overall_score}<small>/100</small></span>` : ""}
      </div>
      ${review ? `<div class="cmp-dim-block">${dimBars}</div>` : ""}
      <div class="cmp-side-stats">
        <div class="css-row"><span>生成耗时</span><b>${res.latency_ms} ms</b></div>
        <div class="css-row"><span>估算成本</span><b>${money(res.cost_cny)}</b></div>
        <div class="css-row"><span>总 Tokens</span><b>${(u.prompt_tokens||0)+(u.completion_tokens||0)}</b></div>
        <div class="css-row"><span>行程天数</span><b>${s.days || 0} 天</b></div>
        <div class="css-row"><span>条目数</span><b>${s.items || 0} 项</b></div>
        <div class="css-row"><span>目的地</span><b>${esc(s.destination || "-")}</b></div>
      </div>
      <button class="mini-btn json-toggle" style="margin-top:8px">查看原始行程</button>
      <pre class="cmp-json" style="display:none">${esc(JSON.stringify(res.plan || null, null, 1))}</pre>`;
  } else {
    card.innerHTML = `
      <div class="cmp-side-header fail">
        <span class="cmp-side-badge fail">模型 ${sideLetter}</span>
        <span class="cmp-side-name">${esc(res.model)}</span>
      </div>
      <div class="cmp-fail-box">✗ 生成失败</div>
      <div class="cmp-side-summary">${esc(res.error || "未知错误")}</div>
      ${res.raw ? `<button class="mini-btn json-toggle" style="margin-top:8px">查看原始输出</button>
        <pre class="cmp-json" style="display:none">${esc(res.raw)}</pre>` : ""}`;
  }
  const btn = card.querySelector(".json-toggle");
  if (btn) {
    const pre = card.querySelector(".cmp-json");
    btn.onclick = () => {
      const show = pre.style.display === "none";
      pre.style.display = show ? "" : "none";
      btn.textContent = show ? "收起" : btn.textContent.replace("查看", "收起");
    };
  }
  return card;
}

// 单模型结果卡（原始 JSON 折叠收纳，旧逻辑保留兼容）
function renderCompareCard(res) {
  const card = document.createElement("div");
  card.className = "cmp-card";
  if (res.ok) {
    const s = res.stats || {};
    const u = res.usage || {};
    const usageText = u.prompt_tokens || u.completion_tokens
      ? `${u.prompt_tokens || 0} 输入 + ${u.completion_tokens || 0} 输出 tokens${u.estimated ? "（估算）" : ""}`
      : "tokens 未返回（按字符估算成本）";
    const scoreBadge = res.review ? `<span class="score-badge">评审 ${res.review.overall_score} 分</span>` : "";
    card.innerHTML = `<h4>${esc(res.model)}${scoreBadge}</h4>
      <div class="cmp-stat">✓ ${res.latency_ms}ms · ${usageText} · 成本 ${money(res.cost_cny)}<br>
      ${esc(s.destination || "?")} · ${s.days || 0} 天 · ${s.items || 0} 个条目 · 合计约 ¥${s.total_cost || 0}<br>
      ${esc(s.summary || "")}</div>
      <button class="mini-btn json-toggle">查看原始 JSON</button>
      <pre class="cmp-json" style="display:none">${esc(JSON.stringify(res.plan, null, 1))}</pre>`;
  } else {
    card.innerHTML = `<h4>${esc(res.model)}</h4>
      <div class="cmp-stat fail">✗ 失败：${esc(res.error || "未知")} · ${res.latency_ms || 0}ms</div>
      ${res.raw ? `<button class="mini-btn json-toggle">查看原始输出</button><pre class="cmp-json" style="display:none">${esc(res.raw)}</pre>` : ""}`;
  }
  const btn = card.querySelector(".json-toggle");
  if (btn) {
    const pre = card.querySelector(".cmp-json");
    btn.onclick = () => {
      const show = pre.style.display === "none";
      pre.style.display = show ? "" : "none";
      btn.textContent = show ? (res.ok ? "收起原始 JSON" : "收起原始输出") : (res.ok ? "查看原始 JSON" : "查看原始输出");
    };
  }
  return card;
}

// AI 评审卡：总分环 + 五维进度条 + 问题清单 + 建议
function renderReviewCard(review, opts = {}) {
  if (!review || !review.overall_score && review.overall_score !== 0) return null;
  const dims = Object.entries(review.dimensions || {});
  const dimHtml = dims.map(([key, d]) => `
    <div class="dim-row">
      <div class="dim-top"><span>${esc(d.label || key)}</span><b>${d.score} 分</b></div>
      <div class="dim-bar"><div class="dim-fill" style="width:${Math.max(2, d.score)}%"></div></div>
      <div class="dim-comment">${esc(d.comment || "")}</div>
    </div>`).join("");
  const issues = (review.issues || []).map(it => `
    <div class="issue-row">
      <span class="sev ${esc(it.severity)}">${it.severity === "high" ? "严重" : it.severity === "medium" ? "中等" : "建议"}</span>
      <span>${it.day ? `第${it.day}天 · ` : "整体 · "}${esc(it.problem)}
        <span class="issue-fix">→ ${esc(it.fix)}</span></span>
    </div>`).join("");
  const tips = (review.suggestions || []).map(s => `<li>${esc(s)}</li>`).join("");
  const div = document.createElement("div");
  div.className = "review-card";
  div.innerHTML = `
    <div class="review-head">
      <div class="score-ring" style="--pct:${review.overall_score}">
        <span>${review.overall_score}</span><small>综合分</small>
      </div>
      <div>
        <div class="review-title">AI 评审 · ${esc(review.model || "")}</div>
        <div class="review-sub">${esc(review.summary || "第二模型交叉评审，避免同源自评偏乐观")}</div>
        <div class="review-sub">耗时 ${review.latency_ms || 0}ms · 估算成本 ${money(review.cost_cny)}</div>
      </div>
    </div>
    ${dimHtml}
    ${issues ? `<div style="margin-top:12px"><div class="review-title">问题清单</div>${issues}</div>` : ""}
    ${tips ? `<div style="margin-top:10px"><div class="review-title">优化建议</div><ul class="suggest-list">${tips}</ul></div>` : ""}`;
  return div;
}
