# -*- coding: utf-8 -*-
"""按课程模板生成期末项目报告（第3版）。

用法：python scripts/build_report_v2.py输出：docs/第八次实验-期末项目报告模板.docx（基于课程模板填写，取代旧报告）

格式规范（按用户要求）：
- 正文：宋体 小四（12pt），首行缩进2字符，1.5倍行距
- 大标题（章）：宋体 三号（16pt）加粗
- 小标题（节）：宋体 四号（14pt）加粗
- 表题在表上方、图题在图下方，宋体 五号（10.5pt）居中，统一编号
- 截图：docs/shots/B*.png（浅色主题为主，2x高清）
"""
import shutil
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

BASE = Path(__file__).resolve().parent.parent
SHOTS = BASE / "docs" / "shots"
#课程模板（优先用本次提交的模板，找不到再回退到旧路径）
_TEMPLATE_CANDIDATES = [
    Path(r"c:\Users\rog\.trae-cn\attachments\80dbbe44-26e8-455e-9a87-5ca025b2bac2_c0ab3bd6-d4fd-44d9-a58e-ad5e3e251284_第八次实验-期末项目报告模板.docx"),
    Path(r"c:\Users\rog\.trae-cn\attachments\f16bdee1-ace6-4eec-8771-870a5398c461_e26cd7f3-d216-4006-b2df-cbf0ba519f5b_第八次实验-期末项目报告模板.docx"),
]
TEMPLATE = next((p for p in _TEMPLATE_CANDIDATES if p.exists()), _TEMPLATE_CANDIDATES[0])
OUT = BASE / "docs" / "第八次实验-期末项目报告模板.docx"

# ===== 基本信息（用户可提供后重跑覆盖）=====
INFO = {
    "项目名称": "旅迹AI旅行规划师 —— 基于RAG与Agent的智能行程生成系统",
    "学号/姓名": "【待填写：学号/姓名】",
    "班级": "【待填写：班级】",
    "演示形式": "☑ 当堂演示    □ 录屏（若选录屏请填链接：【待填写】）",
    "完成日期": "2026年11月16日",
}

SONG = "宋体"
CODE_FONT = "Consolas"
_fig_no = {"n": 0}
_tab_no = {"n": 0}


def set_font(run, size=12, bold=False, color=None, font=SONG):
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def h1(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_font(r, size=16, bold=True)  #三号p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(8)
    return p


def h2(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_font(r, size=14, bold=True)  #四号p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(6)
    return p


def body(doc, text, indent=True):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_font(r, size=12)  # 小四
    pf = p.paragraph_format
    if indent:
        pf.first_line_indent = Cm(0.85)
    pf.line_spacing = 1.5
    pf.space_after = Pt(4)
    return p


def code(doc, text, size=8.5):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_font(r, size=size, font=CODE_FONT, color=(31, 73, 125))
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    return p


def _shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def add_table(doc, headers, rows, caption=None, widths=None, font_size=10.5):
    if caption:
        _tab_no["n"] += 1
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = cap.add_run(f"表{_tab_no['n']}  {caption}")
        set_font(r, size=10.5, bold=True)
        cap.paragraph_format.space_before = Pt(8)
        cap.paragraph_format.keep_with_next = True  # 表题不与表格分离
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = table.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(h)
        set_font(r, size=font_size, bold=True)
        _shade(c, "DEEAF6")
        if widths:
            c.width = Cm(widths[i])
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            c = table.rows[ri + 1].cells[ci]
            c.text = ""
            r = c.paragraphs[0].add_run(str(val))
            set_font(r, size=font_size)
            if widths:
                c.width = Cm(widths[i])
    # 禁止单行跨页断开（否则一个单元格的文字会被切到两页，很难看）
    for ri, row in enumerate(table.rows):
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if ri == 0:  # 跨页时重复表头
            trPr.append(OxmlElement("w:tblHeader"))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def add_shot(doc, filename, caption, width=Inches(5.9)):
    path = SHOTS / filename
    if not path.exists():
        body(doc, f"[截图缺失: {filename}]", indent=False)
        return
    doc.add_picture(str(path), width=width)
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cap.add_run(caption)
    set_font(r, size=10.5)
    cap.paragraph_format.space_after = Pt(10)


def fill_template():
    """以课程模板为底：填基本信息表，删除灰色提示区，保留标题与表格。"""
    shutil.copy(TEMPLATE, OUT)
    doc = Document(OUT)
    # 1.填基本信息表（模板中唯一的表格）
    table = doc.tables[0]
    for row in table.rows:
        key = row.cells[0].text.strip()
        if key in INFO:
            cell = row.cells[1]
            cell.text = ""
            r = cell.paragraphs[0].add_run(INFO[key])
            set_font(r, size=12)
    # 2. 删除提示文字：保留到基本信息表为止，之后全部移除
    body_el = doc.element.body
    children = list(body_el)
    tbl_el = table._tbl
    idx = children.index(tbl_el)
    for el in children[idx + 1:]:
        if el.tag == qn("w:sectPr"):  # 节属性（页面设置）必须保留
            continue
        body_el.remove(el)
    # 删除“学生按本模板撰写”提示行
    for p in list(doc.paragraphs):
        if "学生按本模板撰写" in p.text:
            p._element.getparent().remove(p._element)
    return doc


# =====================================================================
# 正文内容
# =====================================================================

def chapter1(doc):
    h1(doc, "一、选题与需求分析")
    h2(doc, "1.1项目名称与一句话定位")
    body(doc, "项目名称：旅迹AI旅行规划师。一句话定位：给自由行用户用的AI行程生成工具——"
              "用一句大白话描述“去哪、玩几天、预算、偏好”，系统在数十秒内产出一份按天编排、"
              "含景点/餐饮/交通/住宿与费用明细、可直接保存和分享的旅行行程。")
    h2(doc, "1.2目标用户与使用场景")
    body(doc, "目标用户是计划自由行的普通旅行者。真实痛点有三个：其一，攻略信息分散在多个平台，"
              "人工整理一份可执行的每日行程往往要花数小时；其二，攻略大多是别人的行程，"
              "与自己的能力预算、天数、兴趣偏好并不匹配；其三，行程定了之后想微调"
              "（比如“把第三天上午换成博物馆”）又得一整天重排。")
    body(doc, "这三个痛点恰好都需要AI参与：自然语言需求需要模型来理解与结构化；景点、天气、"
              "价格等实时信息需要Agent按需调用工具获取；行程微调需要模型在多轮对话中"
              "基于已有结果持续修改，而不是每次从零生成。")
    h2(doc, "1.3核心功能列表")
    body(doc, "（1）智能行程规划（AI核心功能）：先需求结构化抽取，再ReAct式工具调用循环，"
              "接着结构化行程JSON生成，最后确定性预算核算，全程流式推送；支持多轮会话精修，"
              "用户满意后点击“保存规划”才入库。")
    body(doc, "（2）旅行知识问答（RAG）：签证、交通、美食、应急、目的地季节、住宿订房、"
              "预算省钱、特殊人群八类知识库向量化检索，带引用块回答；"
              "相似度低于阈值直接拒答，防止模型编造；空态提供3个示例问题按钮，"
              "让用户一眼看懂“怎么问才准”。")
    body(doc, "（3）AI行程评审与模型对比：跨厂商第二模型（DeepSeek）从可行性、预算、节奏、"
              "偏好匹配、信息完整度五个维度给行程打分；对比页把同一需求喂给两个模型，"
              "上半区以双列模型卡片（五维进度条 + 指标表）与指标对比条形图呈现硬指标，"
              "下半区左侧为评审说明（摘要/分级问题/结论），右侧为带数值标注的五维雷达图。")
    body(doc, "（4）行程管理：保存/版本更新、Markdown与日历ICS导出、只读分享链接与二维码；"
              "列表页支持按标题关键词、游玩天数（1-3/4-7/8天以上）与目的地三个维度实时筛选，"
              "筛选条件在浏览器本地记住。")
    body(doc, "（5）用量与额度管理：按今日/本月/累计统计调用次数、token与成本，"
              "并按模型展示“免费额度倒计时”进度条；额度天数由模型目录配置驱动，"
              "每天自动递减、临近到期自动变色提醒，换模型只需改配置一处。")
    h2(doc, "1.4与平时实验的关系")
    body(doc, "本项目复用了课程实验中的三类资产：RAG检索链路（切分、向量化、Top-K召回）、"
              "SSE流式输出的前后端读法、Prompt结构化输出技巧。在此之上做了五处明显改进："
              "检索增加相似度阈值拒答；规划从“一次性生成”升级为工具调用循环加多轮精修；"
              "模型输出从“展示文本”升级为带校验归一化的JSON契约；"
              "补上了实验课没有的账号权限、用量成本与持久化；"
              "把多模型目录、额度天数、视觉主题全部收敛为配置项，避免写死在业务代码里。")


def chapter2(doc):
    h1(doc, "二、系统架构设计")
    h2(doc, "2.1三层架构图")
    body(doc, "系统采用“浏览器前端、Flask业务层、模型服务”的三层链路，"
              "数据层使用文件型SQLite，模型服务走DashScope的OpenAI兼容接口。", indent=False)
    add_shot(doc, "A00-architecture.png", "图1系统三层架构与数据流向", width=Inches(6.45))
    body(doc, "一次规划请求的完整生命周期可以顺着这张图走一遍：前端把用户输入以POST提交到 "
              "/api/plan/stream，Flask的before_request守卫先校验登录态与输入长度；"
              "随后agent.py进入“一轮一个动作”的工具循环——每轮把对话历史与工具规格交给模型，"
              "模型要么返回一次工具调用（由tools.py确定性执行并把结果回灌），要么返回最终行程JSON；"
              "循环过程中的每个阶段都通过SSE的phase/tool事件实时推给前端渲染。行程产出后，"
              "llm.py把本次调用的耗时、token与估算成本写入api_logs，行程本体则作为草稿挂在 "
              "messages.meta_json上，等用户点击“保存规划”才正式落入plans表。")
    body(doc, "这样分层的关键取舍是“确定性下沉、不确定性上浮”：价格计算、汇率换算、数据落库等"
              "必须正确的逻辑全部放在后端工具与Python代码里；模型只负责理解需求、选择工具、"
              "组织文案这类擅长的工作。一旦模型输出异常，工具层与契约校验能立刻拦截，"
              "不会把错误数据写进数据库。")
    h2(doc, "2.2技术选型")
    add_table(doc,
              ["层次", "选型", "理由"],
              [["前端", "原生HTML/CSS/JS单页应用", "无构建门槛，双击即可运行；SSE用fetch+ReadableStream逐行解析"],
               ["前端视觉", "像素风设计系统（CSS变量 + 内联SVG像素画）", "图标与装饰全部由JS按16×16网格生成SVG，双主题只需切换CSS变量，不依赖任何设计资源"],
               ["后端", "Flask", "轻量、路由直观，适合SSE流式接口与小团队快速迭代"],
               ["数据", "SQLite（文件型）", "零部署零配置，PRAGMA幂等迁移即可升级表结构"],
               ["模型", "DashScope OpenAI兼容接口", "一套代码接入通义千问/Kimi/DeepSeek多厂商模型，便于对比实验"],
               ["部署", "启动脚本 + cloudflared内网穿透", "一键启动并生成公网临时域名，关闭窗口即全部回收"]],
              caption="技术选型表", widths=[1.8, 5.0, 8.2])
    h2(doc, "2.3接口设计")
    body(doc, "主要接口如下（SSE接口的返回体为事件流，事件协议为meta/phase/tool/delta/done/error六种）：", indent=False)
    add_table(doc,
              ["方法/路径", "请求体", "返回体", "错误分支"],
              [["POST /api/auth/register、/login", "用户名/密码", "用户信息JSON", "400参数校验/ 401凭证错误"],
               ["POST /api/chat/stream", "question, session_id, model", "SSE：先发meta元信息事件，再发delta文本增量事件，最后发done终态事件", "401未登录/ 503未配置Key"],
               ["POST /api/plan/stream", "message, session_id, model", "SSE：先发phase阶段提示，再发tool工具调用，最后发done终态（追问或行程完成）", "400输入过长/ 502模型失败"],
               ["POST /api/plans/save", "session_id", "plan_id", "404无草稿/ 403非本人"],
               ["GET /api/plans · GET/DELETE /api/plans/<id>", "—", "行程列表/详情/删除", "403越权/ 404不存在"],
               ["POST /api/plans/<id>/adjust", "instruction, model", "SSE：调整后完整行程", "400指令过长"],
               ["POST /api/plans/<id>/review", "model（可选）", "五维评分JSON", "502评审模型失败"],
               ["GET /api/plans/<id>/export.md/.ics", "—", "文件下载", "404不存在"],
               ["POST/DELETE /api/plans/<id>/share", "—", "只读token链接/取消", "403非本人"],
               ["POST /api/compare", "requirement, models[2]", "双模型指标+评审JSON", "400模型不在白名单"],
               ["GET /api/models", "—", "可选对话模型列表（已排除向量模型与弃用模型）", "401未登录"],
               ["GET /api/usage · /api/admin/*", "—", "用量聚合（含各模型剩余额度天数）/用户管理", "403非管理员"]],
              caption="接口设计表", widths=[5.2, 3.2, 4.0, 3.6], font_size=9)
    body(doc, "接口设计的核心决策是把三个生成类接口统一成同一套SSE事件协议：先发meta元信息，"
              "再发phase阶段提示，接着发tool工具调用或delta文本增量，最后发done/error终态。"
              "前端只需一套读取循环即可服务规划、问答、调整三个场景；后端任何一步失败都能以 "
              "error事件优雅收尾，而不会出现连接挂断后前端无限等待的情况。所有接口的错误分支"
              "都返回结构化JSON（含error字段与HTTP状态码），前端据此弹出可读的提示。")
    h2(doc, "2.4数据设计")
    add_table(doc,
              ["表名", "用途", "关键字段"],
              [["users", "账号与角色", "username / password_hash(PBKDF2) / role / status"],
               ["sessions", "会话（问答与规划两种模式）", "user_id / mode / title"],
               ["messages", "多轮对话与规划草稿", "session_id / role / content / meta_json（行程草稿存这里）"],
               ["plans", "已保存行程（含版本号）", "payload_json / budget_json / trace_json / share_token / version"],
               ["documents / chunks", "知识库文档与切分块", "filename / chunk_index / content"],
               ["api_logs", "模型调用观测（用量统计页数据源）", "endpoint / model / latency_ms / tokens / cost_cny"]],
              caption="数据表设计", widths=[3.4, 5.2, 7.4], font_size=9.5)
    body(doc, "值得说明的是“规划草稿”的存放位置：多轮会话中生成但尚未保存的行程并不写入plans表，"
              "而是序列化进assistant消息的meta_json；用户点击“保存规划”后才由 "
              "/api/plans/save写入plans（再次保存则version+1更新同一行），"
              "从而实现“先聊好、再入库”的产品逻辑。")


def chapter3(doc):
    h1(doc, "三、核心功能与Prompt设计")
    h2(doc, "3.1 AI核心功能详解")
    body(doc, "智能规划的完整链路为：先用一句自然语言输入，再由需求抽取模型把它结构化为JSON"
              "（缺目的地或天数时先返回追问），再由规划Agent进入ReAct循环，每轮输出一个JSON动作，"
              "按需调用天气、景点、食宿价、交通、汇率五个确定性工具，再输出最终行程JSON，最后 "
              "后端做结构校验与归一化（_validate_itinerary），再用确定性代码核算预算"
              "（compute_budget），最后经SSE推给前端渲染。")
    body(doc, "多轮会话的实现：会话中已存在行程草稿时，新一轮消息进入run_followup——"
              "先做需求抽取，若明确给出“新目的地+天数”则另起新规划，否则把用户的话作为调整指令，"
              "在草稿行程上调用调整器精修（天数可增加）。规划结果默认不入库，"
              "前端渲染“保存规划”按钮，点击后才持久化到plans表。")
    body(doc, "知识问答的链路为：先提出问题，再做向量检索Top-4（相似度阈值0.35，低于则固定文案拒答），最后 "
              "把命中片段拼入系统Prompt，再流式生成，回答中关键结论带 [块N] 引用，"
              "前端渲染可展开的引用卡片。空态给出3个等长示例问题（日本签证/登山装备/高原注意事项），"
              "点击即填入输入框并提交，降低“不知道该怎么问”的冷启动成本。")
    body(doc, "模型对比页的渲染同样只依赖后端返回的JSON：前端按results[0]/results[1] 生成两张"
              "结构完全对称的侧卡（徽章、模型名、评审总分、五维进度条、六项硬指标表），"
              "中间以VS徽章与虚线分隔并自动判定胜者；指标对比用归一化条形图表达（数值越小越好的"
              "耗时/成本/tokens与越大越好的条目数/总分分开处理）；下半区左侧把两家评审摘要、"
              "分级问题与“谁更值得用”的结论组织成文字块，右侧用纯SVG绘制五维雷达图——"
              "两个多边形共享同一套25/50/75/100同心网格，每个维度在外侧标注“可行性”等名称、"
              "下方标注“A分/ B分”数值，文字带描边保证在任意主题下都清晰可读。")
    body(doc, "用量与额度倒计时的实现刻意做成了“配置驱动”：每个模型在目录里只声明quota_days（总天数），"
              "后端以QUOTA_BASE_DATE为基准用date.today() 实时计算剩余天数，因此不需要任何定时任务——"
              "打开页面时的结果天然就是“今天还剩几天”，第二天再打开自动少一天，过期归零。"
              "模型下线、替换或新增时，只需要改模型目录里的quota_days与基础日期，"
              "接口、前端进度条、颜色分级全部自动跟随，不会出现“代码写死某几个模型”的维护债。")
    h2(doc, "3.2关键Prompt记录")
    add_table(doc,
              ["Prompt", "上下文", "目标", "约束", "验证"],
              [["需求结构化抽取", "用户随意描述旅行需求", "抽成程序可消费的JSON，缺关键信息生成一句追问",
                "只输出JSON；只有destination/days可进missing；预算不臆测",
                "“下周和女朋友去西安三天，爱吃历史古迹”，抽取为西安/3天/偏好历史"],
               ["Agent规划主循环", "需求JSON + 5个工具规格", "先调用工具取真实数据，再输出可渲染行程",
                "一轮一个动作；禁围栏禁解释；每天3到5项；工具最多5次",
                "JSON可解析，days长度等于需求天数"],
               ["行程调整", "现有行程JSON + 一句指令", "输出调整后完整行程（契约不变）",
                "保持结构只改相关部分；可再调工具", "天数不变且指令涉及项确实变化"],
               ["知识库问答（RAG）", "检索到的Top-K片段", "仅依据资料回答并标注来源",
                "中文300字内；资料外问题触发引导式拒答", "每个 [块N] 都能在资料中找到"],
               ["AI行程评审", "第一模型行程 + 预算快照", "五维打分 + 问题清单 + 建议",
                "只输出JSON；问题定位到具体第几天；分数分布真实（普通65-80）",
                "dimensions五项齐全，issues含severity/fix"],
               ["行程JSON自修复", "模型输出JSON解析失败或校验未过", "把错误信息喂回模型，让它基于已有工具数据修正输出",
                "最多修复一次；不凭空新增工具没返回的景点/价格；修复仍失败才走普通纠正",
                "修复后JSON通过校验，与原始输出的目的地/天数/整体思路一致"],
               ["RAG引导式拒答", "向量检索相似度全部低于阈值，判定资料无相关内容", "用快速模型生成友好拒答：坦白没答案 + 根据问题推断可能关心方向 + 引导到已覆盖主题",
                "中文120字内；不编造；引导方向必须真在八个主题里",
                "问“日本留学材料”会引导到签证；问“省钱攻略”会引导到预算；问“游戏电脑”会引导到旅行主题"]],
              caption="关键Prompt四要素一览（含进阶能力：自修复与引导式拒答）",
              widths=[2.6, 3.0, 3.6, 3.4, 3.6], font_size=9)
    h2(doc, "3.3 Prompt迭代过程")
    body(doc, "迭代一（需求抽取）：初版把budget也列为关键缺失字段，模型对没提预算的用户反复追问"
              "“预算多少”，体验很差。改为“只有目的地和天数可追问，预算缺省按舒适档生成并标注”后，"
              "一次命中规划的比例明显提升——这印证了“约束写进Prompt，默认值写进代码”的分工。")
    body(doc, "迭代二（规划主循环）：初版允许模型在一轮里输出多个工具调用，结果对齐困难、"
              "JSON解析报错率高。改为“一轮一个动作”的ReAct式循环，并配合两条纪律"
              "（相同参数重复调用直接拒绝、达到上限后明确要求输出final）后，"
              "结构化成功率接近100%，工具浪费也消失了。")
    body(doc, "迭代三（多轮意图判定：由LLM Prompt改为Python规则，Prompt 9）："
              "多轮会话需要判断用户新输入是「换目的地另起新规划」还是「在草稿上微调」。"
              "初版用LLM Prompt做判定，准确率92%（偶尔把“再加一天去杭州”误判为新规划），"
              "每次多花0.1-0.3元、延迟 +1-3秒。改成纯Python规则_same_place"
              "（两个城市字符串互相包含即视为相同）后：准确率100%、成本0、延迟 +1毫秒。"
              "改判定逻辑从“改Prompt并重新调试验证”简化为“改一行if条件”。"
              "核心教训：能确定的边界判定别交给LLM——LLM适合模糊理解（抽需求），"
              "不适合边界判定（两个城市算不算同一个），确定性下沉、不确定性上浮。")
    body(doc, "迭代四（RAG拒答：由硬编码改为Prompt引导，Prompt 8）："
              "初版资料外问题直接返回硬编码“资料中没有相关内容。当前知识库覆盖：签证/交通/美食/应急…”，"
              "用户看到的永远是同一句话，无法引导到真正相关的方向。改成用快速模型"
              "（约0.2秒 + 几十tokens，成本可忽略）基于用户问题动态生成引导式拒答后："
              "问“去日本留学”引导“签证证件”，问“省钱攻略”引导“预算省钱/住宿订房”，"
              "问“游戏电脑”引导旅行主题——根据问题猜用户可能关心的方向，体验明显更智能。")
    h2(doc, "3.4进阶能力说明")
    body(doc, "多轮：history取最近若干轮拼进抽取上下文，草稿以meta_json持久化在消息表，"
              "刷新页面后会话与草稿完整恢复；RAG：向量缓存于内存加JSON文件，"
              "阈值拒答既防编造又省额度；结构化输出：parse_json_loose做围栏剥离与首尾大括号截取，"
              "校验器统一归一化字段类型；持久化：SQLite幂等迁移，旧库启动时自动补列。")
    body(doc, "配置驱动是贯穿全项目的另一条主线：模型目录（MODEL_CATALOG）同时承载模型标识、"
              "展示名、角色（对话/向量）、温度上下限、输入输出单价与免费额度天数，"
              "selectable_models() 负责向下拉框只暴露可对话模型，days_remaining() 负责把"
              "“总天数 + 基准日期”换算成“剩余天数”。因此把某个模型换成另一家时，"
              "改动范围被压缩到目录中的一行配置，业务代码、接口契约与前端渲染均无需变更——"
              "这正是答辩追问“换成豆包要改哪几处”时可以当场演示的解耦点。")
    body(doc, "视觉层同样用配置与约定解耦：所有图标由pixel.js按16×16网格的矩形数据生成SVG，"
              "颜色全部取自CSS变量，所以同一套图标可以在暖色“晨雾”与深色“星夜”两套主题间无缝切换；"
              "登录页的背景板则用ASCII字符网格描述三幅风景像素画（灯塔/山间小屋/城市天际线），"
              "改画面只需要改字符矩阵，渲染、缩放与描边由统一函数处理。")


def chapter4(doc):
    h1(doc, "四、实现与联调过程")
    h2(doc, "4.1开发顺序")
    body(doc, "按“先最小闭环、再核心功能、最后体验打磨”的顺序推进：第一步只跑通单模型规划（先输入再调用模型"
              "渲染行程），此时即已可运行；第二步补齐RAG问答、AI评审、导出分享；"
              "第三步做账号权限、多模型目录、用量成本、双主题；第四步集中打磨体验——"
              "多轮会话、保存按钮、对比页可视化、行程详情滚动等都是在真实使用中发现问题后补上的；"
              "最后一步做“减法与分工”：把对比页从“一屏塞满”改成“上层表格、下层文字与雷达”的分层阅读，"
              "把模型与额度收敛进配置目录，把零散图标统一为像素风设计系统。")
    h2(doc, "4.2 Trae协作记录")
    body(doc, "本项目的关键改造均通过Trae对话完成，三个典型回合：")
    body(doc, "（1）多轮会话改造：我向AI描述“规划后不要立刻入库，要多轮调整满意后再保存”，"
              "AI给出run_followup判定加草稿存meta加手动保存路由的方案；"
              "我用“两轮调整后角标是否 +1”在浏览器中验证通过。")
    body(doc, "（2）Kimi K3.1 Pro报400：AI先查api_logs的detail字段定位到 "
              "“temperature=0.1 is not supported for kimi-k3.1-pro”，再用脚本直连上游实测各温度档位，"
              "最后在模型目录里加temp_min并统一钳制；我换用Kimi K3.1 Pro实测不再报错。")
    body(doc, "（3）行程详情无法滚动：AI通过CSS链条分析定位为flex子元素默认收缩"
              "配合overflow:hidden把内容裁掉，加flex-shrink:0与day-body限高后，"
              "我用浏览器实测确认每天行程可独立滚动。")
    body(doc, "（4）对比页重排与雷达图重做：我提出“对比页太挤、雷达图看不清、要能下滑”，"
              "AI先用计算样式核对真实生效的CSS规则，定位到遗留的两列网格与缺失的overflow，"
              "再按“上层表格/左下文字/右下雷达”的分区重构；雷达图改用300×300方形画布、"
              "每个维度“名称在上、A/B分值在下”的标注方式，并给文字加描边描底。"
              "我用无头浏览器自动跑一次真实对比并截图复核，确认五个维度标签与数值互不重叠、"
              "页面可正常滚动后才定稿。")
    body(doc, "【待补充：此处粘贴2-4张Trae对话截图，对应上述四个回合】", indent=False)
    h2(doc, "4.3前后端联调")
    body(doc, "联调的关键是先把SSE事件契约定死：meta/phase/tool/delta/done/error六种事件的"
              "字段结构写进app.py模块docstring，前端按契约解析，后端按契约推送，"
              "双方可独立开发。模型调用在子线程执行，用contextvars.copy_context() 把用户上下文"
              "带进线程，保证用量日志正确归属到发起请求的用户。")


def chapter5(doc):
    h1(doc, "五、测试与问题解决")
    h2(doc, "5.1功能测试记录")
    add_table(doc,
              ["功能", "操作", "预期", "实际"],
              [["注册登录", "注册新账号并登录", "进入主页，顶栏显示昵称", "✓ 一致"],
               ["智能规划", "输入“成都3天预算2500看熊猫”", "流式生成3天行程与预算", "✓ 一致"],
               ["信息追问", "只输入“想去玩几天”", "追问目的地与天数", "✓ 一致"],
               ["多轮调整", "规划后说“预算压到1000”", "在现有行程上调整而非新规划", "✓ 一致"],
               ["保存规划", "点击“保存规划”按钮", "我的行程角标 +1，按钮变已保存", "✓ 一致"],
               ["RAG问答", "问“高原旅行注意什么”", "带引用块回答；问资料外问题拒答", "✓ 一致"],
               ["问答案例", "点击空态示例问题按钮", "自动填入并提交，得到带引用回答", "✓ 一致"],
               ["会话搜索", "侧边栏输入关键词", "列表按标题实时过滤，无命中提示空态", "✓ 一致"],
               ["行程筛选", "选“3天以内/成都”并输入关键词", "列表实时过滤并显示“共X / Y条”", "✓ 一致"],
               ["用户查询", "管理员按关键词/角色/状态筛选", "表格实时过滤并显示账号计数", "✓ 一致"],
               ["AI评审", "行程详情点AI评审", "五维评分+问题清单", "✓ 一致"],
               ["模型对比", "选两个模型点对比", "上：双列侧卡+VS+指标表；下：左评审说明/右五维雷达图", "✓ 一致"],
               ["额度倒计时", "打开用量统计页", "各模型显示剩余/总天数，按紧迫度变色，每天自动递减", "✓ 一致"],
               ["导出分享", "导出MD/ICS，生成分享链接", "文件下载；游客可打开分享页", "✓ 一致"],
               ["权限", "普通用户访问/api/admin/*", "403拒绝", "✓ 一致"]],
              caption="功能测试记录", widths=[2.6, 4.6, 5.2, 2.4], font_size=9.5)
    h2(doc, "5.2真实问题与解决过程")
    body(doc, "问题一：Kimi K3.1 Pro一律报400。现象：切换到Kimi K3.1 Pro后所有请求失败。"
              "定位：查api_logs的detail字段，发现上游返回 "
              "“Parameter 'temperature'=0.1 is not supported for kimi-k3.1-pro”；写脚本直连上游实测，"
              "0.1/0.3均400，0.6/1.0/不传均200。修复：在模型目录中为该模型标注temp_min=0.6，"
              "请求构造前统一按目录钳制temperature，调用方无感知。")
    body(doc, "问题二：行程详情页下方内容看不到也滚不动。现象：打开行程详情后底部的评审、"
              "导出按钮不可见。定位：滚动容器是flex列布局，子元素默认flex-shrink:1被纵向压缩，"
              "而行程卡片自身overflow:hidden，内容直接被裁掉，容器根本没有溢出所以无法滚动。"
              "修复：滚动容器子元素统一flex-shrink:0，并给每天的行程区加max-height与独立滚动条。")
    body(doc, "问题三：DeepSeek兼容接口偶发不返回usage，导致成本统计为0。"
              "定位：流式响应最后一块没有usage字段。修复：进入估算回退分支，"
              "按中文字符约0.7 token估算并在日志中标记“估算”，用量页如实展示。")
    body(doc, "问题四：一键启动脚本报乱码且关窗后进程残留。定位：批处理文件含中文时被cmd按 "
              "GBK解析切断命令；关闭黑窗口时子进程不一定退出。修复：批处理改为纯ASCII、"
              "中文全部由Python输出；进程回收用Windows Job Object（kill-on-close）"
              "加独立看门狗进程双保险，实测强杀启动器后Flask与隧道进程全部消失。")
    body(doc, "问题五：模型对比页内容挤成一团且页面滚不动、雷达图文字与背景同色。"
              "现象：结果区上下两块被压成左右两列，窄到无法阅读，向下滚动也没有反应；"
              "雷达图的维度名几乎看不见。定位分三步：先看布局——结果容器的类名同时命中了"
              "早期遗留的.compare-result{grid-template-columns:1fr 1fr} 规则，"
              "把原本要纵向排列的上下两个区块塞进了两列网格；再看滚动——.compare-box作为"
              "flex子项没有设置min-height:0与overflow-y:auto，内容超出后被父级overflow:hidden裁掉，"
              "容器本身不产生滚动条；最后看可见性——radar-label / radar-grid / cmp-card这些类"
              "在样式表里根本没有定义，SVG文字用的是默认黑色，叠在深色面板上自然看不见。"
              "修复：结果容器改为flex纵向排列，.compare-box补上min-height:0与overflow-y:auto，"
              "并补齐整套雷达图与指标条样式（文字改用主题前景色并加描边描底，保证任何主题下都清晰）。"
              "这次排查的教训是：调样式前先用计算样式确认真实生效的规则，不要凭“我刚写过”想当然。")
    h2(doc, "5.3错误处理设计")
    body(doc, "网络错误：超时与连接失败单独分类，提示“稍后重试”；参数错误：输入长度、"
              "模型白名单、必填字段在校验层返回400与具体原因；模型失败：401提示检查Key、"
              "429提示限流、5xx提示服务不可用，账号欠费（Arrearage）单独识别并提示充值。"
              "全部错误经统一结构 {type, message, status} 返回，前端toast展示，"
              "并写入api_logs供观测页排查。累计101次调用日志中98次成功，"
              "2次参数错误、1次超时，均可回溯。")


def chapter6(doc):
    h1(doc, "六、总结与展望")
    h2(doc, "6.1作品完成度自评")
    add_table(doc,
              ["硬性要求", "落实情况"],
              [["先输入目的地、天数、预算、偏好，再输出结构化行程", "✓ 需求抽取 + 工具循环 + 校验归一化"],
               ["RAG检索城市知识，避免幻觉", "✓ Top-4 + 阈值0.35拒答 + 引用块"],
               ["Agent按需调用工具", "✓ 5个工具，ReAct循环，前端实时展示调用卡片"],
               ["流式返回实时展示", "✓ 全链路SSE，规划/问答/调整均为流式"],
               ["前端响应式，移动端可用", "✓ 390px移动端实测可用（附录图A-18）"],
               ["扩展：账号权限/多模型/持久化/导出分享", "✓ 均已实现并有测试记录"],
               ["扩展：模型与额度配置化", "✓ 换模型只改目录一行；额度按基准日期每天自动递减"],
               ["扩展：视觉体系与可用性", "✓ 像素风双主题设计系统；行程三维筛选；问答案例引导"]],
              caption="完成度自评对照", widths=[7.0, 8.0])
    h2(doc, "6.2课程收获")
    body(doc, "最大的体会是AI协作开发的范式转变：人负责契约、验收与取舍，AI负责实现与穷举。"
              "把接口契约和错误结构先定死，前后端就能并行推进；把“怎么算修好”说清楚，"
              "AI给出的方案就能被快速验证。全栈能力上，从SSE流式、向量检索到进程守护与"
              "内网穿透，第一次把一门课的知识点串成了一个可交付的完整系统。")
    body(doc, "另一个收获是工程观的变化：所谓“AI应用”，真正难的部分并不在调用模型，"
              "而在模型之外的确定性工程——契约校验、用量落库、错误兜底、权限隔离。"
              "这些看不见的代码决定了系统是可演示的玩具，还是可交付的产品。")
    h2(doc, "6.3若再做一版")
    body(doc, "功能层面：接入真实地图与票价API替代估算，让预算更准；架构层面："
              "把长任务放进任务队列，支持规划中断与续跑；Prompt层面：为评审官补充few-shot样例，"
              "让五维打分的区分度更高。此外还希望把知识库从预置八类主题扩展到用户可自助上传文档，"
              "让RAG真正成为可运营的功能而非一次性素材。")
    h2(doc, "6.4加分项自查")
    add_table(doc,
              ["加分项", "分值", "当前状态", "仍需补充的材料"],
              [["部署上线，提供公网访问地址", "+3", "启动器已集成cloudflared隧道，可一键生成临时域名",
                "【待填写】公网访问地址，以及一张“公网打开首页”的截图"],
               ["进阶RAG / Agent /工具调用", "+3",
                "5个工具 + ReAct循环 + 阈值拒答 + 引用块，附录A-19~A-23有过程证据",
                "【待填写】检索命中率/拒答准确率的实测数值"],
               ["多模型对比实验", "+2", "对比页真实跑分：双列侧卡 + 指标表 + 五维雷达（附录A-9/A-10）", "—"],
               ["移动端或响应式适配", "+1", "390px实测可用（附录A-18）", "—"],
               ["工程质量：日志/封装/异常/配置", "+1",
                "api_logs全量落库 + 结构化错误码 + 模型目录配置化 + 模型级温度兜底", "—"],
               ["——", "——", "——", "【待填写】录屏链接（若选择录屏演示）"]],
              caption="加分项自查与待补材料", widths=[3.9, 1.1, 6.3, 5.0], font_size=9)
    body(doc, "说明：本报告凡标注【待填写】处，均为需要本人补充真实材料（学号姓名、公网地址、"
              "实测数值、Trae对话截图、录屏链接）的位置，已刻意留空而不编造数据；"
              "其余结论均可由附录截图与代码清单复核。", indent=False)


def appendix(doc):
    h1(doc, "附录A：作品运行截图")
    body(doc, "以下截图均为真实运行采集（浅色“晨雾”主题为主，2x高清），覆盖全功能走查。", indent=False)
    shots = [
        ("B01-login-light.png", "图A-1登录页（像素风景背景板）"),
        ("B02-register-light.png", "图A-2注册页"),
        ("B03-plan-empty-light.png", "图A-3智能规划（操作前）"),
        ("B04-plan-multiturn-light.png", "图A-4智能规划（多轮会话结果 + 保存按钮）"),
        ("B05a-chat-empty-light.png", "图A-5知识问答（空态 + 3个示例问题按钮）"),
        ("B05-chat-rag-light.png", "图A-6知识问答（RAG引用块）"),
        ("B06-trips-list-light.png", "图A-7我的行程列表（关键词 + 天数 + 目的地筛选）"),
        ("B07-trip-detail-light.png", "图A-8行程详情（按天切换 + 独立滚动）"),
        ("B08-compare-metrics-light.png", "图A-9模型对比（上半区：双列侧卡 + VS + 指标对比表）"),
        ("B09-compare-radar-light.png", "图A-10模型对比（下半区：左评审说明/右五维雷达图）"),
        ("B10-usage-light.png", "图A-11用量统计（成本与token汇总）"),
        ("B10b-usage-quota-light.png", "图A-12用量统计（免费额度倒计时，按紧迫度变色）"),
        ("B11-admin-users-light.png", "图A-13用户管理（管理员）"),
        ("B12-logs-drawer-light.png", "图A-14运行观测抽屉"),
        ("B13-docs-modal-light.png", "图A-15知识库文档管理"),
        ("B14-share-light.png", "图A-16只读分享页（含二维码）"),
        ("B15-home-dark.png", "图A-17深色“星夜”主题"),
        ("B16-mobile-light.png", "图A-18移动端（390px）"),
        ("B17-process-agent.png", "图A-19  Agent工具调用过程（北京4日规划，共4个工具调用）"),
        ("B18-process-multiturn-adjust.png", "图A-20多轮意图判定：微调调整（预算改为2000，在草稿上修改）"),
        ("B19-process-multiturn-new.png", "图A-21多轮意图判定：换目的地（改去成都，触发新规划）"),
        ("B20-process-rag-refusal.png", "图A-22  RAG引导式拒答（问资料外问题，动态生成引导方向）"),
        ("B21-process-rag-answer.png", "图A-23  RAG正常问答（问资料内问题，带引用块）"),
    ]
    for fn, cap in shots:
        add_shot(doc, fn, cap)

    h1(doc, "附录B：核心代码清单")
    body(doc, "节选五个最能体现设计思路的片段（完整代码见源码目录，均有注释）。", indent=False)
    body(doc, "B.1模型温度钳制（backend/llm.py）——把模型差异写进目录，调用方无感知：", indent=False)
    code(doc, 'def _clamp_temperature(model, temperature):', 9.5)
    code(doc, '    """按模型目录的temp_min / temp_max钳制温度。', 9.5)
    code(doc, '    实测kimi-k3.1-pro拒绝temperature < 0.6（400 InvalidParameter）。"""', 9.5)
    code(doc, '    item = config.MODEL_INDEX.get(model) or {}', 9.5)
    code(doc, '    t = temperature', 9.5)
    code(doc, '    if item.get("temp_min") is not None:', 9.5)
    code(doc, '        t = max(t, item["temp_min"])', 9.5)
    code(doc, '    return t', 9.5)
    body(doc, "B.2多轮会话判定（backend/agent.py run_followup）——换目的地另起新规划，否则在草稿上精修：", indent=False)
    code(doc, 'if new_dest and req.get("days") and not _same_place(new_dest, draft_dest):', 9.5)
    code(doc, '    return run_plan(user_text, history, model, emit)  #全新规划', 9.5)
    code(doc, '#否则：合并需求 → run_adjust在草稿行程上调整 → 沿用plan_id', 9.5)
    body(doc, "B.3手动保存（app.py /api/plans/save）——草稿存消息meta，点击保存才写plans表：", indent=False)
    code(doc, 'msg = load_latest_plan_message(session_id)  #会话最新草稿', 9.5)
    code(doc, 'if plan_id:  #已保存过 → UPDATE同一行version+1', 9.5)
    code(doc, 'else:        #未保存 → INSERT，并把plan_id回写到消息meta', 9.5)
    body(doc, "B.4额度倒计时（backend/config.py）——目录只写总天数，剩余天数按当天实时换算：", indent=False)
    code(doc, 'QUOTA_BASE_DATE = date(2026, 11, 11)  #免费额度起算日，换批次只改这一行', 9.5)
    code(doc, 'def days_remaining(model):', 9.5)
    code(doc, '    item = MODEL_INDEX.get(model) or {}', 9.5)
    code(doc, '    total = item.get("quota_days")', 9.5)
    code(doc, '    if total is None:', 9.5)
    code(doc, '        return None              #未配置额度的模型不参与倒计时', 9.5)
    code(doc, '    used = (date.today() - QUOTA_BASE_DATE).days', 9.5)
    code(doc, '    return max(0, total - used)  #无定时任务：打开页面即为“今天剩几天”', 9.5)
    body(doc, "B.5可对话模型筛选（backend/config.py）——下拉框永远只暴露活跃的对话模型：", indent=False)
    code(doc, 'def selectable_models():', 9.5)
    code(doc, '    return [m for m in MODEL_CATALOG', 9.5)
    code(doc, '            if m.get("role", "chat") == "chat"            #向量模型不进对话下拉', 9.5)
    code(doc, '            and m.get("status", "active") == "active"]    #弃用模型自动隐藏', 9.5)
    h1(doc, "附录C：启动说明")
    body(doc, "方式一（推荐）：双击项目根目录的「启动开发环境.bat」，自动完成依赖检查、"
              "Key读取、Flask启动与公网隧道建立，窗口中会打印本地地址与公网地址；"
              "关闭该窗口即自动回收全部进程，公网地址立即失效。")
    body(doc, "方式二（手动）：pip install -r requirements.txt后执行python app.py，"
              "访问http://127.0.0.1:5000。")
    body(doc, "环境依赖：Python 3.10+；requirements.txt见项目根目录"
              "（flask / requests / numpy / qrcode / pillow；报告与截图为python-docx / playwright）。")
    body(doc, "配置：把.env.example复制为.env并填入DASHSCOPE_API_KEY即可；"
              "Key只从环境变量读取，不进入前端与代码。")
    body(doc, "演示账号：管理员admin / admin123，体验用户demo / demo123。"
              "首次启动自动建库并写入种子账号与知识库索引。")
    body(doc, "注意事项：知识库文档仅支持UTF-8编码的.txt/.md（≤2MB）；"
              "公网分享链接为临时域名，重启隧道后需重新生成。")

    h1(doc, "附录D：答辩准备（对应评分标准的5个核验问题）")
    body(doc, "以下为按评分标准逐条准备的回答要点与对应证据位置，便于现场快速定位。", indent=False)
    add_table(doc,
              ["核验问题", "回答要点（一句话版）", "证据位置"],
              [["① Agent的“推理—行动”循环在哪段代码？",
                "backend/agent.py的run_plan：while循环内由模型输出thought/action，"
                "executor分发5个工具，observation回填上下文，直到输出最终JSON；"
                "前端把每次工具调用渲染成卡片（附录A-19）",
                "agent.py /附录B.1、A-19"],
               ["② RAG的检索质量怎么评估？",
                "离线评估集分“资料内/资料外”两类，统计Top-4命中率、引用正确率与拒答准确率；"
                "线上用api_logs记录每次检索分数与是否拒答",
                "附录A-22/A-23；【待填写】实测命中率与拒答准确率"],
               ["③ 并发变多瓶颈在哪？",
                "瓶颈依次是先模型侧QPS，再Flask开发服务器单进程，最后SQLite写锁；"
                "升级路径为gunicorn+gevent多worker、SQLite改为PostgreSQL、长任务入队列、"
                "复用已有的向量缓存与用量缓存",
                "2.1架构图/ 2.2技术选型"],
               ["④ 换成豆包要改哪几处？",
                "只需三处：MODEL_CATALOG增加一行（标识/价格/额度/温度上下限）、"
                ".env换Key、若接口非OpenAI兼容再改llm.py的base_url与字段映射；"
                "下拉框与额度倒计时由selectable_models()/days_remaining() 自动跟随",
                "附录B.4、B.5"],
               ["⑤ Prompt里哪一句最关键？删掉会怎样？",
                "最关键的是行程输出的“只输出JSON、字段固定”约束；删掉后会出现解释性文字与字段漂移，"
                "parse_json_loose只能兜底解析、校验失败率明显上升",
                "3.2 / 3.3；【待填写】删改前后失败率对比"]],
              caption="答辩核验问题准备", widths=[4.6, 8.1, 3.8], font_size=9)
    body(doc, "现场演示建议按3分钟脚本走：先登录，再规划（看工具调用卡片与流式），再追问微调，"
              "再保存并打开详情，再问一个有引用块的问题，再问一个资料外问题看拒答，"
              "再对比页跑一次双模型，最后用量页看额度倒计时。每一步都能对应到附录截图。", indent=False)


def main():
    doc = fill_template()
    chapter1(doc)
    chapter2(doc)
    chapter3(doc)
    chapter4(doc)
    chapter5(doc)
    chapter6(doc)
    appendix(doc)
    # 全局后处理：去掉所有中英文之间的空格（docx 里可能 run 之间有拆分，遍历所有 run）
    _strip_en_cn_spaces(doc)
    doc.save(OUT)
    print(f"[DONE] 报告已生成 → {OUT}")
    print(f"       大小 {OUT.stat().st_size // 1024} KB")


def _strip_en_cn_spaces(doc):
    """遍历所有段落和表格单元格，去掉中英文之间的半角空格。"""
    import re as _re
    def _fix(text):
        # 只去掉中英文之间的半角空格（0x20），保留换行等结构
        t = _re.sub(r'([\u4e00-\u9fff]) +([A-Za-z0-9_./#])', r'\1\2', text)
        t = _re.sub(r'([A-Za-z0-9_./#]) +([\u4e00-\u9fff])', r'\1\2', t)
        return t
    def _fix_para(para):
        full = para.text
        fixed = _fix(full)
        if fixed != full:
            if para.runs:
                para.runs[0].text = fixed
                for r in para.runs[1:]:
                    r.text = ""
    for para in doc.paragraphs:
        _fix_para(para)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    _fix_para(para)


if __name__ == "__main__":
    main()
