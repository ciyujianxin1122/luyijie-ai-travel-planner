# 旅迹 · AI 旅行规划师

面向自由行游客的智能规划工具：**登录注册 → 多轮需求收集 → Agent 工具调用（天气/景点/食宿价/交通/汇率）→ 结构化行程 JSON → 后端确定性预算核算 → 第二模型 AI 评审 → 导出行程 / 生成只读分享链接**，形成完整规划闭环；另含旅行知识库 RAG 问答、多模型对比实验与按用户的用量成本统计。

> 期末综合项目 · 自定方向（旅行生活）
> 前端原生 HTML/CSS/JS + Flask 后端 + DashScope OpenAI 兼容接口 + SQLite 持久化

---

## 一、核心功能

1. **账号体系与角色权限**
   - 注册 / 登录 / 登出，密码经 PBKDF2-SHA256 加盐哈希后入库，登录态用 Flask 签名 Cookie（7 天）；
   - 两种角色：**管理员**可管理用户（新建/停用/启用/重置密码/调整角色/删除，并支持按关键词/角色/状态查询）、维护知识库文档、查看全站统计与任意行程（只读）；**普通用户**只能看自己的会话、行程与用量；
   - 数据按用户隔离：会话、行程、调用日志都带 `user_id`，越权访问统一返回 403 并计入错误结构；
   - 停用账号立即失效：每次请求都校验账号状态，被停用的用户下一次请求即 401。

2. **智能行程规划（Agent + 工具调用 + 结构化输出）**
   - 自由文本输入需求，先做需求结构化抽取（目的地/天数/预算/偏好），缺关键信息自动追问（多轮）；
   - ReAct 式工具调用循环：模型每轮输出一个 JSON 动作（调工具或出结果），后端执行真实工具并把结果回喂，最多 5 轮；
   - 5 个确定性离线工具：天气预报（气候带生成）、景点库检索（15 城 81 个景点，含门票/时长/评分）、食宿日均价、城市交通、离线汇率；
   - 最终行程为严格 JSON（每天 3-5 项，含时间/类型/费用/提示），后端校验归一化后渲染时间轴；
   - **预算由后端逐项核算**（不让模型做算术），输出人均/合计/分类明细/超支判断。

3. **AI 行程评审（第二模型交叉评审）**
   - 用**不同厂商**的模型（默认 `deepseek-v4.1-flash`）当评审官，避免同源模型自评偏乐观；
   - 输入是「用户需求 + 行程 JSON + 后端预算快照」，输出五维评分（可行性/预算/节奏/偏好匹配/信息完整度）+ 问题清单（严重程度/第几天/问题/修改建议）+ 整体建议；
   - 评分只做参考，重点是 `issues[].fix` 给出的可执行修改，用户可据此再发"行程调整"指令。

4. **行程管理与会话持久化（SQLite）**
   - 行程自动保存，支持查看详情、删除、一句话调整（同一 JSON 契约重新生成，版本号递增）；
   - 规划过程的多轮对话、工具调用轨迹全部落库，刷新/重启不丢；会话列表按用户过滤，支持按标题实时搜索，无命中时显示空态。

5. **行程导出与只读分享**
   - Markdown 导出（含每日表格、预算、评审结论，可直接贴进笔记）；
   - iCalendar `.ics` 导出（每个行程项一个事件，时间取 `09:30` 式时刻，否则按上午 9:00/下午 14:00/晚上 19:00 兜底），可一键导入手机日历；
   - 只读分享：`secrets.token_urlsafe(12)` 生成不可猜测 token，游客访问 `/s/<token>` 即可查看行程与评审，**不含会话记录、工具轨迹与账号信息**，可随时取消分享使链接立即失效。

6. **旅行知识问答（RAG + 流式）**
   - 预置 8 份旅行资料（签证证件/交通出行/美食安全/行李应急/目的地季节/住宿订房/预算省钱/特殊人群），管理员可上传 `.txt/.md`；
   - 向量检索 Top-4，SSE 逐字流式输出，附可展开引用块（文件名/块号/相似度/原文）；低于 `MIN_SIM` 直接拒答，不消耗模型额度。

7. **多模型接入与对比实验**
   - 模型目录 `config.MODEL_CATALOG` 统一管理（id/名称/厂商/档位/输入输出单价/说明），前端顶栏可切换主模型，后端只接受白名单内的 id；
   - 对比页把同一需求（控制变量）喂给两个模型，并排展示耗时/token/估算成本/行程摘要。

8. **用量与成本统计**
   - `api_logs` 记录每次调用的 `tokens_in / tokens_out / cost_cny / user_id / session_id`；
   - 流式请求开启 `stream_options.include_usage` 取精确 usage，上游未返回时按字符数估算并标注「估算」；
   - 「用量统计」页展示今日/本月/累计成本与 token、按模型分布条形图、最近调用、模型价目表；管理端可切换看全站。

9. **明暗双主题与工程质量**
   - 「晨雾」浅色 / 「星夜」深色两套 CSS 变量主题，顶栏一键切换，首次跟随系统 `prefers-color-scheme`，选择记在 localStorage，`theme.js` 在 `<head>` 内同步执行避免首屏闪白；
   - 每次模型调用记录端点/模型/耗时/状态，前端「观测」抽屉可查；
   - 统一错误结构（auth/forbidden/network/timeout/request/server/structured/kb/not_found/config）分级提示；
   - 响应式布局：≤760px 侧栏抽屉化（左缘右滑打开、左滑关闭）、表格与卡片单列化，实测 579px 视口正常；桌面端侧栏可一键收起、拖拽右缘调宽（210–380px，双击恢复默认），宽度与收起状态记在 localStorage。

---

## 二、三层架构

```
┌─────────────────────────────────────────────────────────────┐
│  前端层  浏览器（原生 HTML/CSS/JS，双主题）                     │
│  templates/{login,index,share}.html + static/css + static/js│
│  Fetch / SSE / localStorage（主题、当前模型）                  │
└───────────────────────────┬─────────────────────────────────┘
                            │  Cookie: 签名会话（before_request 统一守卫）
                            │  /api/plan/stream  /api/chat/stream (SSE)
                            │  /api/auth/*  /api/plans/*  /api/admin/*
┌───────────────────────────▼─────────────────────────────────┐
│  后端层  Flask (app.py)                                      │
│  登录守卫 → 角色校验 → 参数校验 → 需求抽取                     │
│  → Agent 工具循环(agent.py/tools.py) → 结构化校验              │
│  → 预算核算 → AI 评审 → 落库(db.py) → 用量日志                 │
└───────────────────────────┬─────────────────────────────────┘
                            │  Authorization: Bearer <服务端环境变量>
┌───────────────────────────▼─────────────────────────────────┐
│  模型服务层  DashScope OpenAI 兼容接口                         │
│  qwen4-max（规划/问答·默认） qwen3.8-27b / MiniMax-M2.5 / Kimi │
│  deepseek-v4.1-flash（快模型+评审） qwen3.7-text-embedding（向量）│
└─────────────────────────────────────────────────────────────┘
```

**安全边界**：API Key 只存在于后端环境变量，前端任何请求体、响应体、日志都不包含 Key；`config.SECRET_KEY` 优先取环境变量，否则首次启动在 `data/.secret_key` 生成并持久化。

**职责划分**（答辩要点）：模型负责"决策与生成"（要不要调工具、行程内容、评审意见），后端负责"确定的事"（工具数据、预算算术、JSON 校验、权限判定、token 计价），前端只负责渲染——预算数字不是模型说的，是程序算的；权限也不是前端藏的，是后端每次请求校验的。

---

## 三、快速启动

### 方式一：双击启动（推荐）

双击项目根目录的 **`启动开发环境.bat`**，脚本会自动完成：

1. 检查 Python 与依赖（缺包自动 `pip install -r requirements.txt`）
2. 从 `.env` 读取 API Key
3. 启动 Flask（日志 `logs/flask.log`）
4. 启动 cloudflared 隧道（日志 `logs/tunnel.log`），并打印公网地址
5. 在窗口里汇总显示本地地址、公网地址与演示账号

关闭窗口（右上角 ×）或按 `Ctrl+C` 时，Flask 与隧道会被一起结束，公网地址立即失效。
清理能力由两层保证：Windows Job Object（kill-on-close）+ 独立看门狗进程 `scripts/watchdog.py`。

只想要本地、不开公网隧道时可执行：

```powershell
python scripts\launcher.py --local
```

### 方式二：命令行手动启动

```powershell
cd "FinalHomework\旅迹AI旅行规划师"
pip install -r requirements.txt          # 2. 安装依赖
copy .env.example .env                   # 3. 复制配置模板并填入 Key
python app.py                            # 4. 启动
# 5. 浏览器打开 http://127.0.0.1:5000 → 自动跳转登录页
```

`.env` 里的 `DASHSCOPE_API_KEY` 会在启动时自动加载（也可继续用环境变量 `$env:DASHSCOPE_API_KEY` 覆盖）。

演示账号（首次建库自动写入）：`admin / admin123`（管理员）、`demo / demo123`（普通用户），可用于体验两种角色。

首次启动自动将 `knowledge/` 下 8 份资料入库并向量化（数秒）；新增或内容变化的文档会在下次启动时自动增量入库，向量缓存于 `data/embed_cache.json`，未变化的内容不重复调用。旧版数据库可直接升级：`db.py` 用 `PRAGMA table_info` 做幂等迁移，缺失列自动补齐，历史无主数据归给管理员账号。

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DASHSCOPE_API_KEY` | 空 | 必填。只从服务端读取 |
| `DASHSCOPE_BASE_URL` | DashScope 兼容端点 | 换供应商只改这里 |
| `CHAT_MODEL` | `qwen4-max` | 规划 / 问答主模型（按账号额度配置） |
| `FAST_MODEL` | `deepseek-v4.1-flash` | 拒答生成 / 对比实验基线模型 |
| `REVIEW_MODEL` | `deepseek-v4.1-flash` | AI 评审官（跨厂商） |
| `EMBED_MODEL` | `qwen3.7-text-embedding-flash` | 向量模型 |
| `FLASK_SECRET_KEY` | 自动生成 | 登录态签名密钥；公网部署时建议显式设置 |
| `COOKIE_SECURE` | `0` | 公网 HTTPS 部署时置 `1`，Cookie 只在 HTTPS 传输 |
| `ENABLE_THINKING` | `0`（关闭） | 思考模式。关闭时约 12 倍提速、13 倍省 token（见第七章） |
| `MIN_SIM` | `0.35` | 检索相似度下限，低于此值直接拒答（防编造 + 省额度） |
| `MAX_TOOL_CALLS` | `5` | Agent 单次规划工具调用上限 |
| `PORT` | `5000` | 服务端口 |

---

## 四、接口设计

### 页面

| 路径 | 说明 |
| --- | --- |
| `/login` | 登录 / 注册页（双主题，右侧表单可切换） |
| `/` | 主界面（未登录 302 到 `/login?next=...`） |
| `/s/<token>` | 只读分享页（游客可访问，不含隐私数据） |

### 认证与权限

| 方法 | 路径 | 请求体 | 说明 |
| --- | --- | --- | --- |
| POST | `/api/auth/register` | `{username, password, display_name?}` | 注册即登录；重名 409、格式错误 400 |
| POST | `/api/auth/login` | `{username, password}` | 成功写入签名 Cookie；密码错 401、被停用 403 |
| POST | `/api/auth/logout` | — | 清空会话 |
| GET | `/api/auth/me` | — | 当前用户（未登录返回 `user:null`） |
| GET | `/api/admin/users` | — | 仅管理员：用户列表（含会话数/行程数/累计成本） |
| POST | `/api/admin/users` | `{username, password, display_name?, role?}` | 仅管理员：新建账号 |
| PATCH | `/api/admin/users/<id>` | `{status?, role?, password?, display_name?}` | 仅管理员：停用/启用、改角色、重置密码 |
| DELETE | `/api/admin/users/<id>` | — | 仅管理员：删除账号及其会话/行程 |
| GET | `/api/admin/stats` | — | 仅管理员：全站概览 |

权限细则：不能停用/降级/删除自己；系统始终保留至少一个可用管理员；管理员读他人行程为只读（不能调整/评审/删除）。

### 业务接口

| 方法 | 路径 | 请求体 | 返回 / 错误 |
| --- | --- | --- | --- |
| GET | `/api/health` | — | Key 状态、模型列表、知识库状态 |
| GET | `/api/models` | — | 模型目录（含单价，用于前端下拉与价目表） |
| GET | `/api/tools` | — | Agent 可用工具清单 |
| GET/POST/DELETE | `/api/documents[/<id>]` | multipart `file` | 查询全员可读；上传/删除仅管理员 |
| POST | `/api/chat/stream` | `{question, session_id?, model?}` | SSE：meta(引用)→delta→done/error |
| GET/DELETE | `/api/sessions[/<id>]` | `?mode=chat|plan` | 只返回自己的会话；越权 403 |
| GET | `/api/history/<sid>` | — | 历史消息（含引用/行程 meta） |
| POST | `/api/plan/stream` | `{message, session_id?, model?}` | SSE：meta→phase→tool*→done(clarify/plan) |
| GET/DELETE | `/api/plans[/<id>]` | `?scope=all`(管理员) | 行程列表/详情/删除 |
| POST | `/api/plans/<id>/adjust` | `{instruction, model?}` | SSE：调整后完整行程（版本+1） |
| POST | `/api/plans/<id>/review` | `{model?}` | AI 评审 JSON（结果写入 `plans.review_json`） |
| GET | `/api/plans/<id>/export.md` | — | Markdown 附件下载 |
| GET | `/api/plans/<id>/export.ics` | — | iCalendar 附件下载 |
| POST/DELETE | `/api/plans/<id>/share` | — | 生成/取消只读分享 token |
| GET | `/api/share/<token>` | — | 游客可读的行程数据（无 trace/账号） |
| POST | `/api/compare` | `{requirement, models:[a,b]}` | 双模型结果/耗时/token/估算成本 |
| GET | `/api/usage` | `?session_id=&scope=all` | 今日/本月/累计、按模型分布、最近调用、单价表 |
| GET | `/api/logs` | `?limit=20&scope=all` | 模型调用观测（含 token 与成本） |

统一错误结构：`{"status":"error","error":{"type":"...","message":"中文提示","status":502}}`

`type` 取值：`auth`（未登录/Key 无效）/ `forbidden`（越权）/ `arrears`（账号欠费）/ `request`（参数错误）/
`network` / `timeout` / `rate_limit` / `server` / `structured`（模型输出不符合 JSON 契约）/
`kb`（知识库未就绪）/ `not_found` / `config`（未配置 Key）。

---

## 五、数据设计（SQLite `data/travel.db`）

| 表 | 用途 | 关键字段 |
| --- | --- | --- |
| `users` | 账号与角色 | `username(唯一), password_hash, display_name, role(admin/user), status(active/disabled), last_login_at` |
| `sessions` | 会话 | `user_id, title, mode(chat/plan), updated_at` |
| `messages` | 消息 | `session_id, role, content, meta_json(引用/行程)` |
| `documents` / `chunks` | 知识库 | `filename, chunk_count` / `doc_id, chunk_index, content` |
| `plans` | 结构化行程 | `user_id, destination, days, payload_json, budget_json, trace_json, requirement_json, review_json, share_token, version` |
| `api_logs` | 调用观测与计费 | `user_id, session_id, endpoint, model, latency_ms, status, tokens_in, tokens_out, cost_cny` |

迁移方式：建表后逐条 `PRAGMA table_info` 检查，缺失列用 `ALTER TABLE ADD COLUMN` 补齐（幂等，可反复执行）。

向量不落库，按「模型名 + 内容哈希」缓存在 `data/embed_cache.json`。

**权限模型落到 SQL 上**：所有列表/详情查询都带 `WHERE user_id = ?`，管理员的跨用户读取是显式分支（`scope=all`）而不是默认行为。

---

## 六、关键 Prompt 记录（四要素，详见 prompts.py 注释）

1. **需求结构化抽取**：只输出 JSON；只有 destination/days 可进 missing 触发追问。
   迭代：最初 budget 也追问导致体验差，改为缺省按"舒适"档。
2. **Agent 规划主循环**：一轮一个 JSON 动作（tool 或 final）；费用必须来自工具或保守估计。
   迭代：曾允许多工具并行输出，解析对齐困难，改为 ReAct 单动作后成功率接近 100%。
3. **行程调整**：同一 JSON 契约，只改指令涉及部分，输出完整行程。
4. **RAG 问答约束**：仅依据资料，引用标注 [块N]，未覆盖则拒答。
5. **AI 行程评审**：角色是"评审官"而非"助手"，要求挑毛病；固定五维 JSON 结构；
   分数分布给锚点（普通 65-80 / 优秀 85-92 / 95+ 近乎无瑕疵），避免模型一律打 90 分；
   硬伤（同日跨城往返、闭馆日、预算严重超支、单日超 6 项）必须列为 `severity=high`。

---

## 七、实测数据与调优记录

以下数据均在真实模型上实测（`api_logs` 有原始记录，可在「观测」抽屉与「用量统计」页查看）。

### 1. 思考模式：12 倍提速 + 13 倍省 token

同一"生成 3 天成都行程 JSON"任务，仅改 `enable_thinking`：

| 配置 | 耗时 | completion tokens | 其中思考 token |
| --- | --- | --- | --- |
| 默认（思考开） | 144.3 s | 7203 | 6592 |
| `enable_thinking=false` | **11.6 s** | **555** | 0 |

结论：思考 token 占输出 91%，却是纯粹的额外开销——行程生成属于"结构化填充"而非"复杂推理"，因此在 `config.ENABLE_THINKING` 中默认关闭（需要深推理时设 `ENABLE_THINKING=1`）。

### 2. 非流式超时 → 流式改造

初版 Agent 每步用非流式请求，最终行程生成 120 s 整体超时被中断（日志 `agent_loop` 状态 timeout）。
改为流式累加后，超时判定从"整体耗时"变为"无数据间隔"，3 天行程稳定在 13-24 s 内完成。

### 3. 工具额度被耗尽 → 三轮修复

实测模型曾连续 5 次调用工具（`search_attractions` 换 3 个关键词反复搜同一城市），把额度耗尽却没有机会输出 final，直接报"规划步骤过多"。
修复：① Prompt 写明"每工具最多 1 次、总调用 ≤4 次"；② 后端对相同 `(工具,参数)` 去重不执行；③ 达上限后不终止循环，而是明确要求模型立即输出 final 并保留 3 轮收尾机会。

### 4. 工具数据覆盖不足 → 补齐城市库

演示时实测「苏州 2 天」场景，景点/食宿/天气三个工具全部返回 `ok=false`，虽然模型能按通用知识兜底，但工具卡显示失败，观感与"确定性工具"叙事冲突。
修复：景点库从 12 城扩到 **15 城 / 81 个景点**（新增苏州、南京、广州），并同步补齐气候带、交通、食宿日均价三张表，保证同一城市四个工具口径一致。

### 5. RAG 无关问题拒答（防编造 + 省额度）

未加阈值时，问"今天股市怎么样"仍会检索到相似度 0.30 的无关片段并喂给模型，有编造风险。
加入 `MIN_SIM=0.35` 后：低于阈值改走引导式拒答（用快速模型生成两三条换问方向，约 0.2 秒）；知识库内正常问题首条相似度实测 0.46 以上（见下表）。

| 问句 | Top 命中 | 相似度 |
| --- | --- | --- |
| 日本签证需要什么材料 | 01-签证与证件.md | 0.52 |
| 去泰国旅游需要注意什么 | 01-签证与证件.md | 0.52 |
| 高原旅行要注意什么 | 04-行李应急与安全.md | 0.46 |

量化评测用 `python scripts/eval_rag.py`：读 `data/rag_eval_set.json` 里固定的 24 条问题（16 条覆盖八个主题、8 条与旅行无关），走生产链路 `rag.retrieve`，结果写入 `data/rag_eval_result.json`。实测命中率 16/16 即 100%，Top-1 命中率 14/16 即 87.5%，拒答准确率 7/8 即 87.5%，误拒 0；有覆盖问题的平均最高相似度 0.570，无关问题只有 0.302。

### 6. 核心链路实测耗时

| 场景 | 耗时 | 工具调用次数 |
| --- | --- | --- |
| 需求抽取 | 3-10 s | — |
| 单次工具步骤 | 2-5 s | — |
| 成都 3 天完整规划（含需求抽取 + 3 工具 + 行程生成 + 预算核算） | **24 s** | 3 |
| 杭州 3 天完整规划（登录态 + 会话隔离 + 用量归属） | **25.3 s** | 3 |
| 行程调整（改第 2 天为户外） | **17 s** | 1 |
| 双模型对比（max vs flash，一次生成） | **8-18 s** | — |
| RAG 流式问答（80 段增量） | **6.7 s** | — |
| AI 评审（deepseek-v4.1-flash，跨厂商） | **4.3-4.4 s** | — |

### 7. 双模型对比实测

同需求「苏州 2 天，喜欢园林和面食，人均 1200」：

| 模型 | 耗时 | 输出字数 | 输出 token | 估算成本 | 评审分 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| qwen4-max | 5.0 s | 630 | 284 | ¥0.0206 | 78 | 成功 |
| deepseek-v4.1-flash | 2.5 s | 628 | 259 | **¥0.0007** | 78 | 成功 |

观察：两者输出字数与交叉评审分接近（均 78），但 flash 单价约为 max 的 1/30，单份成本差约 30 倍，且更快。说明在「短行程 + 强 JSON 契约 + 后端校验兜底」的场景下，轻量模型性价比很高；旗舰模型的优势更多体现在复杂多日行程的稳定性上。（数值为某次实测，随账号与时间浮动。）

### 8. 成本核算实测

| 场景 | token（输入+输出） | 估算成本 |
| --- | --- | --- |
| 杭州 3 天规划（含需求抽取 + 3 工具 + 流式生成，共 5 次调用） | 4367 + 979 | ¥0.146 |
| AI 评审（deepseek-v4.1-flash，1500 token 输出上限） | 约 1500 + 470 | ¥0.0025 |

说明：单次完整规划约 0.15 元，评审约 0.002 元——这也是把评审放在轻量模型、把规划放在旗舰模型的原因（钱花在生成上，不花在挑毛病上）。

---

## 八、部署上线（公网可访问）

项目为单进程 Flask + SQLite，无需数据库服务器，可用内网穿透把本机服务映射到公网 HTTPS：

```powershell
# 一条命令搞定（Flask + 隧道 + 地址打印）
双击 启动开发环境.bat
```

等价的手动命令：

```powershell
python app.py                                  # 终端 1：本机 5000
tools\cloudflared.exe tunnel --url http://127.0.0.1:5000   # 终端 2：临时隧道
# 输出中会出现形如 https://xxxx-xxxx.trycloudflare.com 的公网地址
```

注意事项（答辩可讲）：
- 公网 HTTPS 下建议设 `COOKIE_SECURE=1`，让登录 Cookie 只在 HTTPS 传输；
- 临时隧道地址每次重启都会变，仅用于演示；正式部署可换成固定隧道或云服务器 + gunicorn；
- 隧道只负责"网络可达"，权限仍由后端 `before_request` 守卫 + 角色校验保证，公网访问同样需要登录。

---

## 九、目录结构

```
旅迹AI旅行规划师/
├── 启动开发环境.bat        # 一键启动：依赖检查 → Flask → 隧道 → 打印地址；关窗即全部退出
├── app.py                  # Flask 入口与全部路由（登录守卫/SSE/Agent 线程队列/导出/分享）
├── requirements.txt
├── .env.example / .env     # Key 配置模板 / 本地实际配置（.env 不入版本库）
├── backend/                # 业务代码
│   ├── config.py           # 模型目录/单价/鉴权/路径/检索/Agent 参数（环境变量）
│   ├── auth.py             # 账号与权限：密码哈希、登录态、角色校验、种子账号
│   ├── db.py               # SQLite 建表、幂等迁移、调用日志（含 token 与成本）
│   ├── llm.py              # 模型客户端（错误分级/流式 usage/量化成本/宽松 JSON 解析）
│   ├── agent.py            # 需求抽取 + ReAct 工具循环 + 校验 + AI 评审 + 对比实验
│   ├── prompts.py          # 全部 Prompt 模板（含五要素与迭代记录）
│   ├── rag.py              # RAG 核心（复用课程实验4：切分/向量缓存/Top-K）
│   └── tools.py            # 5 个确定性旅行工具（15 城）+ 确定性预算核算
├── scripts/                # 开发与运维脚本
│   ├── launcher.py         # 启动编排（健康检查/隧道地址提取/进程守护）
│   ├── watchdog.py         # 独立看门狗：启动器退出后回收子进程
│   ├── build_report_v2.py  # 生成期末报告 docx（按课程模板排版）
│   ├── eval_rag.py         # RAG 检索与拒答评测（24 条评测集，输出命中率/拒答准确率）
│   └── screenshot_appendix.py  # Playwright 生成附录截图
├── tools/cloudflared.exe   # 内网穿透客户端
├── docs/                   # 期末报告 docx + shots/ 截图（B01–B16）
├── logs/                   # 运行时日志 flask.log / tunnel.log
├── knowledge/              # 预置旅行知识库（8 份）
├── data/                   # 运行时生成：travel.db、embed_cache.json、.secret_key
├── templates/              # index.html（主界面）/ login.html（登录注册）/ share.html（只读分享）
├── static/css/style.css 与 static/js/{theme,api,chat,plan,app,login,share}.js
└── miniprogram/            # 微信小程序套壳：web-view 加载同一套 H5，配置见 config/index.js
```

## 十、常见问题排查

| 现象 | 处理 |
| --- | --- |
| 打开首页被跳到登录页 | 正常行为：未登录统一 302 到 `/login`，登录后回到原路径 |
| 登录提示「账号已被管理员停用」 | 管理员在「用户管理」里重新启用，或改用 demo 账号 |
| 页面显示"未配置 Key" | 当前窗口 `$env:DASHSCOPE_API_KEY="..."` 后重启 |
| 规划一直"结构化失败" | 模型偶发非 JSON 输出，重试一次（后端已有纠正回喂） |
| 知识库"向量化失败" | 检查 Key 与向量模型名后重启 |
| 跨设备复制链接打不开 | 本地 `127.0.0.1` 只能本机访问，公网演示需按第八章开隧道 |
| 端口被占用 | `$env:PORT="5001"` 后重启 |
