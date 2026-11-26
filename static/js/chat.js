// chat.js — 知识问答（RAG + SSE 流式 + 引用块）
const Chat = {
  sessionId: +localStorage.getItem("chat_session_id") || null,
  sending: false,

  flowEl: () => document.getElementById("chatFlow"),

  // 空状态：夜晚露营像素大画 + 3 个案例问题
  renderEmpty() {
    const el = this.flowEl();
    if (!el || el.querySelector(".msg")) return;
    el.innerHTML = `<div class="empty-state chat-empty">
      <div class="px-scene px-scene-night" aria-hidden="true">
        <span class="px-ico s-moon" data-px="moon"></span>
        <span class="px-ico s-star" data-px="sparkle"></span>
        <span class="px-ico s-cloud" data-px="cloud"></span>
        <span class="px-ico s-hill" data-px="mountain"></span>
        <span class="px-ico s-tent" data-px="tent"></span>
      </div>
      <div class="empty-title">问我任何旅行问题</div>
      <div class="empty-sub">签证 · 美食 · 交通 · 应急，回答都带资料来源</div>
      <div class="example-chips chat-chips">
        <button class="chip" data-q="去日本自由行需要办什么签证？">日本自由行签证</button>
        <button class="chip" data-q="登山旅行需要准备什么装备？">登山装备清单</button>
        <button class="chip" data-q="在高原地区旅行要注意什么？">高原旅行注意事项</button>
      </div>
    </div>`;
    if (window.PxIcon) PxIcon.fill(el);
    // 案例按钮点击 → 自动填入输入框并提交
    el.querySelectorAll(".chat-chips .chip").forEach(btn => {
      btn.addEventListener("click", () => {
        const q = btn.dataset.q;
        if (!q) return;
        const input = document.getElementById("chatInput");
        if (input) { input.value = q; input.focus(); }
        document.getElementById("chatForm")?.requestSubmit();
      });
    });
  },

  // 回答按轻量 Markdown 渲染（md 定义在 api.js），用户提问保持纯文本
  addMsg(role, text, extra) {
    const empty = this.flowEl().querySelector(".chat-empty");
    if (empty) empty.remove();
    const div = document.createElement("div");
    div.className = `msg ${role}`;
    if (role === "bot") {
      div.classList.add("rendered");
      div.innerHTML = md(text);
    } else {
      div.textContent = text;
    }
    if (extra) div.appendChild(extra);
    this.flowEl().appendChild(div);
    this.scrollBottom();
    return div;
  },

  scrollBottom() {
    const el = this.flowEl();
    el.scrollTop = el.scrollHeight;
  },

  citationBlock(citations) {
    if (!citations || !citations.length) return null;
    const box = document.createElement("div");
    box.className = "cite";
    box.innerHTML = `<div class="cite-head">引用来源（${citations.length}）</div>
      <div class="cite-body">${citations.map(c =>
        `【块${c.rank}】${esc(c.filename)} · 第${c.chunk_index}块 · 相似度 ${c.sim}<br>${esc(c.preview)}`
      ).join("<br><br>")}</div>`;
    box.querySelector(".cite-head").onclick = () => box.classList.toggle("open");
    return box;
  },

  async send(question) {
    if (this.sending || !question) return;
    this.sending = true;
    document.getElementById("chatSend").disabled = true;
    this.addMsg("user", question);
    // 流式阶段先用纯文本追加，结束后再整体渲染成 Markdown
    const bot = document.createElement("div");
    bot.className = "msg bot";
    this.flowEl().appendChild(bot);
    const cursor = document.createElement("span");
    cursor.className = "cursor";
    bot.appendChild(cursor);
    let citations = null;
    let acc = "";

    try {
      await API.stream("/api/chat/stream",
        { question, session_id: this.sessionId }, (event, data) => {
          if (event === "meta") {
            this.sessionId = data.session_id;
            localStorage.setItem("chat_session_id", data.session_id);
            citations = data.citations;
          } else if (event === "delta") {
            acc += data.text;
            cursor.before(document.createTextNode(data.text));
            this.scrollBottom();
          } else if (event === "done") {
            cursor.remove();
            bot.classList.add("rendered");
            bot.innerHTML = md(acc);
            const cite = this.citationBlock(citations);
            if (cite) bot.appendChild(cite);
            App.loadSessions();
          } else if (event === "error") {
            cursor.remove();
            bot.classList.add("error");
            bot.textContent = `⚠ ${data.message || "请求失败"}`;
          }
        });
    } catch (e) {
      cursor.remove();
      bot.classList.add("error");
      bot.textContent = `⚠ 网络错误：${e.message}`;
    }
    this.sending = false;
    document.getElementById("chatSend").disabled = false;
    this.scrollBottom();
  },

  async loadHistory(sessionId) {
    const r = await API.get(`/api/history/${sessionId}`);
    if (r.status !== "ok") {
      if ([403, 404].includes(r.error?.status)) {
        this.reset();
        return;
      }
      toast(r.error?.message || "会话加载失败", true);
      return;
    }
    this.sessionId = sessionId;
    localStorage.setItem("chat_session_id", sessionId);
    this.flowEl().innerHTML = "";
    if (!r.messages.length) this.renderEmpty();
    for (const m of r.messages) {
      const cite = m.meta?.citations ? this.citationBlock(m.meta.citations) : null;
      this.addMsg(m.role === "user" ? "user" : "bot", m.content, cite);
    }
  },

  reset() {
    this.sessionId = null;
    localStorage.removeItem("chat_session_id");
    this.flowEl().innerHTML = "";
    this.renderEmpty();
  },
};
