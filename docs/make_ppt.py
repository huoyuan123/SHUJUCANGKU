# -*- coding: utf-8 -*-
"""生成答辩 PPT（16:9），数值实时读取数据库与审计文件。"""
from __future__ import annotations

import json
from pathlib import Path

import pyodbc
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "docs" / "images"
OUT = ROOT / "docs" / "淘宝用户行为离线数据仓库_答辩.pptx"
CONN = ("DRIVER={ODBC Driver 17 for SQL Server};SERVER=localhost;DATABASE=taobao_dw;"
        "Trusted_Connection=yes;TrustServerCertificate=yes;")

NAVY = RGBColor(0x0e, 0x1a, 0x2b)
NAVY2 = RGBColor(0x16, 0x26, 0x3c)
CYAN = RGBColor(0x16, 0xc5, 0xd8)
BLUE = RGBColor(0x3b, 0x82, 0xf6)
VIOLET = RGBColor(0x7c, 0x6c, 0xf6)
ORANGE = RGBColor(0xf5, 0x9e, 0x0b)
GREEN = RGBColor(0x10, 0xb9, 0x81)
INK = RGBColor(0x0f, 0x1b, 0x2d)
MUTED = RGBColor(0x6b, 0x7a, 0x90)
LIGHT = RGBColor(0xf3, 0xf6, 0xfb)
WHITE = RGBColor(0xff, 0xff, 0xff)

FONT = "Microsoft YaHei"


def load_json(*paths):
    for path in paths:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    return None


DATA = ROOT / "dashboard" / "data"
PROFILE = load_json(ROOT / "data" / "data_profile.json", ROOT / "docs" / "verification" / "data_profile.json") or {}
META = load_json(DATA / "meta.json") or {}
PROJECT = load_json(ROOT / "project.json") or {}
LAYERS = load_json(DATA / "layer_counts.json") or []
USERS = META.get("unique_users") or PROFILE.get("unique_users", 0)
ROWS = META.get("rows_kept") or PROFILE.get("rows_kept", 0)
ITEMS = META.get("unique_items") or PROFILE.get("unique_items", 0)
CATS = META.get("unique_categories") or PROFILE.get("unique_categories", 0)
FACT = next((row["rows"] for row in LAYERS if row.get("table") == "dwd.fact_user_behavior"), 0)
FUNNEL = [(r["step_name"], r["user_cnt"], r["conv_from_first"])
          for r in (load_json(DATA / "funnel_overall.json") or [])]
_rep = (load_json(DATA / "repurchase_summary.json") or [{}])[0]
REP = (_rep.get("buyer_uv", 0), _rep.get("repurchase_uv", 0),
       _rep.get("repurchase_rate", 0), _rep.get("avg_buy_cnt_per_buyer", 0))
_ret = load_json(DATA / "retention.json") or []
_ret_active = sum(r["active_uv"] for r in _ret)
RET = (sum(r["next_day_active_uv"] for r in _ret) / _ret_active) if _ret_active else 0
_ov = load_json(DATA / "overview.json") or []
_top = max(_ov, key=lambda r: r["pv_cnt"]) if _ov else {}
TOPDAY = (_top.get("dt"), _top.get("pv_cnt", 0), _top.get("buyer_rate", 0))
_hr = load_json(DATA / "hour_trend.json") or []
_h = max(_hr, key=lambda r: r["pv_cnt"]) if _hr else {}
HOUR = (_h.get("hour_key", 0), _h.get("pv_cnt", 0))
QSEG = [(r["segment_name"], r["user_cnt"]) for r in (load_json(DATA / "user_segment.json") or [])]

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]


def fmt(n):
    try:
        return f"{int(n):,}"
    except Exception:
        return "-"


def pct(v, d=1):
    try:
        return f"{float(v) * 100:.{d}f}%"
    except Exception:
        return "-"


def box(slide, x, y, w, h, color, radius=None):
    from pptx.enum.shapes import MSO_SHAPE
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = color
    sh.line.fill.background()
    if radius:
        try:
            sh.adjustments[0] = radius
        except Exception:
            pass
    return sh


def text(slide, x, y, w, h, s, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, font=FONT, spacing=1.15):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    lines = s.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.name = font
        r.font.color.rgb = color
    return tb


def bullets(slide, x, y, w, h, items, size=16, color=INK, gap=8):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        p.line_spacing = 1.25
        head = item[0] if isinstance(item, tuple) else None
        body = item[1] if isinstance(item, tuple) else item
        if head:
            r0 = p.add_run()
            r0.text = "▌ " + head + "  "
            r0.font.size = Pt(size)
            r0.font.bold = True
            r0.font.name = FONT
            r0.font.color.rgb = CYAN
        r = p.add_run()
        r.text = body
        r.font.size = Pt(size)
        r.font.name = FONT
        r.font.color.rgb = color
    return tb


def header(slide, kicker, title, idx=None):
    box(slide, 0, 0, 13.333, 0.14, CYAN)
    text(slide, 0.7, 0.35, 10, 0.3, kicker, 11, CYAN, True)
    text(slide, 0.7, 0.62, 11.5, 0.6, title, 28, INK, True)
    if idx is not None:
        text(slide, 12.0, 7.05, 1.0, 0.3, f"{idx:02d}", 11, MUTED, False, PP_ALIGN.RIGHT)


def new_slide():
    return prs.slides.add_slide(BLANK)


def metric_card(slide, x, y, w, h, kicker, value, sub="", color=CYAN, vsize=26):
    box(slide, x, y, w, h, LIGHT, radius=0.08)
    box(slide, x, y, 0.06, h, color)
    text(slide, x + 0.25, y + 0.18, w - 0.4, 0.28, kicker, 11, MUTED)
    text(slide, x + 0.25, y + 0.5, w - 0.4, 0.55, value, vsize, color, True)
    if sub:
        text(slide, x + 0.25, y + h - 0.4, w - 0.4, 0.3, sub, 10, MUTED)


# ================= 1 封面 =================
s = new_slide()
box(s, 0, 0, 13.333, 7.5, NAVY)
box(s, 0, 0, 0.22, 7.5, CYAN)
text(s, 0.9, 1.5, 11.5, 0.4, "OFFLINE DATA WAREHOUSE · ODS-DWD-DWS-ADS", 13, CYAN, True)
text(s, 0.9, 2.05, 11.5, 1.7, "淘宝用户行为数仓系统\n的设计与实现", 44, WHITE, True, spacing=1.1)
text(s, 0.9, 4.15, 11, 0.4, "基于 Kimball 维度建模与分层数仓架构", 18, RGBColor(0xb8, 0xcb, 0xe0))
line = box(s, 0.9, 4.95, 4.0, 0.04, CYAN)
_members = " · ".join(m.get("name", "") for m in PROJECT.get("members", [])) or "A · B · C · D"
text(s, 0.9, 5.25, 11, 1.2,
     f"小组成员：{_members}\n"
     f"数据规模：{fmt(ROWS)} 条真实行为 · {fmt(USERS)} 名用户 · {fmt(ITEMS)} 个商品",
     13, RGBColor(0x9f, 0xb3, 0xc9), spacing=1.4)

# ================= 2 背景与目标 =================
s = new_slide()
header(s, "01 / 项目背景", "从行为日志到决策指标", 2)
bullets(s, 0.8, 1.55, 5.9, 4.8, [
    ("业务痛点", "淘宝行为日志亿级规模、字段单一、维度分散，直接分析口径混乱、重复计算、性能差。"),
    ("建设目标", "构建离线 T+1 数仓，把原始日志加工为统一口径的主题宽表与 KPI。"),
    ("技术路线", "Python 抽取装载 + SQL Server 2019 存储计算 + ECharts 可视化。"),
    ("建模方法", "Kimball 维度建模：总线矩阵、星型模型、一致性维度。"),
    ("分层架构", "ODS 贴源 → DWD 明细 → DWS 汇总 → ADS 应用。"),
], 15)
metric_card(s, 7.0, 1.6, 2.7, 1.35, "有效行为记录", fmt(ROWS), "经字段与类型校验", CYAN)
metric_card(s, 9.9, 1.6, 2.7, 1.35, "活跃用户", fmt(USERS), "行为画像覆盖", BLUE)
metric_card(s, 7.0, 3.15, 2.7, 1.35, "商品 / 类目", f"{ITEMS/10000:.1f}万 / {fmt(CATS)}", "真实脱敏 ID", VIOLET, 21)
metric_card(s, 9.9, 3.15, 2.7, 1.35, "时间跨度", "31 天", "2014-11-18 ~ 12-18", ORANGE)
metric_card(s, 7.0, 4.7, 5.6, 1.35, "DWD 事实表（小时粒度合并）", fmt(FACT), "behavior_cnt 保留原始记录次数", GREEN)

# ================= 3 面向主题的分析 =================
s = new_slide()
header(s, "02 / 需求分析", "面向主题的分析：四大主题域", 3)
themes = [
    ("用户主题", "留存 / 复购\n用户行为分层 / 买家层级\n活跃天数分布", CYAN),
    ("商品主题", "商品 / 类目 TopN\n类目 KPI 与下钻\n加购未购召回", BLUE),
    ("流量主题", "PV / UV / 人均 PV\n行为构成\n24h / 星期节律", VIOLET),
    ("转化主题", "浏览→收藏及更深→加购及更深→购买\n环节转化率\n整体转化率", ORANGE),
]
x = 0.75
for name, desc, color in themes:
    box(s, x, 1.7, 2.85, 3.0, LIGHT, radius=0.06)
    box(s, x, 1.7, 2.85, 0.1, color)
    text(s, x + 0.22, 1.98, 2.4, 0.4, name, 17, INK, True)
    text(s, x + 0.22, 2.55, 2.5, 1.5, desc, 12.5, MUTED, spacing=1.45)
    x += 3.09
text(s, 0.8, 4.95, 11.8, 0.5,
     "公共一致性维度（跨主题复用）：dim_date · dim_hour · dim_behavior · dim_user · dim_item · dim_category",
     13, INK, True)
text(s, 0.8, 5.45, 11.8, 0.9,
     "跨主题分析：流量×转化（时段转化率）、商品×转化（高流量低转化类目）、用户×商品（各分层偏好类目）；\n"
     "非功能需求：数据准确、ETL 可重复、百万级查询秒级响应、分层可维护、主题可扩展。",
     12.5, MUTED, spacing=1.35)

# ================= 4 总线矩阵 =================
s = new_slide()
header(s, "03 / 概念设计", "总线矩阵：业务过程 × 一致性维度", 4)
if (IMAGES / "bus_matrix.png").exists():
    s.shapes.add_picture(str(IMAGES / "bus_matrix.png"), Inches(0.9), Inches(1.45), width=Inches(7.2))
bullets(s, 7.9, 1.5, 5.0, 5.0, [
    ("业务过程", "浏览 / 收藏 / 加购 / 购买四类事件；共享粒度与维度，合并为一张事务事实表 dwd.fact_user_behavior，由 dim_behavior 区分。"),
    ("一致性维度", "dim_date / dim_hour / dim_behavior / dim_user / dim_item / dim_category 跨主题复用，保证口径一致。"),
    ("主题域", "分析需求按用户 / 商品 / 流量 / 转化四个主题域映射到 DWS / ADS 支撑表。"),
    ("可扩展", "新增主题只需复用已有维度，不改动既有分层。"),
], 13)

# ================= 5 星型模型 =================
s = new_slide()
header(s, "03 / 概念设计", "DWD 星型模型：1 事实 + 6 维度", 5)
if (IMAGES / "star_schema.png").exists():
    s.shapes.add_picture(str(IMAGES / "star_schema.png"), Inches(0.6), Inches(1.35), width=Inches(7.6))
bullets(s, 8.55, 1.5, 4.35, 5.2, [
    ("四步法", "业务过程→粒度→维度→事实；粒度：用户×商品×类目×行为×时刻。"),
    ("事实表类型", "事务事实表；度量 behavior_cnt 可加（UV、比率等不可加指标在 DWS/ADS 按目标粒度重算）。"),
    ("退化属性", "event_ts、event_time、dt；user_id / item_id / category_id 等是维度外键，不是退化维度。"),
    ("小时合并", "同一用户/商品/类目/行为/北京时间小时的多条记录合并计数，behavior_cnt 保留次数；不判定为错误重复。"),
    ("维度画像", "用户维含最近活跃/活跃天数/购买次数评分与行为分层；商品/类目维含热门标记；画像属性不是事实度量。"),
], 12.5)

# ================= 6 分层架构 =================
s = new_slide()
header(s, "03 / 概念设计", "ODS-DWD-DWS-ADS 分层架构与星型模型", 6)
if (IMAGES / "architecture.png").exists():
    s.shapes.add_picture(str(IMAGES / "architecture.png"), Inches(0.7), Inches(1.5), width=Inches(11.9))
text(s, 0.8, 5.4, 11.8, 1.5,
     f"ODS 原始落地 {fmt(ROWS)} 行 → DWD 清洗与小时合并 {fmt(FACT)} 行（星型模型落地）→ DWS 12 张主题汇总（派生聚合事实）→ ADS 17 张指标宽表，全部落库 SQL Server。\n"
     "星型模型是建模方法，分层是数据加工架构：星型模型落地在 DWD；DWS/ADS 是其上的派生汇总与应用层，仍沿用一致性维度口径。",
     13, MUTED, spacing=1.3)

# ================= 7 星型模型与分层关系 =================
s = new_slide()
header(s, "03 / 概念设计", "星型模型与 ODS-DWD-DWS-ADS 分层：正交关系", 7)
items = [
    ("ODS 贴源层", "原样保留六字段，含重复与未映射编码；不套用星型模型", RGBColor(0x5b, 0x6b, 0x80)),
    ("DWD 明细层", "星型模型落地层：1 张事务事实表 + 6 张一致性维度表，总线矩阵在此落地", BLUE),
    ("DWS 汇总层", "基于星型的派生聚合事实层：按用户/商品/流量/转化主题域，以一致性维度键组合汇总，不另建维表", VIOLET),
    ("ADS 应用层", "基于星型的应用宽表层：面向看板预计算比率/TopN/分桶，可冗余少量维度属性，口径仍可追溯", ORANGE),
]
y = 1.55
for name, desc, color in items:
    box(s, 0.8, y, 3.0, 0.95, LIGHT, radius=0.06)
    box(s, 0.8, y, 0.09, 0.95, color)
    text(s, 1.02, y + 0.14, 2.7, 0.35, name, 15, INK, True)
    text(s, 4.05, y + 0.1, 8.5, 0.8, desc, 13, MUTED, spacing=1.25)
    y += 1.12
text(s, 0.8, 6.1, 11.9, 0.7,
     "一句话：分层是“流水线”，星型模型是 DWD 节点采用的“建模方法”。星型模型不是第五层；DWS 的聚合表是派生聚合事实，不是维表。",
     14, INK, True)

# ================= 8 ETL =================
s = new_slide()
header(s, "04 / 系统实现", "ETL 主流程：一键编排、可重复执行", 8)
if (IMAGES / "etl_flow.png").exists():
    s.shapes.add_picture(str(IMAGES / "etl_flow.png"), Inches(0.55), Inches(1.55), width=Inches(12.2))
bullets(s, 0.8, 4.85, 12, 1.9, [
    ("清洗规则", "六字段原样落 ODS；DWD 解析时间戳并还原北京时间，校验行为编码与 ID 合法性。"),
    ("装载优化", "BULK INSERT + TABLOCK 批量提交；事实表建立聚集列存储索引。"),
    ("质量保障", "35 项自动校验：输入与剔除对账、小时粒度唯一、六维引用、日期覆盖、分桶边界与留存口径，全部通过。"),
], 13)

# ================= 8 数据规模与 KPI =================
s = new_slide()
header(s, "04 / 系统实现", "数据规模与核心 KPI", 9)
metric_card(s, 0.8, 1.55, 3.9, 1.3, "PV 总次数", "11,550,581", "行为类型 pv", CYAN)
metric_card(s, 4.95, 1.55, 3.9, 1.3, "活跃 / 购买用户", f"{fmt(USERS)} / {fmt(REP[0])}", f"购买率 {pct(REP[0] / USERS if USERS else 0)}", BLUE)
metric_card(s, 9.1, 1.55, 3.5, 1.3, "复购率", pct(REP[2]), f"人均购买 {float(REP[3]):.2f} 次", VIOLET)
metric_card(s, 0.8, 3.05, 3.9, 1.3, "次日留存率（加权）", pct(RET), "次回访用户 / 当日活跃", GREEN)
metric_card(s, 4.95, 3.05, 3.9, 1.3, "浏览→购买转化", pct(FUNNEL[-1][2]) if FUNNEL else "-", "到达口径", ORANGE)
metric_card(s, 9.1, 3.05, 3.5, 1.3, "峰值时段", f"{HOUR[0]} 时", f"PV {fmt(HOUR[1])}", CYAN)
bullets(s, 0.8, 4.7, 12, 2.0, [
    ("转化漏斗", " → ".join(f"{r[0]} {fmt(r[1])}" for r in FUNNEL)),
    ("口径统一", "所有 KPI 由 SQL 计算并写入 ads.kpi_dict，共 12 项指标定义。"),
], 13.5)

# ================= 9 可视化：大盘 =================
s = new_slide()
header(s, "05 / 多维分析", "大盘概览：流量、行为构成与购买率", 10)
if (IMAGES / "shot_dashboard.png").exists():
    s.shapes.add_picture(str(IMAGES / "shot_dashboard.png"), Inches(1.55), Inches(1.3), width=Inches(10.3))
text(s, 0.8, 7.02, 11.9, 0.4,
     f"关键发现：{TOPDAY[0]} 单日 PV {fmt(TOPDAY[1])}、购买率 {pct(TOPDAY[2])}，显著高于平日（双十二大促效应）。",
     11.5, ORANGE, True)

# ================= 10 可视化：漏斗与留存 =================
s = new_slide()
header(s, "05 / 多维分析", "转化漏斗与留存复购", 11)
if (IMAGES / "shot_funnel.png").exists():
    s.shapes.add_picture(str(IMAGES / "shot_funnel.png"), Inches(0.35), Inches(1.35), width=Inches(6.25))
if (IMAGES / "shot_retention.png").exists():
    s.shapes.add_picture(str(IMAGES / "shot_retention.png"), Inches(6.75), Inches(1.35), width=Inches(6.25))
bullets(s, 0.8, 4.95, 11.9, 2.1, [
    ("行为到达", "到达口径逐层嵌套：浏览 → 收藏及更深 → 加购及更深 → 购买（非同商品、非严格时间顺序），整体转化 " + (pct(FUNNEL[-1][2]) if FUNNEL else "-") + "。"),
    ("留存", f"加权次日留存率 {pct(RET)}，用户回访意愿强。"),
    ("复购", f"复购率 {pct(REP[2])}，人均购买 {float(REP[3]):.2f} 次，用户价值集中。"),
], 13)

# ================= 11 可视化：商品与用户 =================
s = new_slide()
header(s, "05 / 多维分析", "商品类目与用户时段", 12)
if (IMAGES / "shot_product.png").exists():
    s.shapes.add_picture(str(IMAGES / "shot_product.png"), Inches(0.35), Inches(1.35), width=Inches(6.25))
if (IMAGES / "shot_user.png").exists():
    s.shapes.add_picture(str(IMAGES / "shot_user.png"), Inches(6.75), Inches(1.35), width=Inches(6.25))
bullets(s, 0.8, 4.95, 11.9, 2.1, [
    ("下钻", "类目柱条点击下钻查看 Top 商品，上卷返回；加购未购商品支持定向召回。"),
    ("时段", f"{HOUR[0]} 时为流量峰值（PV {fmt(HOUR[1])}），营销活动集中于晚间。"),
    ("分层", "按最近活跃、活跃天数、购买次数划分高活跃高频/活跃低频/一般/高频低近期活跃买家与浏览未购，支撑差异化运营。"),
], 13)

# ================= 12 结论 =================
s = new_slide()
header(s, "06 / 结论", "分析结论与运营建议", 13)
bullets(s, 0.8, 1.55, 12, 4.9, [
    ("大促驱动", f"{TOPDAY[0]} 的 PV 与购买率双高，验证大促对流量与转化的双重拉动；建议提前储备库存与投放预算。"),
    ("高峰时段", f"{HOUR[0]} 时为全天流量高峰，营销推送与活动应集中在 20–23 点。"),
    ("转化链路", "从浏览到购买逐层流失，收藏与加购是重点抓手；可对加购未购商品做定向优惠券召回。"),
    ("用户价值", f"购买日志复购率 {pct(REP[2])}，高活跃高频买家贡献主要购买次数；应建立会员体系维护高频用户。"),
    ("商品结构", "头部类目贡献主要流量但转化率分化，需针对“高流量低转化”类目优化详情页与价格。"),
], 15, gap=12)

# ================= 13 总结与展望 =================
s = new_slide()
box(s, 0, 0, 13.333, 7.5, NAVY)
text(s, 0.9, 1.0, 11.5, 0.4, "07 / 总结", 13, CYAN, True)
text(s, 0.9, 1.5, 11.5, 0.7, "完成闭环，持续演进", 32, WHITE, True)
bullets(s, 0.9, 2.6, 5.6, 3.8, [
    ("完整闭环", "需求 → Kimball 四步法/总线矩阵/星型模型 → 物理设计 → ETL → 质检 → 可视化。"),
    ("工程化", "一键编排 run_all.py，幂等可重跑，35 项质检全部通过，13 项回归测试通过。"),
    ("可交付", "SQL、Python、看板、报告、演示材料齐全。"),
], 14, color=RGBColor(0xd7, 0xe2, 0xef))
bullets(s, 6.9, 2.6, 5.6, 3.8, [
    ("增量调度", "接入 Airflow，按 dt 增量加工。"),
    ("存储优化", "事实表按日期分区，降低扫描成本。"),
    ("实时链路", "Flink + Kafka 构建实时漏斗与大屏。"),
], 14, color=RGBColor(0xd7, 0xe2, 0xef))
text(s, 0.9, 6.6, 11, 0.4, "谢谢！欢迎提问。", 16, CYAN, True)

prs.save(str(OUT))
print(f"PPT 已生成: {OUT}（{len(prs.slides)} 页）")
