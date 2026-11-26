/* ============================================================
   auth-dog.js — 登录页角色微交互（只追加，不改 login.js 的提交流程）
   - 每个输入框一句专属台词：狗说一句，左边小人附和一句
   - 密码类输入：狗捂眼 + 两个小人闭眼
   - 登录报错：#authError 出现文案时抖动 + O 型嘴
   - 注册提交前：弹两道百以内算术的人机验证
   ============================================================ */
(function () {
  "use strict";

  var wrap = document.querySelector(".auth-wrap");
  if (!wrap || document.querySelector(".ad-dog")) return;

  var body = document.body;

  /* ---------------- 台词表 ---------------- */
  var COPY = {
    username:    { dog: "又是你呀",     pet: "对对对" },
    password:    { dog: "我不看我不看", pet: "我也闭眼" },
    displayName: { dog: "给你起个名",   pet: "就叫这个" },
    password2:   { dog: "再对一遍",     pet: "嗯嗯一致" },
    error:       { dog: "这个不对哦",   pet: "别急别急" }
  };

  /* ---------------- 角色 SVG ---------------- */
  var DOG_SVG =
    '<svg viewBox="0 0 220 196" xmlns="http://www.w3.org/2000/svg">' +
      '<rect x="16" y="118" width="46" height="18" rx="9" transform="rotate(-18 39 127)"' +
        ' fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
      '<rect x="34" y="104" width="152" height="80" rx="40"' +
        ' fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
      '<g id="adHeadGroup">' +
        '<polygon points="62,54 48,6 98,34" fill="#F7E3C3" stroke="#2B2118" stroke-width="4" stroke-linejoin="round"/>' +
        '<polygon points="158,54 172,6 122,34" fill="#F7E3C3" stroke="#2B2118" stroke-width="4" stroke-linejoin="round"/>' +
        '<polygon points="64,48 55,18 86,34" fill="#F09A80"/>' +
        '<polygon points="156,48 165,18 134,34" fill="#F09A80"/>' +
        '<circle cx="110" cy="78" r="52" fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
        '<g class="ad-eye">' +
          '<circle cx="90" cy="70" r="13" fill="#FFFDF7" stroke="#2B2118" stroke-width="4"/>' +
          '<g class="ad-pupil"><circle cx="94" cy="72" r="5.5" fill="#2B2118"/></g>' +
        '</g>' +
        '<g class="ad-eye">' +
          '<circle cx="130" cy="70" r="13" fill="#FFFDF7" stroke="#2B2118" stroke-width="4"/>' +
          '<g class="ad-pupil"><circle cx="134" cy="72" r="5.5" fill="#2B2118"/></g>' +
        '</g>' +
        '<ellipse cx="110" cy="100" rx="30" ry="22" fill="#FFF3DF" stroke="#2B2118" stroke-width="4"/>' +
        '<ellipse cx="110" cy="90" rx="9" ry="7" fill="#2B2118"/>' +
        '<path class="ad-mouth" id="adMouth" d="M110 96 v6 M110 102 q-10 9 -19 3 M110 102 q10 9 19 3"' +
          ' fill="none" stroke="#2B2118" stroke-width="4" stroke-linecap="round"/>' +
        '<ellipse class="ad-mouth-o" cx="110" cy="107" rx="8" ry="10" fill="#2B2118"/>' +
        '<g stroke="#2B2118" stroke-width="3" stroke-linecap="round">' +
          '<path d="M80 96 L48 88 M80 105 L46 108"/>' +
          '<path d="M140 96 L172 88 M140 105 L174 108"/>' +
        '</g>' +
        '<ellipse cx="70" cy="98" rx="11" ry="6" fill="#F09A80" opacity="0.8"/>' +
        '<ellipse cx="150" cy="98" rx="11" ry="6" fill="#F09A80" opacity="0.8"/>' +
        '<g class="ad-paw">' +
          '<ellipse cx="90" cy="68" rx="19" ry="16" fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
          '<ellipse cx="130" cy="68" rx="19" ry="16" fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
        '</g>' +
      '</g>' +
      '<rect x="62" y="124" width="96" height="16" rx="8" fill="#E2603F" stroke="#2B2118" stroke-width="4"/>' +
      '<circle cx="110" cy="136" r="7" fill="#E8B44A" stroke="#2B2118" stroke-width="3"/>' +
      '<ellipse cx="72" cy="178" rx="24" ry="16" fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
      '<ellipse cx="148" cy="178" rx="24" ry="16" fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
    '</svg>';

  var CHAR_EYES =
    '<g class="ad-char-eye">' +
      '<circle cx="43" cy="42" r="9" fill="#FFFDF7" stroke="#2B2118" stroke-width="3.5"/>' +
      '<g class="ad-char-pupil"><circle cx="45" cy="43" r="4" fill="#2B2118"/></g>' +
    '</g>' +
    '<g class="ad-char-eye">' +
      '<circle cx="67" cy="42" r="9" fill="#FFFDF7" stroke="#2B2118" stroke-width="3.5"/>' +
      '<g class="ad-char-pupil"><circle cx="69" cy="43" r="4" fill="#2B2118"/></g>' +
    '</g>' +
    '<g class="ad-char-eye-shut">' +
      '<path d="M34 42 q9 8 18 0" fill="none" stroke="#2B2118" stroke-width="3.5" stroke-linecap="round"/>' +
      '<path d="M58 42 q9 8 18 0" fill="none" stroke="#2B2118" stroke-width="3.5" stroke-linecap="round"/>' +
    '</g>';

  var CHAR_FACE =
    CHAR_EYES +
    '<path class="ad-char-mouth" d="M48 58 q7 7 14 0" fill="none" stroke="#2B2118" stroke-width="3.5" stroke-linecap="round"/>' +
    '<circle class="ad-char-mouth-o" cx="55" cy="62" r="6.5" fill="#2B2118"/>' +
    '<ellipse cx="31" cy="52" rx="6" ry="4" fill="#F09A80" opacity="0.7"/>' +
    '<ellipse cx="79" cy="52" rx="6" ry="4" fill="#F09A80" opacity="0.7"/>';

  var PET_A_SVG =
    '<svg viewBox="0 0 110 170" xmlns="http://www.w3.org/2000/svg">' +
      '<polygon points="12,166 98,166 55,70" fill="#E8B44A" stroke="#2B2118" stroke-width="4" stroke-linejoin="round"/>' +
      '<circle cx="55" cy="46" r="34" fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
      CHAR_FACE +
    '</svg>';

  var PET_B_SVG =
    '<svg viewBox="0 0 110 170" xmlns="http://www.w3.org/2000/svg">' +
      '<rect x="24" y="70" width="62" height="96" rx="26" fill="#A9C7DE" stroke="#2B2118" stroke-width="4"/>' +
      '<circle cx="55" cy="46" r="34" fill="#F7E3C3" stroke="#2B2118" stroke-width="4"/>' +
      CHAR_FACE +
    '</svg>';

  wrap.insertAdjacentHTML("beforeend",
    '<div class="ad-dog" aria-hidden="true">' +
      '<div class="ad-dog-inner">' + DOG_SVG + '</div>' +
      '<div class="ad-bubble"></div>' +
    '</div>');

  body.insertAdjacentHTML("beforeend",
    '<div class="ad-pet ad-pet-a" aria-hidden="true">' + PET_A_SVG +
      '<div class="ad-pet-bubble"></div></div>' +
    '<div class="ad-pet ad-pet-b" aria-hidden="true">' + PET_B_SVG + '</div>');

  var dogBubble = wrap.querySelector(".ad-bubble");
  var petBubble = document.querySelector(".ad-pet-a .ad-pet-bubble");

  /* ---------------- 台词与状态 ---------------- */
  var userField = document.getElementById("username");
  var hoverUser = false;
  var activeKey = null;

  function refreshGaze() {
    window.dispatchEvent(new CustomEvent("ad-gaze"));
  }

  function setCopy(entry) {
    if (!entry) {
      body.classList.remove("ad-say");
      dogBubble.textContent = "";
      petBubble.textContent = "";
      return;
    }
    dogBubble.textContent = entry.dog;
    petBubble.textContent = entry.pet;
    body.classList.add("ad-say");
  }

  function apply(key) {
    activeKey = key;
    var shield = key === "password" || key === "password2";
    body.classList.toggle("ad-shield", shield);
    body.classList.toggle("ad-peek", key === "username" || key === "displayName");
    body.classList.toggle("ad-shock", key === "username");
    setCopy(key ? COPY[key] : null);
    refreshGaze();
  }

  ["username", "password", "displayName", "password2"].forEach(function (id) {
    var el = document.getElementById(id);
    if (!el) return;
    el.addEventListener("focus", function () {
      hoverUser = false;
      apply(id);
    });
    el.addEventListener("blur", function () {
      setTimeout(function () {
        var next = document.activeElement;
        if (next && next.id && COPY[next.id]) {
          apply(next.id);
          return;
        }
        apply(hoverUser ? "username" : null);
      }, 0);
    });
  });

  if (userField) {
    userField.addEventListener("pointerenter", function () {
      hoverUser = true;
      var a = document.activeElement;
      if (!a || !COPY[a.id]) apply("username");
    });
    userField.addEventListener("pointerleave", function () {
      hoverUser = false;
      var a = document.activeElement;
      if (!a || !COPY[a.id]) apply(null);
    });
  }

  /* ---------------- 登录报错：抖动 + O 型嘴 + 台词 ---------------- */
  var errEl = document.getElementById("authError");
  var shakeTimer = 0;
  var shockTimer = 0;

  if (errEl) {
    new MutationObserver(function () {
      if (!errEl.textContent.trim()) return;
      body.classList.remove("ad-error");
      void body.offsetWidth;
      body.classList.add("ad-error");
      body.classList.add("ad-shock");
      setCopy(COPY.error);
      refreshGaze();
      clearTimeout(shakeTimer);
      clearTimeout(shockTimer);
      shakeTimer = setTimeout(function () { body.classList.remove("ad-error"); }, 700);
      shockTimer = setTimeout(function () {
        body.classList.remove("ad-shock");
        apply(activeKey);
      }, 1500);
    }).observe(errEl, { childList: true, characterData: true, subtree: true });
  }

  /* ---------------- 密码明文切换 ---------------- */
  var passField = document.getElementById("password");
  if (passField && passField.parentElement) {
    var pwBtn = document.createElement("button");
    pwBtn.type = "button";
    pwBtn.className = "ad-pw-toggle";
    pwBtn.textContent = "显示";
    pwBtn.setAttribute("aria-label", "显示密码");
    pwBtn.setAttribute("aria-pressed", "false");
    pwBtn.addEventListener("mousedown", function (e) { e.preventDefault(); });
    pwBtn.addEventListener("click", function () {
      var show = passField.type === "password";
      passField.type = show ? "text" : "password";
      pwBtn.textContent = show ? "隐藏" : "显示";
      pwBtn.setAttribute("aria-pressed", show ? "true" : "false");
      pwBtn.setAttribute("aria-label", show ? "隐藏密码" : "显示密码");
      passField.focus();
    });
    passField.parentElement.appendChild(pwBtn);
  }

  /* ---------------- 注册人机验证 ---------------- */
  var form = document.getElementById("authForm");
  var submitBtn = document.getElementById("submitBtn");
  var captchaPassed = false;

  function makeQuestions() {
    var a, b, ans, q1;
    if (Math.random() < 0.5) {
      a = 6 + Math.floor(Math.random() * 70);
      b = 1 + Math.floor(Math.random() * (100 - a));
      q1 = { text: a + " + " + b, answer: a + b };
    } else {
      a = 20 + Math.floor(Math.random() * 80);
      b = 1 + Math.floor(Math.random() * (a - 1));
      q1 = { text: a + " − " + b, answer: a - b };
    }
    var m1 = 2 + Math.floor(Math.random() * 8);
    var m2 = 2 + Math.floor(Math.random() * 8);
    return [q1, { text: m1 + " × " + m2, answer: m1 * m2 }];
  }

  var capEl = document.createElement("div");
  capEl.className = "ad-captcha";
  capEl.innerHTML =
    '<div class="ad-cap-card" role="dialog" aria-modal="true" aria-labelledby="adCapTitle">' +
      '<div class="ad-cap-title" id="adCapTitle">验证一下不是机器人</div>' +
      '<div class="ad-cap-desc">答对下面两道题，就能完成注册</div>' +
      '<div class="ad-cap-q"><span data-q="0"></span> = ' +
        '<input class="ad-cap-input" data-a="0" inputmode="numeric" autocomplete="off" aria-label="第一题答案"></div>' +
      '<div class="ad-cap-q"><span data-q="1"></span> = ' +
        '<input class="ad-cap-input" data-a="1" inputmode="numeric" autocomplete="off" aria-label="第二题答案"></div>' +
      '<div class="ad-cap-err" aria-live="polite"></div>' +
      '<div class="ad-cap-actions">' +
        '<button type="button" class="ad-cap-btn ad-cap-ok">确认</button>' +
        '<button type="button" class="ad-cap-btn ad-cap-cancel">取消</button>' +
      '</div>' +
    '</div>';
  body.appendChild(capEl);

  var capInputs = capEl.querySelectorAll(".ad-cap-input");
  var capExprs = capEl.querySelectorAll("[data-q]");
  var capErr = capEl.querySelector(".ad-cap-err");
  var capQuestions = [];
  var capAttempts = 0;
  var capOnPass = null;

  function renderQuestions() {
    capQuestions = makeQuestions();
    capExprs[0].textContent = capQuestions[0].text;
    capExprs[1].textContent = capQuestions[1].text;
    capInputs[0].value = "";
    capInputs[1].value = "";
    capErr.textContent = "";
  }

  function openCaptcha(onPass) {
    capOnPass = onPass;
    capAttempts = 0;
    renderQuestions();
    capEl.classList.add("open");
    setTimeout(function () { capInputs[0].focus(); }, 0);
  }

  function closeCaptcha(pass) {
    capEl.classList.remove("open");
    var cb = capOnPass;
    capOnPass = null;
    if (pass && cb) cb();
  }

  function confirmCaptcha() {
    var v0 = parseInt(capInputs[0].value, 10);
    var v1 = parseInt(capInputs[1].value, 10);

    if (isNaN(v0) || isNaN(v1)) {
      capErr.textContent = "两道题都要填数字哦";
      return;
    }
    if (v0 === capQuestions[0].answer && v1 === capQuestions[1].answer) {
      closeCaptcha(true);
      return;
    }

    capAttempts += 1;
    if (capAttempts >= 3) {
      closeCaptcha(false);
      if (errEl) {
        errEl.textContent = "验证失败次数过多，请重新注册";
      }
      return;
    }
    renderQuestions();
    capErr.textContent = "答案不对，换了两道新题（还剩 " + (3 - capAttempts) + " 次）";
    capInputs[0].focus();
  }

  capEl.querySelector(".ad-cap-ok").addEventListener("click", confirmCaptcha);
  capEl.querySelector(".ad-cap-cancel").addEventListener("click", function () {
    closeCaptcha(false);
    if (submitBtn) submitBtn.focus();
  });
  capEl.addEventListener("keydown", function (e) {
    if (e.key === "Enter") {
      e.preventDefault();
      confirmCaptcha();
    } else if (e.key === "Escape") {
      closeCaptcha(false);
      if (submitBtn) submitBtn.focus();
    }
  });

  // 只在注册模式拦一道：答对验证题再真正提交
  if (form && typeof form.onsubmit === "function") {
    var origSubmit = form.onsubmit;
    form.onsubmit = function (e) {
      var isRegister = !!document.querySelector('.auth-tab.active[data-tab="register"]');
      if (isRegister && !captchaPassed) {
        e.preventDefault();
        openCaptcha(function () {
          captchaPassed = true;
          try {
            origSubmit.call(form, e);
          } finally {
            captchaPassed = false;
          }
        });
        return;
      }
      return origSubmit.call(form, e);
    };
  }

  /* ---------------- 视线跟随 ---------------- */
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  var DOG_MAX_PX = 10;
  var PET_MAX_PX = 4;
  var HEAD_MAX_DEG = 7;
  var HEAD_PIVOT = "110 130";

  var dogSvg = document.querySelector(".ad-dog svg");
  var headGroup = document.getElementById("adHeadGroup");

  var eyeSets = [];
  document.querySelectorAll(".ad-dog svg, .ad-pet svg").forEach(function (svg) {
    var eyes = [];
    svg.querySelectorAll(".ad-pupil, .ad-char-pupil").forEach(function (pupil) {
      var socket = pupil.previousElementSibling;
      if (!socket) return;
      var socketR = parseFloat(socket.getAttribute("r")) || 0;
      var pupilR = parseFloat(pupil.firstElementChild.getAttribute("r")) || 0;
      eyes.push({
        pupil: pupil,
        cx: parseFloat(socket.getAttribute("cx")) || 0,
        cy: parseFloat(socket.getAttribute("cy")) || 0,
        limit: Math.max(0, socketR - pupilR - 0.5)
      });
    });
    eyeSets.push({
      svg: svg,
      vbWidth: svg.viewBox.baseVal.width || 1,
      maxPx: svg.closest(".ad-dog") ? DOG_MAX_PX : PET_MAX_PX,
      eyes: eyes
    });
  });

  var px = 0;
  var py = 0;
  var rafId = 0;
  var pointerInside = false;

  function clamp(v, min, max) { return v < min ? min : (v > max ? max : v); }

  function schedule() {
    if (!rafId) rafId = requestAnimationFrame(draw);
  }

  function aimPoint() {
    if (body.classList.contains("ad-shock") && userField) {
      var r = userField.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    }
    return { x: px, y: py };
  }

  function zeroAll() {
    eyeSets.forEach(function (set) {
      set.eyes.forEach(function (eye) {
        eye.pupil.setAttribute("transform", "translate(0 0)");
      });
    });
    if (headGroup) headGroup.setAttribute("transform", "rotate(0 " + HEAD_PIVOT + ")");
  }

  function draw() {
    rafId = 0;

    var shocked = body.classList.contains("ad-shock");
    if (!pointerInside && !shocked) { zeroAll(); return; }
    var aim = aimPoint();

    eyeSets.forEach(function (set) {
      var rect = set.svg.getBoundingClientRect();
      if (!rect.width) return;
      var scale = rect.width / set.vbWidth;
      var ctm = set.svg.getScreenCTM();
      if (!ctm) return;
      var inv = ctm.inverse();
      if (!inv) return;

      var local = set.svg.createSVGPoint();
      local.x = aim.x;
      local.y = aim.y;
      var target = local.matrixTransform(inv);

      set.eyes.forEach(function (eye) {
        var dx = target.x - eye.cx;
        var dy = target.y - eye.cy;
        var dist = Math.hypot(dx, dy) || 1;
        var maxUnit = Math.min(set.maxPx / scale, eye.limit);
        var amount = Math.min(1, dist / 60) * maxUnit;
        var k = amount / dist;
        eye.pupil.setAttribute("transform",
          "translate(" + (dx * k).toFixed(2) + " " + (dy * k).toFixed(2) + ")");
      });
    });

    if (dogSvg && headGroup) {
      var box = dogSvg.getBoundingClientRect();
      var centerX = box.left + box.width / 2;
      var angle = clamp(((aim.x - centerX) / (window.innerWidth / 2)) * HEAD_MAX_DEG,
                        -HEAD_MAX_DEG, HEAD_MAX_DEG);
      headGroup.setAttribute("transform", "rotate(" + angle.toFixed(2) + " " + HEAD_PIVOT + ")");
    }
  }

  function onMove(e) {
    if (e.pointerType === "touch") return;
    px = e.clientX;
    py = e.clientY;
    pointerInside = true;
    schedule();
  }

  function onLeave() {
    pointerInside = false;
    schedule();
  }

  document.addEventListener("pointermove", onMove, { passive: true });
  document.documentElement.addEventListener("mouseleave", onLeave);
  window.addEventListener("blur", onLeave);
  window.addEventListener("ad-gaze", schedule);
})();
