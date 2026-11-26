# -*- coding: utf-8 -*-
"""旅行工具库：Agent 可调用的确定性工具（离线数据，演示可靠）。

设计说明：
- 工具结果是确定性的（同参数同结果），与模型的不确定性解耦，
  答辩时可清晰回答「哪些是模型生成的、哪些是程序算的」；
- 预算核算（compute_budget）由后端对行程 JSON 逐项求和，不让模型做算术；
- 天气为按月份气候带生成的伪预报（日期哈希取项，同日期结果稳定）。
"""
import hashlib
from datetime import datetime, timedelta

# ===================== 景点库 =====================
# name / tags / ticket(门票 元,0=免费) / hours(建议游玩时长) / rating / desc
ATTRACTIONS = {
    "北京": [
        {"name": "故宫博物院", "tags": ["历史", "文化", "地标"], "ticket": 60, "hours": 4, "rating": 4.9, "desc": "明清皇家宫殿，需提前官网预约"},
        {"name": "八达岭长城", "tags": ["历史", "户外", "地标"], "ticket": 40, "hours": 5, "rating": 4.8, "desc": "最经典的长城段，早出发避开人流"},
        {"name": "颐和园", "tags": ["园林", "文化", "休闲"], "ticket": 30, "hours": 4, "rating": 4.8, "desc": "皇家园林，昆明湖游船体验佳"},
        {"name": "南锣鼓巷", "tags": ["美食", "逛街", "夜景"], "ticket": 0, "hours": 2, "rating": 4.3, "desc": "胡同街区，小吃与文创店密集"},
        {"name": "天坛公园", "tags": ["历史", "文化", "晨练"], "ticket": 15, "hours": 3, "rating": 4.7, "desc": "祈年殿打卡，清晨可看中老年晨练"},
        {"name": "什刹海", "tags": ["夜景", "酒吧", "休闲"], "ticket": 0, "hours": 2, "rating": 4.5, "desc": "傍晚环湖散步，后海酒吧街"},
    ],
    "上海": [
        {"name": "外滩", "tags": ["地标", "夜景", "免费"], "ticket": 0, "hours": 2, "rating": 4.8, "desc": "万国建筑群与陆家嘴天际线，夜景最佳"},
        {"name": "上海博物馆", "tags": ["文化", "博物馆"], "ticket": 0, "hours": 3, "rating": 4.7, "desc": "青铜器与书画馆藏丰富，需预约"},
        {"name": "豫园", "tags": ["园林", "美食", "文化"], "ticket": 40, "hours": 2, "rating": 4.5, "desc": "明代园林，城隍庙小吃在旁"},
        {"name": "迪士尼乐园", "tags": ["亲子", "游乐", "IP"], "ticket": 475, "hours": 10, "rating": 4.7, "desc": "建议工作日前往，购买早享卡"},
        {"name": "武康路", "tags": ["文艺", "逛街", "咖啡"], "ticket": 0, "hours": 2, "rating": 4.5, "desc": "梧桐街区，武康大楼拍照点"},
        {"name": "东方明珠", "tags": ["地标", "观景"], "ticket": 199, "hours": 2, "rating": 4.4, "desc": "259米透明观光廊"},
    ],
    "成都": [
        {"name": "大熊猫繁育研究基地", "tags": ["动物", "亲子", "地标"], "ticket": 55, "hours": 4, "rating": 4.8, "desc": "务必早上8点前到，熊猫上午活跃"},
        {"name": "宽窄巷子", "tags": ["美食", "逛街", "文化"], "ticket": 0, "hours": 2, "rating": 4.4, "desc": "清代街区，三大炮与盖碗茶"},
        {"name": "都江堰", "tags": ["历史", "水利", "户外"], "ticket": 80, "hours": 4, "rating": 4.7, "desc": "两千年水利工程，可搭配青城山"},
        {"name": "锦里古街", "tags": ["美食", "夜景", "文化"], "ticket": 0, "hours": 2, "rating": 4.3, "desc": "紧邻武侯祠，夜景灯笼出片"},
        {"name": "人民公园", "tags": ["休闲", "茶馆", "本地"], "ticket": 0, "hours": 2, "rating": 4.5, "desc": "鹤鸣茶社体验成都慢生活"},
        {"name": "杜甫草堂", "tags": ["文化", "诗歌", "园林"], "ticket": 50, "hours": 2, "rating": 4.5, "desc": "诗圣故居，竹林清幽"},
    ],
    "西安": [
        {"name": "秦始皇兵马俑", "tags": ["历史", "地标", "博物馆"], "ticket": 120, "hours": 4, "rating": 4.9, "desc": "世界第八大奇迹，建议请讲解"},
        {"name": "西安城墙", "tags": ["历史", "骑行", "地标"], "ticket": 54, "hours": 3, "rating": 4.7, "desc": "现存最完整古城墙，可租自行车环游"},
        {"name": "大雁塔", "tags": ["历史", "佛教", "地标"], "ticket": 40, "hours": 2, "rating": 4.5, "desc": "玄奘译经处，北广场音乐喷泉"},
        {"name": "回民街", "tags": ["美食", "夜市", "小吃"], "ticket": 0, "hours": 2, "rating": 4.3, "desc": "羊肉泡馍、肉夹馍集中地"},
        {"name": "大唐不夜城", "tags": ["夜景", "表演", "免费"], "ticket": 0, "hours": 3, "rating": 4.6, "desc": "盛唐主题步行街，晚上有免费演出"},
        {"name": "陕西历史博物馆", "tags": ["博物馆", "历史", "文化"], "ticket": 0, "hours": 3, "rating": 4.8, "desc": "免费但需提前多天预约"},
    ],
    "杭州": [
        {"name": "西湖", "tags": ["地标", "湖景", "免费"], "ticket": 0, "hours": 5, "rating": 4.8, "desc": "环湖骑行或步行，苏堤春晓最经典"},
        {"name": "灵隐寺", "tags": ["佛教", "文化", "山林"], "ticket": 75, "hours": 3, "rating": 4.7, "desc": "飞来峰造像+灵隐寺联票"},
        {"name": "西溪湿地", "tags": ["自然", "湿地", "休闲"], "ticket": 80, "hours": 4, "rating": 4.5, "desc": "乘摇橹船穿行芦苇荡"},
        {"name": "河坊街", "tags": ["美食", "逛街", "古风"], "ticket": 0, "hours": 2, "rating": 4.2, "desc": "南宋御街，定胜糕与龙井茶"},
        {"name": "九溪烟树", "tags": ["自然", "徒步", "免费"], "ticket": 0, "hours": 3, "rating": 4.6, "desc": "茶园溪流步道，秋季红叶最佳"},
    ],
    "重庆": [
        {"name": "洪崖洞", "tags": ["夜景", "地标", "美食"], "ticket": 0, "hours": 2, "rating": 4.6, "desc": "吊脚楼夜景，千厮门大桥机位"},
        {"name": "长江索道", "tags": ["地标", "体验"], "ticket": 30, "hours": 1, "rating": 4.4, "desc": "空中过江体验，建议傍晚乘坐"},
        {"name": "磁器口古镇", "tags": ["古镇", "美食", "逛街"], "ticket": 0, "hours": 3, "rating": 4.2, "desc": "陈麻花与毛血旺发源地之一"},
        {"name": "李子坝轻轨站", "tags": ["地标", "打卡", "免费"], "ticket": 0, "hours": 1, "rating": 4.3, "desc": "轻轨穿楼奇观，观景台拍照"},
        {"name": "武隆天生三桥", "tags": ["自然", "户外", "地质"], "ticket": 125, "hours": 5, "rating": 4.7, "desc": "喀斯特天坑，《满城尽带黄金甲》取景地"},
        {"name": "解放碑", "tags": ["地标", "逛街", "美食"], "ticket": 0, "hours": 2, "rating": 4.4, "desc": "商业中心，八一好吃街在旁"},
    ],
    "厦门": [
        {"name": "鼓浪屿", "tags": ["海岛", "文艺", "地标"], "ticket": 35, "hours": 6, "rating": 4.6, "desc": "轮渡上岛，万国建筑与钢琴博物馆"},
        {"name": "厦门大学", "tags": ["校园", "文艺", "免费"], "ticket": 0, "hours": 2, "rating": 4.5, "desc": "芙蓉隧道涂鸦，需预约入校"},
        {"name": "环岛路", "tags": ["海滨", "骑行", "免费"], "ticket": 0, "hours": 3, "rating": 4.6, "desc": "租自行车沿海骑行，白城沙滩"},
        {"name": "曾厝垵", "tags": ["美食", "文艺", "夜市"], "ticket": 0, "hours": 2, "rating": 4.2, "desc": "渔村改造的文创小吃村"},
        {"name": "南普陀寺", "tags": ["佛教", "文化", "免费"], "ticket": 0, "hours": 2, "rating": 4.4, "desc": "闽南名刹，素饼有名"},
    ],
    "三亚": [
        {"name": "亚龙湾", "tags": ["海滨", "度假", "沙滩"], "ticket": 0, "hours": 5, "rating": 4.7, "desc": "水质最好的湾区，适合浮潜"},
        {"name": "蜈支洲岛", "tags": ["海岛", "潜水", "水上项目"], "ticket": 144, "hours": 6, "rating": 4.6, "desc": "潜水胜地，环岛电瓶车"},
        {"name": "天涯海角", "tags": ["地标", "海滨"], "ticket": 68, "hours": 3, "rating": 4.2, "desc": "标志性石刻打卡"},
        {"name": "南山文化旅游区", "tags": ["佛教", "文化", "海景"], "ticket": 108, "hours": 4, "rating": 4.5, "desc": "108米海上观音像"},
        {"name": "椰梦长廊", "tags": ["海滨", "日落", "免费"], "ticket": 0, "hours": 2, "rating": 4.4, "desc": "三亚湾日落最佳观赏带"},
    ],
    "青岛": [
        {"name": "栈桥", "tags": ["地标", "海滨", "免费"], "ticket": 0, "hours": 1, "rating": 4.4, "desc": "百年码头，冬季有海鸥"},
        {"name": "八大关", "tags": ["建筑", "文艺", "免费"], "ticket": 0, "hours": 3, "rating": 4.6, "desc": "万国别墅区，秋季银杏大道"},
        {"name": "崂山", "tags": ["自然", "登山", "道教"], "ticket": 90, "hours": 6, "rating": 4.6, "desc": "海上第一名山，太清宫线经典"},
        {"name": "青岛啤酒博物馆", "tags": ["博物馆", "美食", "体验"], "ticket": 60, "hours": 2, "rating": 4.5, "desc": "含原浆啤酒品鉴"},
        {"name": "小麦岛公园", "tags": ["海滨", "日落", "免费"], "ticket": 0, "hours": 2, "rating": 4.5, "desc": "网红草坪与日落机位"},
    ],
    "昆明": [
        {"name": "石林风景区", "tags": ["地质", "自然", "地标"], "ticket": 130, "hours": 4, "rating": 4.6, "desc": "喀斯特剑状石柱群"},
        {"name": "滇池海埂大坝", "tags": ["湖景", "海鸥", "免费"], "ticket": 0, "hours": 2, "rating": 4.5, "desc": "11月-3月红嘴鸥越冬地"},
        {"name": "翠湖公园", "tags": ["休闲", "湖景", "免费"], "ticket": 0, "hours": 2, "rating": 4.4, "desc": "市中心绿肺，周边咖啡馆多"},
        {"name": "云南民族村", "tags": ["民族", "文化", "表演"], "ticket": 90, "hours": 4, "rating": 4.3, "desc": "25个少数民族村寨展示"},
    ],
    "东京": [
        {"name": "浅草寺", "tags": ["文化", "寺庙", "地标"], "ticket": 0, "hours": 2, "rating": 4.6, "desc": "雷门灯笼，仲见世商店街买伴手礼"},
        {"name": "东京塔", "tags": ["地标", "夜景", "观景"], "ticket": 60, "hours": 2, "rating": 4.4, "desc": "主展望台俯瞰东京湾"},
        {"name": "明治神宫", "tags": ["文化", "神社", "森林"], "ticket": 0, "hours": 2, "rating": 4.5, "desc": "市中心巨大森林鸟居"},
        {"name": "涩谷十字路口", "tags": ["地标", "逛街", "夜景"], "ticket": 0, "hours": 1, "rating": 4.5, "desc": "世界最繁忙路口，忠犬八公像"},
        {"name": "筑地场外市场", "tags": ["美食", "海鲜", "市场"], "ticket": 0, "hours": 2, "rating": 4.4, "desc": "寿司早餐，玉子烧名店排队"},
    ],
    "曼谷": [
        {"name": "大皇宫", "tags": ["文化", "地标", "建筑"], "ticket": 100, "hours": 3, "rating": 4.6, "desc": "需着长裤长裙，玉佛寺在宫内"},
        {"name": "郑王庙", "tags": ["文化", "寺庙", "河畔"], "ticket": 20, "hours": 2, "rating": 4.5, "desc": "黎明寺日落机位，可拍泰服写真"},
        {"name": "乍都乍周末市场", "tags": ["市集", "逛街", "美食"], "ticket": 0, "hours": 4, "rating": 4.5, "desc": "仅周末全开，1.5万个摊位"},
        {"name": "湄南河游船", "tags": ["夜景", "游船", "体验"], "ticket": 60, "hours": 2, "rating": 4.3, "desc": "晚餐游船看两岸寺庙夜景"},
    ],
    "苏州": [
        {"name": "拙政园", "tags": ["园林", "文化", "地标"], "ticket": 80, "hours": 3, "rating": 4.8, "desc": "江南园林之首，旺季需提前预约"},
        {"name": "留园", "tags": ["园林", "文化"], "ticket": 55, "hours": 2, "rating": 4.7, "desc": "建筑空间艺术代表，游客比拙政园少"},
        {"name": "平江路", "tags": ["古街", "美食", "文艺"], "ticket": 0, "hours": 2, "rating": 4.6, "desc": "水巷古街，评弹茶馆与苏式面点"},
        {"name": "苏州博物馆", "tags": ["博物馆", "建筑", "免费"], "ticket": 0, "hours": 2, "rating": 4.8, "desc": "贝聿铭设计，需提前预约"},
        {"name": "虎丘", "tags": ["历史", "地标"], "ticket": 70, "hours": 3, "rating": 4.5, "desc": "吴中第一名胜，斜塔与剑池"},
        {"name": "周庄古镇", "tags": ["古镇", "水乡", "夜景"], "ticket": 100, "hours": 5, "rating": 4.4, "desc": "中国第一水乡，双桥与夜游船"},
    ],
    "南京": [
        {"name": "中山陵", "tags": ["历史", "地标", "免费"], "ticket": 0, "hours": 3, "rating": 4.8, "desc": "392级台阶，需提前预约"},
        {"name": "夫子庙秦淮河", "tags": ["夜景", "美食", "古街"], "ticket": 0, "hours": 3, "rating": 4.5, "desc": "夜游画舫，鸭血粉丝与盐水鸭"},
        {"name": "南京博物院", "tags": ["博物馆", "文化", "免费"], "ticket": 0, "hours": 4, "rating": 4.8, "desc": "民国馆沉浸式街区，需预约"},
        {"name": "明孝陵", "tags": ["历史", "世界遗产"], "ticket": 70, "hours": 3, "rating": 4.6, "desc": "朱元璋陵寝，石象路秋色最佳"},
        {"name": "先锋书店", "tags": ["文艺", "书店", "免费"], "ticket": 0, "hours": 1, "rating": 4.5, "desc": "地下停车场改造的城市文化地标"},
        {"name": "总统府", "tags": ["历史", "建筑"], "ticket": 35, "hours": 3, "rating": 4.5, "desc": "600年近代史缩影"},
    ],
    "广州": [
        {"name": "广州塔", "tags": ["地标", "夜景", "观景"], "ticket": 150, "hours": 2, "rating": 4.6, "desc": "小蛮腰夜景，可先预约登塔时段"},
        {"name": "陈家祠", "tags": ["文化", "建筑"], "ticket": 10, "hours": 2, "rating": 4.6, "desc": "岭南建筑装饰艺术集大成"},
        {"name": "沙面岛", "tags": ["建筑", "文艺", "免费"], "ticket": 0, "hours": 2, "rating": 4.5, "desc": "欧陆风情建筑群，适合散步拍照"},
        {"name": "广州酒家", "tags": ["美食", "早茶"], "ticket": 0, "hours": 1, "rating": 4.5, "desc": "老字号早茶，虾饺与肠粉"},
        {"name": "越秀公园", "tags": ["公园", "免费", "休闲"], "ticket": 0, "hours": 2, "rating": 4.4, "desc": "五羊石像与镇海楼"},
        {"name": "永庆坊", "tags": ["老街", "文创", "美食"], "ticket": 0, "hours": 2, "rating": 4.3, "desc": "西关骑楼微改造街区，粤剧馆在旁"},
    ],
}

# ===================== 气候带（月度气温区间） =====================
# 每月 (低温, 高温)，用于生成确定性的 pseudo forecast
CLIMATE = {
    "北京": [(-8, 2), (-5, 5), (2, 13), (9, 21), (15, 28), (20, 32), (22, 33), (21, 32), (15, 27), (8, 20), (0, 10), (-6, 3)],
    "上海": [(2, 9), (3, 11), (7, 15), (12, 21), (17, 26), (22, 29), (26, 33), (26, 33), (22, 29), (16, 24), (10, 18), (3, 11)],
    "成都": [(3, 10), (5, 13), (9, 18), (14, 24), (18, 28), (21, 30), (23, 32), (23, 32), (19, 27), (14, 22), (9, 17), (4, 12)],
    "西安": [(-4, 6), (-1, 10), (5, 17), (11, 24), (16, 29), (21, 33), (23, 34), (22, 33), (17, 27), (10, 21), (3, 13), (-3, 7)],
    "杭州": [(1, 9), (3, 11), (7, 16), (13, 23), (18, 28), (22, 30), (26, 34), (25, 34), (21, 29), (15, 24), (9, 18), (2, 11)],
    "重庆": [(6, 11), (8, 14), (12, 19), (17, 25), (20, 29), (23, 31), (26, 34), (26, 34), (22, 29), (17, 23), (12, 18), (7, 12)],
    "厦门": [(11, 18), (11, 19), (14, 22), (18, 26), (22, 30), (25, 32), (26, 33), (26, 33), (24, 31), (20, 28), (16, 24), (12, 19)],
    "三亚": [(18, 26), (19, 27), (22, 29), (24, 31), (26, 32), (27, 33), (27, 33), (26, 33), (25, 32), (23, 31), (20, 29), (18, 27)],
    "青岛": [(-3, 3), (-1, 5), (3, 10), (9, 17), (14, 23), (19, 26), (23, 29), (23, 29), (19, 26), (13, 20), (6, 13), (-1, 6)],
    "昆明": [(2, 16), (4, 18), (8, 22), (11, 25), (14, 26), (17, 26), (17, 25), (16, 25), (15, 24), (11, 21), (7, 18), (3, 16)],
    "东京": [(1, 10), (2, 11), (5, 15), (10, 20), (15, 24), (19, 27), (23, 31), (24, 32), (21, 28), (15, 22), (9, 17), (3, 12)],
    "曼谷": [(22, 32), (24, 33), (26, 34), (27, 35), (26, 34), (26, 33), (25, 33), (25, 33), (25, 32), (24, 32), (23, 31), (21, 31)],
    "苏州": [(1, 8), (2, 10), (6, 15), (12, 22), (17, 27), (21, 29), (25, 33), (25, 32), (21, 28), (15, 23), (9, 17), (2, 10)],
    "南京": [(-1, 8), (1, 10), (5, 15), (11, 22), (17, 27), (21, 30), (25, 33), (24, 32), (20, 28), (13, 23), (6, 16), (0, 9)],
    "广州": [(10, 18), (12, 19), (15, 22), (20, 27), (24, 31), (25, 32), (26, 34), (26, 33), (25, 32), (21, 29), (16, 25), (11, 20)],
}
SEASON_CONDITIONS = {
    (12, 1, 2): ["晴", "多云", "阴"],
    (3, 4, 5): ["晴", "多云", "阵雨"],
    (6, 7, 8): ["雷阵雨", "多云", "晴"],
    (9, 10, 11): ["晴", "多云", "小雨"],
}

# ===================== 汇率（离线快照） =====================
EXCHANGE_RATES = {
    "CNY": {"rate": 1.0, "name": "人民币"},
    "JPY": {"rate": 0.048, "name": "日元"},
    "USD": {"rate": 7.10, "name": "美元"},
    "EUR": {"rate": 7.80, "name": "欧元"},
    "THB": {"rate": 0.19, "name": "泰铢"},
    "KRW": {"rate": 0.0052, "name": "韩元"},
    "HKD": {"rate": 0.91, "name": "港币"},
    "SGD": {"rate": 5.30, "name": "新加坡元"},
}

# ===================== 城市交通 =====================
TRANSPORT = {
    "北京": {"airport": "首都机场/大兴机场，机场线地铁直达市区", "metro": "地铁覆盖广，日票20元", "tips": "景点多地铁可达，高峰避免打车"},
    "上海": {"airport": "浦东机场（磁悬浮+地铁2号线）/虹桥枢纽", "metro": "19条线路，一日票18元", "tips": "迪士尼乘11号线直达"},
    "成都": {"airport": "双流/天府机场，地铁18/19号线", "metro": "覆盖主城区", "tips": "大熊猫基地地铁3号线熊猫大道站下车转接驳车"},
    "西安": {"airport": "咸阳机场，地铁14号线", "metro": "6条线路覆盖主要景点", "tips": "兵马俑在临潼，火车站乘游5路或打车约1小时"},
    "杭州": {"airport": "萧山机场，地铁1/7号线", "metro": "覆盖西湖周边", "tips": "西湖周边骑行比打车快"},
    "重庆": {"airport": "江北机场，地铁10号线", "metro": "轻轨穿楼是特色", "tips": "地形复杂导航易失灵，多问路人"},
    "厦门": {"airport": "高崎机场在岛内，打车到市区约30元", "metro": "地铁1号线海景段", "tips": "去鼓浪屿在邮轮中心码头乘轮渡，提前网上购票"},
    "三亚": {"airport": "凤凰机场，距市区约15公里", "metro": "无地铁，公交+打车", "tips": "各湾区距离远，建议租车"},
    "青岛": {"airport": "胶东机场，地铁8号线", "metro": "覆盖主要景点", "tips": "老城区坡多，穿舒适鞋"},
    "昆明": {"airport": "长水机场，地铁6号线", "metro": "4条线路", "tips": "去石林在东部客运站乘大巴约1.5小时"},
    "东京": {"airport": "成田（NEX快线）/羽田（单轨电车）", "metro": "JR山手线+地铁网，Suica卡必备", "tips": "打车极贵，全程轨道交通"},
    "曼谷": {"airport": "素万那普（机场快线）/廊曼", "metro": "BTS天铁+MRT地铁", "tips": "拥堵严重，优先BTS；突突车先谈价"},
    "苏州": {"airport": "无机场，经上海虹桥/无锡硕放转高铁约30-60分钟", "metro": "地铁1-5号线覆盖古城与园区", "tips": "古城内步行为主，园林间打车约15元"},
    "南京": {"airport": "禄口机场，地铁S1号线", "metro": "地铁网覆盖主要景点，景点集中", "tips": "中山陵景区内乘观光车，钟山各景点相距远"},
    "广州": {"airport": "白云机场，地铁3号线北延段", "metro": "地铁网密集，羊城通/乘车码通用", "tips": "夏季湿热，正午安排室内；早茶要赶在11点前"},
}

# ===================== 日均食宿参考（元/人/天） =====================
DAILY_COST = {
    "北京": {"hotel": 350, "food": 150}, "上海": {"hotel": 400, "food": 160},
    "成都": {"hotel": 260, "food": 120}, "西安": {"hotel": 240, "food": 110},
    "杭州": {"hotel": 320, "food": 140}, "重庆": {"hotel": 250, "food": 110},
    "厦门": {"hotel": 300, "food": 130}, "三亚": {"hotel": 450, "food": 160},
    "青岛": {"hotel": 280, "food": 130}, "昆明": {"hotel": 240, "food": 100},
    "东京": {"hotel": 600, "food": 300}, "曼谷": {"hotel": 280, "food": 120},
    "苏州": {"hotel": 300, "food": 130}, "南京": {"hotel": 280, "food": 130},
    "广州": {"hotel": 320, "food": 150},
}
LEVEL_FACTOR = {"经济": 0.7, "舒适": 1.0, "轻奢": 1.5}

# ===================== 工具规格（写进 Prompt） =====================
TOOL_SPEC_TEXT = """可用工具（每次调用一个，严格输出 JSON）：
1. get_weather(city) — 查询城市未来天气与气温区间，决定穿衣与室内外安排。
2. search_attractions(city, keyword?) — 检索城市景点库，返回门票/时长/评分/标签。
3. get_daily_cost(city, level?) — 查询食宿日均参考价（level∈经济/舒适/轻奢）。
4. get_transport(city) — 查询机场/地铁/出行提示。
5. get_exchange_rate(currency) — 查询外币兑人民币离线汇率（JPY/USD/EUR/THB/KRW/HKD/SGD）。
"""


def _norm_city(city):
    if not city:
        return ""
    city = str(city).strip().replace("市", "").replace("县", "")
    for known in list(ATTRACTIONS) + list(CLIMATE):
        if known in city or city in known:
            return known
    return city


def _season_of(month):
    for months, conds in SEASON_CONDITIONS.items():
        if month in months:
            return conds
    return ["多云"]


def tool_get_weather(city, days=5):
    """按月份气候带 + 日期哈希生成稳定的伪预报。"""
    city = _norm_city(city)
    if city not in CLIMATE:
        return {"ok": False, "error": f"暂无「{city}」的天气数据，可按该季节常识安排"}
    days = max(1, min(int(days or 5), 7))
    table = CLIMATE[city]
    today = datetime.now().date()
    forecast = []
    for i in range(days):
        d = today + timedelta(days=i)
        low, high = table[d.month - 1]
        seed = int(hashlib.sha1(f"{city}{d.isoformat()}".encode()).hexdigest(), 16)
        conds = _season_of(d.month)
        cond = conds[seed % len(conds)]
        jitter = seed % 5 - 2  # -2..+2 度的确定性抖动
        forecast.append({
            "date": d.isoformat(), "weekday": "一二三四五六日"[d.weekday()],
            "condition": cond, "temp_low": low + jitter, "temp_high": high + jitter,
        })
    return {"ok": True, "city": city, "forecast": forecast,
            "note": "按历史气候带生成的参考预报，出行前请以实时预报为准"}


def tool_search_attractions(city, keyword=""):
    city = _norm_city(city)
    spots = ATTRACTIONS.get(city)
    if not spots:
        return {"ok": False, "error": f"景点库暂无「{city}」，请基于通用旅行知识规划"}
    if keyword:
        kw = str(keyword).strip()
        hit = [s for s in spots if kw in s["name"] or any(kw in t for t in s["tags"])]
        if hit:
            spots = hit
    return {"ok": True, "city": city, "count": len(spots), "attractions": spots}


def tool_get_daily_cost(city, level="舒适"):
    city = _norm_city(city)
    base = DAILY_COST.get(city)
    if not base:
        return {"ok": False, "error": f"暂无「{city}」的消费参考，请按同类城市估计"}
    factor = LEVEL_FACTOR.get(level, 1.0)
    return {
        "ok": True, "city": city, "level": level,
        "hotel_per_person": round(base["hotel"] * factor),
        "food_per_person": round(base["food"] * factor),
        "note": "人均/天参考价（离线快照），住宿为标间单人分摊",
    }


def tool_get_transport(city):
    city = _norm_city(city)
    info = TRANSPORT.get(city)
    if not info:
        return {"ok": False, "error": f"暂无「{city}」的交通指南"}
    return {"ok": True, "city": city, **info}


def tool_get_exchange_rate(currency):
    cur = str(currency or "").upper().strip()
    alias = {"日元": "JPY", "美元": "USD", "欧元": "EUR", "泰铢": "THB",
             "韩元": "KRW", "港币": "HKD", "新元": "SGD", "人民币": "CNY"}
    cur = alias.get(cur, cur)
    item = EXCHANGE_RATES.get(cur)
    if not item:
        return {"ok": False, "error": f"不支持币种「{currency}」，支持：{','.join(EXCHANGE_RATES)}"}
    return {"ok": True, "currency": cur, "name": item["name"],
            "to_cny": item["rate"], "note": "离线快照汇率，实际以银行牌价为准"}


TOOL_HANDLERS = {
    "get_weather": tool_get_weather,
    "search_attractions": tool_search_attractions,
    "get_daily_cost": tool_get_daily_cost,
    "get_transport": tool_get_transport,
    "get_exchange_rate": tool_get_exchange_rate,
}


def execute_tool(name, args):
    """Agent 工具分发：白名单 + 参数容错，永不抛异常。"""
    handler = TOOL_HANDLERS.get(name)
    if not handler:
        return {"ok": False, "error": f"未知工具「{name}」，可用：{','.join(TOOL_HANDLERS)}"}
    try:
        return handler(**{k: v for k, v in (args or {}).items()})
    except TypeError as exc:
        return {"ok": False, "error": f"工具参数有误：{exc}"}
    except Exception as exc:
        return {"ok": False, "error": f"工具执行失败：{exc}"}


def list_tools():
    return [
        {"name": "get_weather", "args": {"city": "城市名"}, "desc": "未来天气参考预报"},
        {"name": "search_attractions", "args": {"city": "城市名", "keyword": "可选关键词"}, "desc": "景点库检索（门票/时长/评分）"},
        {"name": "get_daily_cost", "args": {"city": "城市名", "level": "经济/舒适/轻奢"}, "desc": "食宿日均参考价"},
        {"name": "get_transport", "args": {"city": "城市名"}, "desc": "机场/地铁/出行提示"},
        {"name": "get_exchange_rate", "args": {"currency": "币种"}, "desc": "外币兑人民币离线汇率"},
    ]


def compute_budget(itinerary, travelers=1, budget_cny=None):
    """后端确定性预算核算：对行程 JSON 逐项求和，不让模型做算术。"""
    by_type = {}
    total = 0
    for day in (itinerary or {}).get("days", []):
        for item in day.get("items", []):
            cost = item.get("cost_cny") or 0
            try:
                cost = max(0, int(cost))
            except (TypeError, ValueError):
                cost = 0
            t = item.get("type") or "其他"
            by_type[t] = by_type.get(t, 0) + cost
            total += cost
    days = max(1, len((itinerary or {}).get("days", [])))
    travelers = max(1, int(travelers or 1))
    result = {
        "per_person_total": total,
        "group_total": total * travelers,
        "travelers": travelers,
        "days": days,
        "per_day_avg": round(total / days),
        "by_type": by_type,
    }
    if budget_cny:
        try:
            budget = int(budget_cny)
            result["budget_cny"] = budget
            result["diff"] = budget - total
            result["status"] = "within" if total <= budget else "over"
        except (TypeError, ValueError):
            result["status"] = "unknown"
    else:
        result["status"] = "unknown"
    return result
