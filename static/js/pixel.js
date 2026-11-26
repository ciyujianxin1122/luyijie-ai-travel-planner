// pixel.js — 16×16 手绘像素图标（ASCII 之外的几何方案：整数矩形拼像素）
// 用法：给任意元素加 data-px="compass"，脚本会把内部替换成 <svg>
// 也支持动态渲染后用 window.PxIcon.fill(root) 补一次

(function () {
  // 每条 [色, x, y, w, h]：色 0 = 跟随文字色，1 = 强调色
  const ICONS = {
    // 指南针：加粗外圈 + 斜向指针
    compass: [
      [0, 4, 0, 8, 1], [0, 3, 1, 10, 1], [0, 2, 2, 12, 1],
      [0, 2, 3, 2, 1], [0, 12, 3, 2, 1],
      [0, 2, 4, 2, 7], [0, 12, 4, 2, 7],
      [0, 2, 11, 2, 1], [0, 12, 11, 2, 1],
      [0, 2, 12, 12, 1], [0, 3, 13, 10, 1], [0, 4, 14, 8, 1],
      [1, 8, 4, 1, 4], [1, 7, 8, 1, 4],
    ],
    // 书本：描边书页 + 三条正文线（实心块会糊成一个色块，改成空心）
    book: [
      [0, 2, 3, 12, 2], [0, 2, 12, 12, 2],
      [0, 2, 3, 2, 11], [0, 12, 3, 2, 11],
      [1, 4, 5, 6, 1], [1, 4, 7, 6, 1], [1, 4, 9, 4, 1],
    ],
    // 折页地图：三块面板 + 虚线路线
    map: [
      [0, 2, 3, 4, 10], [0, 6, 4, 4, 8], [0, 10, 3, 4, 10],
      [1, 4, 6, 1, 1], [1, 5, 7, 1, 1], [1, 6, 8, 1, 1],
      [1, 8, 8, 1, 1], [1, 9, 7, 1, 1], [1, 10, 6, 1, 1],
    ],
    // 柱状图：三根柱子 + 底线
    chart: [
      [0, 2, 9, 2, 5], [0, 6, 6, 2, 8], [0, 10, 3, 2, 11],
      [1, 1, 14, 14, 2],
    ],
    // 用户：头 + 肩
    user: [
      [0, 6, 3, 4, 4], [0, 7, 7, 2, 1], [0, 4, 8, 8, 6],
    ],
    // 文档：折角 + 行文
    doc: [
      [0, 4, 2, 8, 12],
      [1, 9, 2, 3, 3], [1, 6, 6, 4, 1], [1, 6, 8, 4, 1], [1, 6, 10, 3, 1],
    ],
    // 观测：眼睛 + 瞳孔
    eye: [
      [0, 3, 7, 10, 2], [0, 5, 6, 6, 3], [0, 7, 5, 2, 5],
      [1, 7, 7, 2, 2],
    ],
    // 对比：两根不同高度的柱子
    compare: [
      [0, 2, 3, 5, 8], [1, 9, 6, 5, 8],
    ],
    // 飞机（侧视）：机身 + 机头 + 尾翼 + 下翼 + 舷窗
    plane: [
      [0, 2, 7, 10, 3], [0, 10, 6, 3, 2], [0, 2, 4, 2, 3],
      [0, 4, 9, 3, 4],
      [1, 5, 8, 1, 1], [1, 7, 8, 1, 1], [1, 9, 8, 1, 1],
    ],
    // 远山 + 雪顶
    mountain: [
      [0, 7, 4, 3, 2], [0, 6, 6, 5, 2], [0, 4, 8, 9, 3], [0, 2, 11, 13, 4],
      [1, 7, 5, 2, 1],
    ],
    // 帐篷 + 门
    tent: [
      [0, 7, 2, 2, 2], [0, 6, 4, 4, 2], [0, 5, 6, 6, 2],
      [0, 4, 8, 8, 2], [0, 3, 10, 10, 2], [0, 2, 12, 12, 4],
      [1, 7, 11, 2, 5],
    ],
    // 太阳 + 八向光芒
    sun: [
      [0, 6, 5, 4, 6], [0, 5, 6, 6, 4],
      [1, 7, 1, 2, 2], [1, 7, 13, 2, 2], [1, 1, 7, 2, 2], [1, 13, 7, 2, 2],
      [1, 3, 3, 2, 2], [1, 11, 11, 2, 2], [1, 11, 3, 2, 2], [1, 3, 11, 2, 2],
    ],
    // 椰树：树冠 + 树干
    palm: [
      [0, 5, 3, 7, 2], [0, 3, 4, 4, 1], [0, 10, 4, 4, 1],
      [0, 4, 5, 2, 2], [0, 10, 5, 2, 2], [0, 7, 2, 2, 2],
      [1, 7, 6, 2, 8],
    ],
    // 相机：机身 + 镜头 + 光圈
    camera: [
      [0, 2, 6, 12, 6], [0, 6, 3, 4, 2],
      [1, 5, 7, 6, 4], [0, 7, 8, 2, 2],
    ],
    // 背包：包身 + 织带
    backpack: [
      [0, 4, 4, 8, 10], [0, 5, 3, 6, 2],
      [1, 6, 8, 4, 1], [1, 7, 6, 2, 1], [1, 7, 10, 2, 1],
    ],
    // 火车：车厢 + 车顶 + 车窗 + 轮子
    train: [
      [0, 4, 3, 8, 8], [0, 3, 5, 10, 2], [0, 2, 9, 12, 2],
      [1, 6, 5, 4, 3],
      [0, 4, 11, 2, 2], [0, 10, 11, 2, 2],
    ],
    // 定位针
    pin: [
      [0, 6, 1, 4, 2], [0, 4, 2, 8, 2], [0, 3, 4, 10, 4],
      [0, 4, 8, 8, 2], [0, 6, 10, 4, 2], [0, 7, 12, 2, 2],
      [1, 6, 4, 4, 3],
    ],
    // 放大镜
    search: [
      [0, 4, 3, 7, 7],
      [1, 10, 10, 2, 2], [1, 12, 12, 2, 2],
    ],
    // 加号
    plus: [
      [0, 7, 3, 2, 10], [0, 3, 7, 10, 2],
    ],
    // 关闭
    close: [
      [0, 4, 4, 2, 2], [0, 6, 6, 2, 2], [0, 8, 8, 2, 2], [0, 10, 10, 2, 2],
      [0, 10, 4, 2, 2], [0, 8, 6, 2, 2], [0, 6, 8, 2, 2], [0, 4, 10, 2, 2],
    ],
    // 月亮：月牙（开口朝右），实心圆在 16px 下会糊成色块
    moon: [
      [0, 8, 1, 4, 2],
      [0, 6, 3, 4, 2],
      [0, 5, 5, 3, 3],
      [0, 5, 8, 3, 3],
      [0, 6, 11, 4, 2],
      [0, 8, 13, 4, 2],
    ],
    // 星星：阶梯菱形（十字状太像加号，改成钻石轮廓）
    sparkle: [
      [0, 7, 1, 2, 2],
      [0, 6, 3, 4, 2],
      [0, 5, 5, 6, 2],
      [0, 4, 7, 8, 2],
      [0, 5, 9, 6, 2],
      [0, 6, 11, 4, 2],
      [0, 7, 13, 2, 2],
      [1, 6, 6, 4, 4],
    ],
    // 日历：挂环 + 外框 + 日期格
    calendar: [
      [1, 5, 1, 2, 2], [1, 9, 1, 2, 2],
      [0, 2, 3, 12, 2], [0, 2, 5, 2, 8], [0, 12, 5, 2, 8], [0, 2, 13, 12, 1],
      [0, 2, 6, 12, 1],
      [1, 5, 8, 2, 2], [1, 9, 8, 2, 2], [1, 5, 11, 2, 2],
    ],
    // 分享：三个节点 + 连线
    share: [
      [1, 10, 2, 3, 3], [0, 3, 7, 3, 3], [1, 10, 11, 3, 3],
      [0, 6, 6, 2, 1], [0, 7, 5, 2, 1], [0, 8, 4, 2, 1],
      [0, 6, 9, 2, 1], [0, 7, 10, 2, 1], [0, 8, 11, 2, 1],
    ],
    // 小花：四片独立花瓣 + 四角补齐 + 花心
    flower: [
      [0, 6, 1, 4, 4], [0, 6, 11, 4, 4],
      [0, 1, 6, 4, 4], [0, 11, 6, 4, 4],
      [0, 3, 3, 2, 2], [0, 11, 3, 2, 2],
      [0, 3, 11, 2, 2], [0, 11, 11, 2, 2],
      [1, 6, 6, 4, 4],
    ],
    // 行李箱：提手 + 箱体 + 束带 + 锁扣
    suitcase: [
      [0, 6, 1, 4, 2],
      [0, 2, 3, 12, 9],
      [0, 2, 7, 12, 1],
      [1, 7, 8, 2, 2],
      [0, 4, 12, 2, 1], [0, 10, 12, 2, 1],
    ],
    // 糖果：糖体 + 两侧糖纸 + 糖心
    candy: [
      [0, 4, 4, 8, 8],
      [0, 1, 3, 3, 4], [0, 1, 9, 3, 4],
      [0, 12, 3, 3, 4], [0, 12, 9, 3, 4],
      [1, 6, 6, 4, 4],
    ],
    // 云朵
    cloud: [
      [0, 3, 7, 10, 5],
      [0, 5, 4, 6, 4],
      [0, 8, 3, 4, 3],
      [1, 5, 9, 2, 1],
    ],
  };

  /* ============================================================
     多色像素风景画（用于登录页大尺寸背景板）
     - 每幅用 ASCII 网格定义，'.'=透明，其余字符映射到 palette
     - 渲染时同一颜色的连续行会合并成 rect，性能好又干净
     ============================================================ */
  const SCENES = {
    // ---- 海边灯塔 24×20 ----
    lighthouse: {
      palette: {
        S: "#f5b041",            // 太阳 暖黄
        M: "#5b6d7c",            // 远山 蓝灰
        w: "#4a90b8",            // 海水 蓝
        W: "#3a7a9e",            // 海水 深蓝
        s: "#e8d4a8",            // 沙滩 米色
        l: "#fafafa",            // 灯塔白
        r: "#d94a3d",            // 灯塔红
        n: "#2c3e50",            // 灯塔顶/底 深蓝
        g: "#f1c40f",            // 灯光 黄
      },
      grid: [
        "........................",
        "........................",
        "...........SSS...........",
        "..........SSSSS..........",
        "...........SSS...........",
        "........................",
        "........................",
        "........................",
        "......MMMMMMMMMMMMM......",
        ".....MMMMMMMMMMMMMMM.....",
        "....MMMMMMMMMMMMMMMMM....",
        "........................",
        ".............l...........",
        "............lrl..........",
        "............lrl..........",
        "............lrllr........",
        "...........lrlllrl.......",
        "..........nrrrllrn.......",
        "..........nnnnnnnn.......",
        "ssssssssssssssssssssssss",
      ],
    },

    // ---- 山间小屋 24×18 ----
    cottage: {
      palette: {
        s: "#ffffff",            // 雪顶 白
        m: "#6c7a89",            // 山 深灰蓝
        M: "#85929e",            // 山 浅灰蓝
        g: "#7d8a5f",            // 草地 暗绿
        T: "#3a6b35",            // 树 深绿
        t: "#5a8c4f",            // 树 浅绿
        h: "#d4a574",            // 屋墙 木色
        d: "#5d4037",            // 屋顶 深棕
        w: "#ffe082",            // 窗 暖黄
        D: "#4e342e",            // 门 深棕
        c: "#b0bec5",            // 烟囱 浅灰
      },
      grid: [
        "........................",
        "..........sss............",
        ".........sMMMs...........",
        "........sMMMMMMs.........",
        ".......sMMMMMMMMs........",
        "......sMMMMMMMMMMs.......",
        ".....sMMMMMMMMMMMMs......",
        "....mmMMMMMMMMMMMMmm.....",
        "...mmmMMMMMMMMMMMMmmm....",
        "..mmmmMMMMMMMMMMMMmmmm...",
        "........................",
        "............ddd..........",
        "...........ddddd.........",
        "..........ddddddd........",
        ".....c...hhhhhhh..TT.....",
        "....cc...hhhhhhh..TtT....",
        "..........wDDw......T....",
        "gggggggggggggggggggggggg",
      ],
    },

    // ---- 城市天际线 28×16 ----
    skyline: {
      palette: {
        s: "#f8c471",            // 夕阳 暖橙
        c: "#ffffff",            // 云 白
        b: "#34495e",            // 楼 深蓝灰
        B: "#4a6278",            // 楼 浅蓝灰
        w: "#ffe082",            // 窗 暖黄
        g: "#2c3e50",            // 地面 深蓝
      },
      grid: [
        "............................",
        "...........ssssss...........",
        "..........ssssssss..........",
        "...........ssssss...........",
        "............................",
        ".....ccc......ccc...........",
        "....ccccc....ccccc..........",
        "............................",
        "...b.....BB...b....BBB......",
        "...b..w..BB...b.w..BBB..w...",
        "...b..w..BB...b.w..BBB..w.b.",
        "..bBbB.wBBBB.bBbBwBBBBwBbBbB",
        "..bBbBwBBBBB.bBbBwBBBBwBbBbB",
        "..bBbBBBBBBB.bBbBBBBBBbBbBbB",
        "gggggggggggggggggggggggggggg",
        "gggggggggggggggggggggggggggg",
      ],
    },
  };

  // ASCII 网格 → rect ops（合并同色连续行）
  function gridToRects(grid, palette) {
    const rows = grid.length;
    const cols = grid[0].length;
    // 逐行扫描同色 runs
    const ops = [];
    for (let y = 0; y < rows; y++) {
      let x = 0;
      while (x < cols) {
        const ch = grid[y][x];
        if (ch === "." || ch === " ") { x++; continue; }
        const color = palette[ch];
        if (!color) { x++; continue; }
        // 向右延伸到颜色变化
        let w = 1;
        while (x + w < cols && grid[y][x + w] === ch) w++;
        // 检查下面行能否往下合并（整块矩形）
        let h = 1;
        while (y + h < rows) {
          let canMerge = true;
          for (let dx = 0; dx < w; dx++) {
            if (grid[y + h][x + dx] !== ch) { canMerge = false; break; }
          }
          if (!canMerge) break;
          h++;
        }
        ops.push([color, x, y, w, h]);
        x += w;
      }
    }
    return ops;
  }

  const sceneCache = {};
  function renderScene(name) {
    if (sceneCache[name]) return sceneCache[name];
    const s = SCENES[name];
    if (!s) return "";
    const ops = gridToRects(s.grid, s.palette);
    const w = s.grid[0].length;
    const h = s.grid.length;
    // 描边 rect：先画一层稍大的深色作底（伪描边），再在上面画原色 rect
    let body = "";
    for (const [color, x, y, rw, rh] of ops) {
      // 描边层：略大一圈的深色
      body += '<rect x="' + (x - 0.15) + '" y="' + (y - 0.15) +
        '" width="' + (rw + 0.3) + '" height="' + (rh + 0.3) +
        '" fill="rgba(0,0,0,0.35)"/>';
      // 原色层
      body += '<rect x="' + x + '" y="' + y +
        '" width="' + rw + '" height="' + rh +
        '" fill="' + color + '"/>';
    }
    sceneCache[name] = '<svg class="px-scene" viewBox="0 0 ' + w + ' ' + h +
      '" aria-hidden="true" shape-rendering="crispEdges">' + body + "</svg>";
    return sceneCache[name];
  }

  const cache = {};
  function svg(name, bead) {
    const key = name + (bead ? ":bead" : "");
    if (cache[key]) return cache[key];
    const ops = ICONS[name];
    if (!ops) return "";
    let body;
    if (bead) {
      // 拼豆风格：把每个矩形拆成 1×1 的圆豆，留出豆粒间隙
      const beads = [];
      for (const [c, x, y, w, h] of ops) {
        for (let dx = 0; dx < w; dx++) {
          for (let dy = 0; dy < h; dy++) {
            beads.push('<circle' + (c ? ' class="px-acc"' : '') +
              ' cx="' + (x + dx + 0.5) + '" cy="' + (y + dy + 0.5) + '" r="0.42"/>');
          }
        }
      }
      body = beads.join("");
    } else {
      body = ops.map(([c, x, y, w, h]) =>
        '<rect' + (c ? ' class="px-acc"' : '') +
        ' x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '"/>'
      ).join("");
    }
    cache[key] = '<svg class="px-icon" viewBox="0 0 16 16" aria-hidden="true" ' +
      (bead ? '' : 'shape-rendering="crispEdges"') + '>' + body + "</svg>";
    return cache[key];
  }

  function fill(root) {
    (root || document).querySelectorAll("[data-px]:not([data-px-done])").forEach(el => {
      el.dataset.pxDone = "1";            // 先标记，避免 MutationObserver 自我触发
      el.classList.add("px-ico");
      // 装饰层的图标用拼豆风格，UI 功能图标保持清晰方块
      const bead = el.classList.contains("px-deco") || !!el.closest(".px-decor-layer");
      el.innerHTML = svg(el.dataset.px, bead);
    });
  }

  /* ---------- 背景动态像素装饰 ---------- */
  const DECOR_KINDS = ["flower", "sparkle", "candy", "plane", "suitcase", "palm", "cloud"];
  const DECOR_ACCENTS = ["var(--accent)", "var(--accent2)", "var(--ok)", "var(--warn)"];

  // 只落在四周边框附近，避开中间内容区；tight 用于整页铺满时贴边
  function spot(rand, tight, idx) {
    if (tight) {
      // 登录页：卡片居中，只在外侧留白里落脚；四周留足图标尺寸，避免被视口裁切
      const zone = Math.floor(rand() * 3);
      if (zone === 0) return [0.6 + rand() * 2.6, 6 + rand() * 79];  // 左侧留白
      if (zone === 1) return [92.6 + rand() * 2.2, 6 + rand() * 79]; // 右侧留白
      return [16 + rand() * 66, 86 + rand() * 2.5];                  // 底部留白
    }
    // 轮流分配四条边，避免随机数把图案全挤到同一侧
    const edge = idx % 4;
    if (edge === 0) return [2 + rand() * 12, 8 + rand() * 78];
    if (edge === 1) return [80 + rand() * 11, 8 + rand() * 78];
    if (edge === 2) return [8 + rand() * 76, 3 + rand() * 10];
    return [8 + rand() * 76, 78 + rand() * 9];
  }

  function decorate(target, count, fixed) {
    if (!target || target.dataset.pxDecorOn) return null;
    target.dataset.pxDecorOn = "1";
    const layer = document.createElement("div");
    layer.className = "px-decor-layer" + (fixed ? " px-decor-fixed" : "");
    layer.setAttribute("aria-hidden", "true");

    // 固定种子的 mulberry32：保证每次刷新图案分布一致
    let seed = (count * 7919 + 13) | 1;
    const rand = () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };

    const used = [];
    for (let i = 0; i < count; i++) {
      let x = 0, y = 0;
      // 简单避让：和已有装饰太近就重抽，避免角落堆在一起
      for (let tries = 0; tries < 10; tries++) {
        const p = spot(rand, fixed, i);
        x = p[0]; y = p[1];
        if (!used.some(([ux, uy]) => Math.abs(ux - x) < 9 && Math.abs(uy - y) < 9)) break;
      }
      used.push([x, y]);

      const size = fixed ? 32 + Math.round(rand() * 10) : 32 + Math.round(rand() * 12);
      const sp = document.createElement("span");
      sp.className = "px-deco";
      sp.dataset.px = DECOR_KINDS[Math.floor(rand() * DECOR_KINDS.length)];
      sp.style.left = x.toFixed(1) + "%";
      sp.style.top = y.toFixed(1) + "%";
      sp.style.width = size + "px";
      sp.style.height = size + "px";
      sp.style.opacity = (0.78 + rand() * 0.16).toFixed(2);
      sp.style.setProperty("--px-acc", DECOR_ACCENTS[i % DECOR_ACCENTS.length]);
      sp.style.animationName = ["pxBob", "pxSway", "pxDrift"][i % 3];
      sp.style.animationDuration = (6 + rand() * 6).toFixed(1) + "s";
      sp.style.animationDelay = "-" + (rand() * 9).toFixed(1) + "s";
      layer.appendChild(sp);
    }
    target.appendChild(layer);
    fill(layer);
    return layer;
  }

  function mountDecor() {
    document.querySelectorAll("[data-px-decor]").forEach(el => {
      decorate(el, parseInt(el.dataset.pxDecor, 10) || 8, false);
    });
    // 登录 / 注册页：用三幅旅行风景像素画当大背景板
    if (document.body.classList.contains("auth-body")) decorateAuthScenes();
  }

  // 认证页专用：三幅大像素风景画，替代零散拼豆图标
  function decorateAuthScenes() {
    const target = document.body;
    if (target.dataset.pxScenesOn) return;
    target.dataset.pxScenesOn = "1";

    const layer = document.createElement("div");
    layer.className = "px-decor-layer px-decor-fixed px-scene-layer";
    layer.setAttribute("aria-hidden", "true");

    // [name, width, left, top, right, bottom, opacity, anim, dur]
    const SCENE_LAYOUT = [
      // 左下 灯塔（24×20 格 → 宽 240px 时高 200px）
      ["lighthouse", 240, "4%",  "auto", "auto", "5%",  0.72, "pxDrift", "7s"],
      // 右上 小屋（24×18 格 → 宽 210px 时高 158px）
      ["cottage",   210, "auto", "6%",  "3%",  "auto", 0.68, "pxBob",   "9s"],
      // 右下 天际线（28×16 格 → 宽 290px 时高 166px）
      ["skyline",   290, "auto", "auto","2%",  "4%",  0.62, "pxSway",  "11s"],
    ];

    SCENE_LAYOUT.forEach((s, i) => {
      const [name, width, left, top, right, bottom, opacity, anim, dur] = s;
      const wrap = document.createElement("div");
      wrap.className = "px-scene-wrap";
      Object.assign(wrap.style, {
        position: "absolute",
        left: left, top: top, right: right, bottom: bottom,
        width: width + "px",
        maxWidth: "40vw",
        height: "auto",
        opacity: opacity,
        animationName: anim,
        animationDuration: dur,
        animationIterationCount: "infinite",
        animationTimingFunction: "steps(4, end)",
        animationDelay: "-" + (i * 2.3) + "s",
        pointerEvents: "none",
      });
      wrap.innerHTML = renderScene(name);
      const svg = wrap.querySelector("svg");
      if (svg) { svg.style.width = "100%"; svg.style.height = "auto"; svg.style.display = "block"; }
      layer.appendChild(wrap);
    });

    target.appendChild(layer);
  }

  window.PxIcon = { fill, svg, decorate, renderScene, scenes: Object.keys(SCENES), names: Object.keys(ICONS) };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => { fill(); mountDecor(); });
  } else {
    fill();
    mountDecor();
  }

  // 行程列表 / 聊天气泡 / 空状态都是运行时生成的，兜底监听一次
  let queued = false;
  new MutationObserver(() => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; fill(); });
  }).observe(document.body, { childList: true, subtree: true });
})();
