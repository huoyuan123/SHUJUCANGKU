# -*- coding: utf-8 -*-
"""根据课程模板生成期末大作业报告，指标数值实时读取 SQL Server 与审计文件。"""
from __future__ import annotations

import json
from pathlib import Path

import pyodbc
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
IMAGES = DOCS / "images"
TEMPLATE = ROOT / "期末大作业文档模版.docx"
OUT = DOCS / "淘宝用户行为离线数据仓库_期末大作业.docx"

CONN = ("DRIVER={ODBC Driver 17 for SQL Server};SERVER=localhost;DATABASE=taobao_dw;"
        "Trusted_Connection=yes;TrustServerCertificate=yes;")

PROFILE = {}
PROFILE_PATH = ROOT / "data" / "data_profile.json"
if PROFILE_PATH.exists():
    PROFILE = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
QUALITY = {}
QP = ROOT / "logs" / "quality_report.json"
if QP.exists():
    QUALITY = json.loads(QP.read_text(encoding="utf-8"))


def q(sql: str, default=None):
    try:
        cn = pyodbc.connect(CONN, autocommit=True, timeout=120)
        try:
            cur = cn.execute(sql)
            rows = cur.fetchall()
            return rows
        finally:
            cn.close()
    except Exception:
        return default


def one(sql: str, default=None):
    rows = q(sql)
    if not rows:
        return default
    return rows[0][0]


def num(v) -> str:
    try:
        return f"{int(v):,}"
    except Exception:
        return "-"


def pct(v, d=2) -> str:
    try:
        return f"{float(v) * 100:.{d}f}%"
    except Exception:
        return "-"


def dec(v, d=2) -> str:
    try:
        return f"{float(v):.{d}f}"
    except Exception:
        return "-"


class Inserter:
    def __init__(self, doc: Document, anchor):
        self.doc = doc
        self.anchor = anchor

    def _move(self, el):
        self.anchor._p.addprevious(el)

    def p(self, text="", bold=False, size=None, align=None, color=None, space_after=4):
        para = self.doc.add_paragraph()
        run = para.add_run(text)
        run.bold = bold
        if size:
            run.font.size = Pt(size)
        if color:
            run.font.color.rgb = RGBColor(*color)
        if align == "center":
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == "justify":
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        para.paragraph_format.space_after = Pt(space_after)
        para.paragraph_format.line_spacing = 1.4
        if bold:
            para.paragraph_format.keep_with_next = True
        self._move(para._p)
        return para

    def rich(self, parts, size=None, align="justify"):
        para = self.doc.add_paragraph()
        for text, bold in parts:
            run = para.add_run(text)
            run.bold = bold
            if size:
                run.font.size = Pt(size)
        if align == "justify":
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        para.paragraph_format.space_after = Pt(4)
        para.paragraph_format.line_spacing = 1.4
        self._move(para._p)
        return para

    def bullet(self, text, bold_prefix=""):
        para = self.doc.add_paragraph()
        run = para.add_run("• " + text if not bold_prefix else "")
        if bold_prefix:
            r1 = para.add_run("• " + bold_prefix)
            r1.bold = True
            para.add_run(text)
        para.paragraph_format.left_indent = Pt(12)
        para.paragraph_format.space_after = Pt(2)
        para.paragraph_format.line_spacing = 1.35
        self._move(para._p)

    def image(self, name, width=5.6, caption=""):
        path = IMAGES / name
        if not path.exists():
            return
        self.doc.add_picture(str(path), width=Inches(width))
        pic_para = self.doc.paragraphs[-1]
        pic_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pic_para.paragraph_format.keep_with_next = True
        self._move(pic_para._p)
        if caption:
            cap = self.doc.add_paragraph()
            cr = cap.add_run(caption)
            cr.font.size = Pt(9)
            cr.font.color.rgb = RGBColor(0x6b, 0x7a, 0x90)
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            self._move(cap._p)

    def table(self, headers, rows, widths=None, font=9, caption=""):
        t = self.doc.add_table(rows=1, cols=len(headers))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        try:
            t.style = "Table Grid"
        except KeyError:
            pass
        hdr = t.rows[0].cells
        for i, h in enumerate(headers):
            hdr[i].text = ""
            r = hdr[i].paragraphs[0].add_run(h)
            r.bold = True
            r.font.size = Pt(font)
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""
                r = cells[i].paragraphs[0].add_run(str(v))
                r.font.size = Pt(font)
        if widths:
            for i, w in enumerate(widths):
                for row in t.rows:
                    row.cells[i].width = Inches(w)
        for ri, row in enumerate(t.rows):
            tr_pr = row._tr.get_or_add_trPr()
            tr_pr.append(OxmlElement("w:cantSplit"))
            if ri == 0:
                tr_pr.append(OxmlElement("w:tblHeader"))
            for cell in row.cells:
                for para in cell.paragraphs:
                    para.paragraph_format.keep_with_next = True
        if caption:
            cap = self.doc.add_paragraph()
            cr = cap.add_run(caption)
            cr.font.size = Pt(9)
            cr.font.color.rgb = RGBColor(0x6b, 0x7a, 0x90)
            cap.paragraph_format.keep_with_next = True
            self._move(cap._p)
        self._move(t._tbl)
        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(2)
        self._move(spacer._p)
        return t


def build() -> None:
    doc = Document(str(TEMPLATE))

    # ---------- 封面 ----------
    title = doc.paragraphs[0]
    title.text = "电商数仓系统的设计与实现"
    for r in title.runs:
        r.font.size = Pt(26)
        r.bold = True
    sub = doc.paragraphs[2]
    sub.text = "——基于 ODS-DWD-DWS-ADS 分层架构与 Kimball 维度建模"
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in sub.runs:
        r.font.size = Pt(14)
        r.font.color.rgb = RGBColor(0x3b, 0x4a, 0x5f)

    # ---------- 成员分工 ----------
    roles = [
        "A（姓名，学号）\t需求分析、概念/逻辑/物理设计、事实表与星型模型设计、DWD 清洗加工",
        "B（姓名，学号）\tDWS 主题汇总（用户/商品/流量/转化）、ADS 指标开发与数据质量校验",
        "C（姓名，学号）\t可视化看板设计与多维分析、答辩 PPT 制作与演示录制",
        "D（姓名，学号）\t数据获取与预处理、ETL 编排部署、报告统稿与材料整理",
    ]
    tbl = doc.tables[0]
    for i, text in enumerate(roles, start=1):
        name, duty = text.split("\t")
        tbl.rows[i].cells[0].text = name
        tbl.rows[i].cells[1].text = duty

    # ---------- 指标采集 ----------
    rows_total = PROFILE.get("rows_kept")
    users_total = PROFILE.get("unique_users")
    items_total = PROFILE.get("unique_items")
    cats_total = PROFILE.get("unique_categories")
    date_min = PROFILE.get("min_time_utc8")
    date_max = PROFILE.get("max_time_utc8")

    layer_rows = q("""
        SELECT 'ODS' AS layer, COUNT_BIG(*) AS rows FROM ods.user_behavior_raw
        UNION ALL SELECT 'DWD-fact', COUNT_BIG(*) FROM dwd.fact_user_behavior
        UNION ALL SELECT 'DWD-dim_user', COUNT_BIG(*) FROM dwd.dim_user
        UNION ALL SELECT 'DWD-dim_item', COUNT_BIG(*) FROM dwd.dim_item
        UNION ALL SELECT 'DWD-dim_category', COUNT_BIG(*) FROM dwd.dim_category
        UNION ALL SELECT 'DWS-user_day', COUNT_BIG(*) FROM dws.user_day_agg
        UNION ALL SELECT 'DWS-item_day', COUNT_BIG(*) FROM dws.item_day_agg
        UNION ALL SELECT 'DWS-category_day', COUNT_BIG(*) FROM dws.category_day_agg
        UNION ALL SELECT 'DWS-hour_behavior', COUNT_BIG(*) FROM dws.hour_behavior_agg
        UNION ALL SELECT 'DWS-funnel_day', COUNT_BIG(*) FROM dws.funnel_day_agg
        UNION ALL SELECT 'DWS-user_period', COUNT_BIG(*) FROM dws.user_period_agg
        UNION ALL SELECT 'DWS-item_period', COUNT_BIG(*) FROM dws.item_period_agg
        UNION ALL SELECT 'DWS-category_period', COUNT_BIG(*) FROM dws.category_period_agg
        UNION ALL SELECT 'ADS-overview_daily', COUNT_BIG(*) FROM ads.overview_daily
        UNION ALL SELECT 'ADS-funnel_overall', COUNT_BIG(*) FROM ads.funnel_overall
        UNION ALL SELECT 'ADS-top_items', COUNT_BIG(*) FROM ads.top_items
        UNION ALL SELECT 'ADS-category_kpi', COUNT_BIG(*) FROM ads.category_kpi
        UNION ALL SELECT 'ADS-hour_trend', COUNT_BIG(*) FROM ads.hour_trend
        UNION ALL SELECT 'ADS-user_segment', COUNT_BIG(*) FROM ads.user_segment
    """, [])
    layer_map = {r[0]: r[1] for r in layer_rows} if layer_rows else {}

    ov = q("""SELECT SUM(pv_cnt), SUM(behavior_cnt), SUM(buy_cnt), SUM(buyer_uv)
              FROM ads.overview_daily""", [(0, 0, 0, 0)])[0]
    pv_sum, beh_sum, buy_sum = ov[0], ov[1], ov[2]
    buyer_uv_total = one("SELECT COUNT(*) FROM dws.user_period_agg WHERE buy_cnt>0", 0)
    uv_total = one("SELECT COUNT(*) FROM dws.user_period_agg", users_total or 0)
    buyer_rate = (buyer_uv_total / uv_total) if uv_total else None
    pv_per_uv = (pv_sum / uv_total) if uv_total else None

    funnel = q("SELECT step_no, step_name, user_cnt, conv_from_prev, conv_from_first "
               "FROM ads.funnel_overall ORDER BY step_no", [])
    funnel_rows = [(r[0], r[1], num(r[2]), pct(r[3]), pct(r[4])) for r in funnel]
    pv_to_buy = None
    if funnel:
        pv_to_buy = funnel[-1][4]

    ret = q("""SELECT SUM(active_uv), SUM(next_day_active_uv) FROM ads.retention_daily""",
            [(0, 0)])[0]
    ret_rate = (ret[1] / ret[0]) if ret[0] else None

    rep = q("""SELECT buyer_uv, repurchase_uv, repurchase_rate, avg_buy_cnt_per_buyer,
                      repeat_buyers_ge3, repeat_buyers_ge3_rate FROM ads.repurchase_summary""",
            [])
    rep = rep[0] if rep else (0, 0, None, 0, 0, None)

    top_cat = q("""SELECT TOP 1 category_id, pv_cnt, buyer_uv, conversion_rate, pv_share
                   FROM ads.category_kpi ORDER BY rank_no""", [])
    top_cat = top_cat[0] if top_cat else (None, 0, 0, 0, 0)

    top_item = q("""SELECT TOP 1 item_id, category_id, pv_cnt, buy_cnt, conversion_rate
                    FROM ads.top_items ORDER BY rank_no""", [])
    top_item = top_item[0] if top_item else (None, None, 0, 0, 0)

    hour_peak = q("SELECT TOP 1 hour_key, pv_cnt, pv_share FROM ads.hour_trend "
                  "ORDER BY pv_cnt DESC", [])
    hour_peak = hour_peak[0] if hour_peak else (None, 0, 0)
    hour_low = q("SELECT TOP 1 hour_key, pv_cnt FROM ads.hour_trend ORDER BY pv_cnt ASC", [])
    hour_low = hour_low[0] if hour_low else (None, 0)

    wd_peak = q("SELECT TOP 1 weekday_name, pv_cnt FROM ads.weekday_trend ORDER BY pv_cnt DESC", [])
    wd_peak = wd_peak[0] if wd_peak else ("-", 0)

    segments = q("""SELECT segment_name, user_cnt, user_ratio, avg_behavior, avg_buy
                    FROM ads.user_segment ORDER BY segment_order""", [])
    seg_rows = [(r[0], num(r[1]), pct(r[2]), dec(r[3]), dec(r[4])) for r in segments]

    kpis = q("SELECT kpi_name, kpi_value, unit, definition FROM ads.kpi_dict ORDER BY kpi_code", [])
    def fmt_kpi(v):
        s = str(v).strip()
        return f"{int(s):,}" if s.isdigit() else s
    kpi_rows = [(r[0], fmt_kpi(r[1]), r[2] or "", r[3]) for r in kpis]

    qc_checks = QUALITY.get("checks", [])
    qc_pass = QUALITY.get("passed", 0)
    qc_total = QUALITY.get("total_checks", 0)
    qc_fail = QUALITY.get("failed", 0)

    # ---------- 标题定位 ----------
    heads = [(i, p) for i, p in enumerate(doc.paragraphs)
             if p.style.name.startswith("Heading")]
    anchors = {}
    for idx, (pi, para) in enumerate(heads):
        key = para.text.strip()
        nxt = heads[idx + 1][1] if idx + 1 < len(heads) else None
        anchors[key] = nxt
    sentinel = doc.add_paragraph()
    last_key = heads[-1][1].text.strip()
    anchors[last_key] = sentinel
    for _, hp in heads:
        hp.paragraph_format.keep_with_next = True

    def A(prefix: str):
        for k, v in anchors.items():
            if k.startswith(prefix):
                return Inserter(doc, v)
        raise KeyError(prefix)

    # ============================================================
    # 1 项目背景
    # ============================================================
    w = A("1.")
    w.p("随着电子商务的快速发展，用户在平台上的浏览、收藏、加购、购买等行为以日志形式持续沉淀。原始行为日志数据量大、"
        "格式单一、维度分散，如果直接面向业务分析，会出现口径不统一、重复计算、查询性能差等问题。数据仓库通过分层建模，"
        "将原始日志逐层加工为统一口径的主题数据和指标宽表，是企业实现数据驱动决策的基础设施。", align="justify")
    w.p("本项目以阿里天池公开的《淘宝移动端用户行为数据集》（tianchi_mobile_recommend_train_user）为数据源，设计并实现一个离线数据仓库，"
        "采用 Kimball 维度建模方法，按照《大数据之路》提出的 ODS（贴源层）—DWD（明细层）—DWS（汇总层）—ADS（应用层）"
        "四层架构组织数据，最终通过 ECharts 可视化看板呈现分析结果，为流量运营、转化优化、用户运营、商品运营与时间策略提供决策支持。",
        align="justify")
    w.p("项目的数据规模与范围为：", bold=True)
    w.bullet(f"数据来源：阿里天池淘宝移动端用户行为（公开镜像），原始日志共 {num(PROFILE.get('rows_read'))} 行；")
    w.bullet(f"有效行为记录：{num(rows_total)} 行，覆盖用户 {num(users_total)} 人、商品 {num(items_total)} 个、类目 {num(cats_total)} 个；")
    w.bullet(f"时间范围：{date_min or '-'} 至 {date_max or '-'}（北京时间，UTC+8）；")
    w.bullet("技术路线：Python + pyodbc + BULK INSERT 负责抽取与装载，SQL Server 2019 负责存储与计算，ECharts 负责可视化。")

    # ============================================================
    # 2 需求分析
    # ============================================================
    w = A("2.")
    w.p("2.1 业务角色与决策场景", bold=True, size=11)
    w.p("数据仓库的服务对象包括四类角色：平台管理层关注整体经营大盘；流量运营关注访问规模与转化效率；用户运营关注留存与复购；"
        "商品运营关注商品与类目表现。按 Kimball 面向主题的思想，项目把分析需求组织为用户、商品、流量、转化四个主题域，"
        "每个主题域有明确的业务问题、指标、DWS/ADS 支撑表与看板页面，并通过一致性维度支持跨主题分析（详细映射见 3.6 与 7.7）。", align="justify")
    w.table(["主题域", "核心业务问题", "关键指标", "DWS / ADS 支撑"],
            [["用户主题", "用户是否回访、是否复购？价值如何分层？", "次日留存率、复购率、购买次数分布、RFM 分层、买家层级", "user_day_agg / user_period_agg；retention_daily、repurchase_*、user_segment"],
             ["商品主题", "哪些商品和类目最受欢迎？加购未购有哪些？", "商品/类目 TopN、类目转化率、加购未购用户数", "item_day_agg、category_*_agg；top_items、category_kpi、cart_no_buy_items"],
             ["流量主题", "每天有多少用户、访问量多少？日和周的节律如何？", "PV、UV、人均 PV、行为构成、24 小时/星期趋势", "hour_behavior_agg、hour_agg、weekday_agg；overview_daily、hour_trend、weekday_trend"],
             ["转化主题", "从浏览到购买各环节流失多少？", "各环节用户数、环节转化率、整体转化率", "funnel_day_agg、user_period_agg；funnel_overall、funnel_daily、category_kpi"]],
            widths=[0.85, 2.0, 1.9, 1.75], caption="表 2-1 四个主题域与决策问题")
    w.p("2.2 功能需求", bold=True, size=11)
    w.p("（1）数据接入：能够读取原始 CSV 日志，完成字段校验、行为类型校验和异常值过滤；", align="justify")
    w.p("（2）分层存储：按 ODS-DWD-DWS-ADS 建立数据库对象，支持维度关联与主题汇总；", align="justify")
    w.p("（3）指标计算：统一计算 PV、UV、购买用户数、转化率、留存率、复购率、TopN、RFM 分层等指标；", align="justify")
    w.p("（4）数据质量：对行数一致性、值域、维度覆盖等进行检查并输出质量报告；", align="justify")
    w.p("（5）可视化：提供多页面看板，支持日期筛选和类目→商品下钻。", align="justify")
    w.p("2.3 非功能需求", bold=True, size=11)
    w.p("① 准确性：原始数值不得篡改，重复记录按明确口径合并；② 可重复性：ETL 可一键重跑；③ 性能：百万级数据查询需在秒级返回；"
        "④ 可维护性：分层清晰、命名规范、脚本可读；⑤ 可扩展性：新增主题时不影响已有分层。", align="justify")

    # ============================================================
    # 3 概念设计
    # ============================================================
    w = A("3.")
    w.p("3.1 建模方法：Kimball 四步法", bold=True, size=11)
    w.p("数据仓库概念设计不使用数据库 E-R 图（E-R 图面向关系数据库/3NF，表达实体属性与联系基数），而采用 Kimball 维度建模语言。"
        "事实表按四步法顺序推导，不凭经验想当然：", align="justify")
    w.table(["步骤", "推导内容", "本项目结论"],
            [["① 选择业务过程", "源数据只有行为日志，无订单、支付、退款、物流过程", "业务过程 = 用户对商品的行为事件（pv/fav/cart/buy）；四类行为共享粒度与维度，合并为一张事实表，由 dim_behavior 区分"],
             ["② 声明粒度", "源数据时间粒度为小时，存在同一用户同一小时对同一商品的重复日志", "粒度 = 一位用户在一个时刻（小时）对一个商品的一个类目执行的一种行为（五元组去重后一行）"],
             ["③ 确定维度", "日期、小时、行为类型、用户、商品、类目；user_geohash 缺失约 68% 且语义未知，不入模", "6 个一致性维度；用户/商品/类目为行为回灌画像维度，无 SCD"],
             ["④ 确定事实", "源数据无金额、数量、订单号，唯一可度量的业务事实是行为次数", "度量 = behavior_cnt（去重合并后的原始日志条数），可加；比率与去重计数在 DWS/ADS 计算"]],
            widths=[0.95, 2.35, 3.1], caption="表 3-1 事实表设计的 Kimball 四步法")
    w.p("3.2 事实表类型选型", bold=True, size=11)
    w.table(["事实表类型", "一行代表", "适用场景", "本项目结论"],
            [["事务事实表", "某一时刻发生的一次业务事件", "事件日志、可加度量、需任意维度组合", "采用：dwd.fact_user_behavior 为事务事实表"],
             ["周期快照事实表", "实体在固定周期末的累计状态", "库存/余额/日累计", "不单独建 DWD 快照表；DWS 日/周期汇总表是事务事实表的派生聚合，避免双重计数"],
             ["累积快照事实表", "流程实例的多个里程碑", "订单下单→支付→发货→签收→退款", "不适用：无订单号与流程节点字段"]],
            widths=[1.05, 1.45, 1.55, 2.35], caption="表 3-2 事实表类型选型")
    w.p("3.3 总线矩阵：业务过程 × 一致性维度", bold=True, size=11)
    w.p("总线矩阵的行是业务过程（用户浏览/收藏/加购/购买商品），列是跨主题复用的一致性维度；四个业务过程共享同一粒度，"
        "落地为一张事务事实表 dwd.fact_user_behavior，由 dim_behavior 区分。分析专题按四个主题域组织，映射到 DWS/ADS 支撑表。", align="justify")
    w.image("bus_matrix.png", 5.5, "图 3-1 总线矩阵（业务过程 × 一致性维度）")
    w.p("3.4 概念结构：维度—事实关系与主题域", bold=True, size=11)
    w.p("本项目划分为用户、商品、流量、转化四个主题域：用户主题回答留存、复购、RFM 分层；商品主题回答商品/类目 TopN 与加购未购；"
        "流量主题回答 PV/UV、行为构成与时段节律；转化主题回答浏览→收藏→加购→购买漏斗。所有主题共享 dim_date、dim_hour、dim_behavior、"
        "dim_user、dim_item、dim_category 六个一致性维度，从而可做流量×转化、商品×转化、用户×商品等跨主题分析。", align="justify")
    w.image("subject_marts.png", 6.0, "图 3-2 面向主题的分析：四大主题域与 DWS/ADS 支撑表")
    w.p("3.5 逻辑模型：星型结构", bold=True, size=11)
    w.p("星型模型在逻辑上的核心是“事实表 + 一致性维度表”：事实表 dwd.fact_user_behavior 保存指向 6 张维度表的外键"
        "（user_id、item_id、category_id、date_key、hour_key、behavior_code）、退化属性（event_ts、event_time、dt）与可加度量 behavior_cnt；"
        "用户/商品/类目维中的计数、RFM、热门标记是画像快照属性，不是事实度量，不能累加求行为总量。", align="justify")
    w.image("star_schema.png", 5.4, "图 3-3 DWD 星型模型（事务事实表 + 6 一致性维度）")
    w.p("3.6 星型模型与 ODS-DWD-DWS-ADS 分层的关系", bold=True, size=11)
    w.p("星型模型是“建模方法”（回答事实表与维度表如何组织），ODS-DWD-DWS-ADS 是“数据加工架构”（回答数据如何从原始日志流转为指标），"
        "二者正交，星型模型不是第五层：", align="justify")
    w.table(["层", "职责", "与星型模型的关系"],
            [["ODS", "原样保留六字段原文，可追溯", "不套用星型模型，结构跟随源系统，含重复与未映射编码"],
             ["DWD", "清洗、去重、统一时间与编码，保留原子粒度", "星型模型落地层：1 张事务事实表 + 6 张一致性维度表"],
             ["DWS", "按主题域轻度汇总", "基于星型模型的派生聚合事实层：以 DWD 事实为唯一来源，按日/周期生成更粗粒度的聚合事实表，复用一致性维度键，不另建维表"],
             ["ADS", "面向看板的指标宽表", "基于星型模型的应用宽表层：从 DWD/DWS 预计算比率、TopN、分桶，可冗余少量维度属性，口径仍可追溯到同一星型模型"]],
            widths=[0.6, 2.2, 3.8], caption="表 3-3 星型模型与分层架构的逐层对应关系")
    w.p("需要避免的误区：① 星型模型不等于 DWD 层，DWD 是它的落地层，DWS/ADS 是其上的派生汇总与应用层；② DWS 的表是派生聚合事实表（键为维度组合、度量为计数），不是维表，维度属性仍在 DWD 的 dim_* 中维护；"
        "③ 分层解决加工复用与性能，总线矩阵与一致性维度解决跨主题口径一致，二者缺一不可。", align="justify")

    # ============================================================
    # 4 逻辑设计
    # ============================================================
    w = A("4.")
    w.p("4.1 逻辑结构的表达方式", bold=True, size=11)
    w.p("逻辑设计以 Kimball 维度模型（星型模型）表达，而不是数据库 E-R 图或纯关系模式枚举：事实表列出维度外键（FK → 维度表主键）、"
        "退化属性与度量；维度表列出主键与描述属性；DWS 表达为派生聚合事实表，ADS 表达为应用宽表。数据类型、索引与存储参数属于物理设计。", align="justify")
    w.table(["层", "Schema", "逻辑模型角色", "命名 / 组成"],
            [["贴源层", "ods", "贴源数据（非维度模型）", "user_behavior_raw / etl_load_log / 视图 v_user_behavior"],
             ["明细层", "dwd", "星型模型：事务事实表 + 一致性维度", "fact_user_behavior + dim_date/hour/behavior/user/item/category"],
             ["汇总层", "dws", "派生聚合事实表（按主题域）", "_day_agg / _period_agg / _agg，共 12 张"],
             ["应用层", "ads", "应用宽表 / 指标表", "业务指标表 + kpi_dict，共 17 张"]],
            widths=[0.75, 0.65, 2.05, 2.95], caption="表 4-1 分层逻辑模型与命名")
    w.p("4.2 ODS 层逻辑结构", bold=True, size=11)
    w.p("ODS 层与源文件六个字段一一对应，不做行为映射、时间转换或数值改写，仅完成格式规范化（去表头、统一换行），用于追溯原始记录；"
        "时间解析由贴源视图 ods.v_user_behavior 完成，原始文本仍保留在表中。ODS 不套用星型模型。", align="justify")
    w.table(["字段", "类型", "含义"],
            [["user_id", "BIGINT", "脱敏用户 ID（原值）"],
             ["item_id", "BIGINT", "脱敏商品 ID（原值）"],
             ["behavior_type", "TINYINT", "原始行为编码 1/2/3/4"],
             ["user_geohash", "NVARCHAR(20)", "原始地理哈希（可为空，不入模）"],
             ["item_category", "BIGINT", "原始商品类目 ID"],
             ["event_time_text", "NVARCHAR(20)", "原始时间文本，如 2014-11-18 00"]],
            widths=[1.5, 1.4, 2.9], caption="表 4-2 ods.user_behavior_raw 逻辑结构（贴源）")
    w.p("4.3 DWD 层逻辑结构：星型模型", bold=True, size=11)
    w.p("事实表 dwd.fact_user_behavior 是事务事实表：一行代表一位用户在一个时刻（小时）对一个商品的一个类目执行的一种行为（五元组去重后），"
        "behavior_cnt 记录同一五元组合并的原始日志条数。它通过 6 个维度外键与一致性维度逻辑关联（数据库不建物理外键，由 ETL 顺序与质检保证）：", align="justify")
    w.table(["字段 / 角色", "类型", "逻辑说明"],
            [["user_id / item_id / category_id / behavior_code", "BIGINT / VARCHAR", "维度外键：→ dim_user / dim_item / dim_category / dim_behavior"],
             ["date_key / hour_key", "INT / TINYINT", "时间维度外键：→ dim_date / dim_hour"],
             ["event_ts / event_time / dt", "BIGINT / DATETIME2 / DATE", "退化属性（无独立维表），用于明细追溯与时间派生"],
             ["behavior_cnt", "INT", "可加度量：去重合并后的行为次数"],
             ["逻辑唯一键", "—", "UK(user_id, item_id, category_id, behavior_code, event_ts)"]],
            widths=[2.1, 1.2, 3.0], caption="表 4-3 dwd.fact_user_behavior 逻辑结构（事务事实表）")
    w.p("6 张维度表（主键 + 描述属性）：dim_date（年/月/日/星期/是否周末/周序号）、dim_hour（时段/是否晚高峰）、"
        "dim_behavior（行为名/漏斗顺序/是否转化）、dim_user（活跃天数、买家层级、RFM 评分与用户分层）、"
        "dim_item（所属类目、热门标记及热度画像）、dim_category（商品数、热度画像）。"
        "注意：user_id、item_id、category_id 是维度外键而非退化维度；维度中的计数/评分/标记是画像快照属性，不是事实度量。", align="justify")
    w.p("4.4 DWS 层：派生聚合事实表", bold=True, size=11)
    w.p("DWS 的 12 张表是星型模型之上的派生聚合事实表：以 DWD 事务事实为唯一事实来源，按主题域与更粗粒度（日/周期、维度组合）汇总，"
        "主键由一致性维度键组成（如 (dt, user_id)、(dt, hour_key, behavior_code)），度量为 pv_cnt、buy_cnt、uv 等。"
        "它们不是维表，也不是 ADS 的简单复制：日粒度表支撑日期筛选与趋势，周期表支撑全周期 KPI、RFM 与复购。", align="justify")
    w.table(["主题域", "DWS 表", "粒度", "主要度量"],
            [["流量 / 用户 / 转化", "dws.user_day_agg", "日期 × 用户", "四类行为次数、行为总数、首末时间"],
             ["商品", "dws.item_day_agg", "日期 × 商品", "PV、加购、购买、购买人数、UV"],
             ["商品 / 转化", "dws.category_day_agg", "日期 × 类目", "PV、加购、购买、UV、购买 UV"],
             ["流量", "dws.hour_behavior_agg", "日期 × 小时 × 行为", "行为次数、UV"],
             ["转化 / 用户", "dws.funnel_day_agg", "日期", "各环节去重用户数"],
             ["用户", "dws.user_period_agg", "用户（全周期）", "活跃天数、购买次数、购买天数"],
             ["商品 / 类目", "dws.item_period_agg / category_period_agg", "商品 / 类目（全周期）", "PV、加购 UV、购买 UV"],
             ["商品 / 转化", "dws.cart_abandon_item_agg", "商品", "加购 UV、购买 UV、加购未购 UV"]],
            widths=[1.1, 2.0, 1.3, 1.85], caption="表 4-4 DWS 主题汇总表（派生聚合事实）")
    w.p("4.5 ADS 层：应用宽表与指标表", bold=True, size=11)
    w.p("ADS 层共 17 张应用表，由 DWD/DWS 加工，直接对应看板页面与图表，可反规范化冗余少量维度属性并预计算比率、TopN、分桶，"
        "包括 overview_daily（大盘日报）、funnel_overall / funnel_daily（漏斗）、retention_daily（留存）、repurchase_summary / repurchase_dist（复购）、"
        "top_items / category_kpi / category_top_items（商品类目）、hour_trend / weekday_trend（时间）、user_segment / buyer_level_dist（用户分层）、"
        "cart_no_buy_items（加购未购）、behavior_mix、user_activity_dist、kpi_dict（指标字典）。ADS 的指标口径全部来自同一套星型事实与一致性维度。",
        align="justify")

    # ============================================================
    # 5 物理设计
    # ============================================================
    w = A("5.")
    w.p("5.1 部署环境", bold=True, size=11)
    w.table(["项目", "配置"],
            [["操作系统", "Windows 11 Home"],
             ["数据库", "Microsoft SQL Server 2019 Developer Edition (15.0.2000.5)"],
             ["认证方式", "Windows 身份认证（Trusted Connection）"],
             ["开发语言", "Python 3（pyodbc、python-docx、matplotlib）"],
             ["批量装载", "T-SQL BULK INSERT（pyodbc 执行，TABLOCK 批量模式）"],
             ["可视化", "ECharts 5.5.1 + 原生 HTML/CSS/JavaScript"]],
            widths=[1.3, 4.3], caption="表 5-1 运行与开发环境")
    w.p("5.2 Schema 隔离", bold=True, size=11)
    w.p("在 taobao_dw 数据库中建立 ods、dwd、dws、ads 四个 Schema，与分层一一对应，通过 Schema 实现逻辑隔离与权限控制。",
        align="justify")
    w.p("5.3 索引与存储设计", bold=True, size=11)
    w.bullet("事实表 dwd.fact_user_behavior 建立聚集列存储索引（Clustered Columnstore Index），适合百万级数据的聚合扫描；")
    w.bullet("DWS 与 ADS 表以业务主键建立聚集索引（如 dt + user_id、dt、rank_no），保证查询与去重性能；")
    w.bullet("维度表以自然键（user_id、item_id、category_id、date_key）为主键；")
    w.bullet("大表采用 BULK INSERT 的 BATCHSIZE=1000000 与 TABLOCK 提示，降低日志开销；")
    w.bullet("当前数据集为固定 31 天历史区间，采用全量批次装载，未做物理分区；生产环境可按 dt 建立分区函数与分区方案，"
             "实现分区裁剪与按日增量更新；")
    w.bullet("日期维与小时维为小表，全量常驻内存。")
    w.p("5.4 ETL 调度方式", bold=True, size=11)
    w.p("采用离线 T+1 批处理模式：每日按固定流程执行“数据准备 → DDL → ODS → DWD → DWS → ADS → 质检 → 导出”。"
        "项目提供 etl/run_all.py 一键编排，各步骤幂等（重复执行结果一致），失败时终止并记录日志。当前数据集为固定历史区间，"
        "因此采用全量重跑；在真实生产环境中可按 dt 分区改为按日增量。", align="justify")

    # ============================================================
    # 6 系统实现
    # ============================================================
    w = A("6.")
    w.p("本章介绍系统实现，包括开发工具与部署平台、数据来源、ETL 流程、数据分层与 KPI 体系。", align="justify")

    # 6.1
    w = A("6.1")
    w.p("开发工具与部署平台如下表所示：", align="justify")
    w.table(["类别", "工具/组件", "用途"],
            [["数据获取", "curl + Python ThreadPoolExecutor", "分片并行下载并校验 zip"],
             ["数据预处理", "Python（zipfile、Counter）", "解压、格式规范化、数据探查与 Profile"],
             ["数据装载", "BULK INSERT（pyodbc）", "高速批量导入 ODS"],
             ["ETL 加工", "T-SQL（SQL Server）", "DWD/DWS/ADS 分层加工"],
             ["质量校验", "Python + pyodbc", "19 项一致性校验"],
             ["数据导出", "Python（json）", "生成看板 JSON 与 bundle.js"],
             ["可视化", "ECharts 5.5.1", "静态看板（无需服务器）"],
             ["版本管理", "Git（可选）", "脚本与文档版本控制"]],
            widths=[1.3, 2.3, 2.2], caption="表 6-1 开发工具与平台")

    # 6.2
    w = A("6.2")
    w.p("数据来源为阿里天池公开数据集《淘宝移动端用户行为数据集》（tianchi_mobile_recommend_train_user），原始数据来自淘宝 App "
        f"在 {(date_min or '-')[:10]} 至 {(date_max or '-')[:10]} 期间的用户行为日志，时间粒度为小时。项目通过公开镜像获取原始 zip 文件，"
        "使用 HTTP Range 分片并行下载并拼接，下载完成后按字节数校验完整性，确保数据真实可靠、未经过人为构造。"
        "源数据包含 user_id、item_id、behavior_type、user_geohash、item_category、time 六个字段，ODS 层原样保留全部字段（含 user_geohash，"
        "以支持追溯）；行为编码 1/2/3/4 映射为浏览/收藏/加购/购买、时间文本解析均在 DWD 层完成。", align="justify")
    w.table(["项目", "内容"],
            [["数据集", "淘宝移动端用户行为（阿里天池）"],
             ["原始行数", num(PROFILE.get("rows_read"))],
             ["入仓行数", num(rows_total)],
             ["用户数", num(users_total)],
             ["商品数", num(items_total)],
             ["类目数", num(cats_total)],
             ["时间范围", f"{date_min or '-'} ~ {date_max or '-'}"],
             ["行为类型", "1=pv（浏览）、2=fav（收藏）、3=cart（加购）、4=buy（购买）"]],
            widths=[1.4, 4.2], caption="表 6-2 数据来源与规模")
    w.p("预处理规则：按原始六字段原样输出 CSV，仅去表头、CRLF→LF、去首尾空白，并跳过字段数不为 6 的畸形行；"
        "同时逐行完成数据探查，统计空值、非法行为编码、不可解析时间、越界时间、行为占比与去重实体数，结果写入 data_profile.json，"
        "不修改任何原始数值，不生成虚构记录。", align="justify")

    shares = PROFILE.get("behavior_shares", {})
    beh_map = PROFILE.get("behavior_rows", {})
    prof = PROFILE.get("profile", {})
    dwd_fact_rows = layer_map.get("DWD-fact")
    dup_merged = (rows_total - dwd_fact_rows) if rows_total and dwd_fact_rows else None
    dup_share = (dup_merged / rows_total) if dup_merged and rows_total else None
    geo_missing = prof.get("empty_user_geohash", 0)
    geo_share = (geo_missing / rows_total) if rows_total else None
    w.p("数据探查结果如下表所示：", bold=True, size=11)
    w.table(["探查项", "结果", "说明"],
            [["总记录数", num(PROFILE.get("rows_read")), "原始日志行数（去表头后）"],
             ["去重用户数", num(users_total), "user_id 去重"],
             ["去重商品数", num(items_total), "item_id 去重"],
             ["去重类目数", num(cats_total), "item_category 去重"],
             ["行为占比 · 浏览", f'{num(beh_map.get("1"))}（{pct(shares.get("1"))}）', "原始编码 1，pv"],
             ["行为占比 · 收藏", f'{num(beh_map.get("2"))}（{pct(shares.get("2"))}）', "原始编码 2，fav"],
             ["行为占比 · 加购", f'{num(beh_map.get("3"))}（{pct(shares.get("3"))}）', "原始编码 3，cart"],
             ["行为占比 · 购买", f'{num(beh_map.get("4"))}（{pct(shares.get("4"))}）', "原始编码 4，buy"],
             ["时间范围", f"{date_min or '-'} ~ {date_max or '-'}", "北京时间，小时粒度，覆盖 31 天"],
             ["空值分布", f"user_geohash {num(geo_missing)}（{pct(geo_share)}）；类目 0；时间 0", "空值仅出现在地理哈希"],
             ["异常时间分布", "不可解析 0；越界 0", "全部落在 2014-11-18 ~ 2014-12-18"],
             ["异常行为编码", str(prof.get("invalid_behavior_type", 0)), "全部属于 1/2/3/4"],
             ["字段数异常行", num(PROFILE.get("invalid_rows", {}).get("bad_field_count", 0)), "每行均为 6 个字段"],
             ["重复日志", f"{num(dup_merged)}（{pct(dup_share)}）", "五元组完全相同，DWD 合并并计入 behavior_cnt"]],
            widths=[1.5, 2.4, 2.0], caption="表 6-3 原始数据探查结果")
    w.p(f"探查结论：数据整体质量良好——无非法行为编码、无不可解析或越界时间，关键字段无缺失；user_geohash 缺失约 {pct(geo_share)}，"
        f"且与主题分析关联较弱，故仅保留在 ODS 不参与建模。约 {pct(dup_share)} 的记录为完全重复日志，说明同一用户在同一小时对同一商品存在重复上报，"
        "DWD 采用五元组去重并以 behavior_cnt 保量，既避免重复放大指标，又不丢失真实行为次数。"
        f"行为构成以浏览为主（{pct(shares.get('1'))}），收藏、加购、购买依次递减，符合电商漏斗的基本规律，为转化分析提供了合理基线。",
        align="justify")

    # 6.3
    w = A("6.3")
    w.p("ETL 主流程如下图所示，由 etl/run_all.py 一键编排：", align="justify")
    w.image("etl_flow.png", 5.6, "图 6-1 ETL 主流程")
    w.p("（1）数据获取与预处理：下载 zip 后解压，按原始六字段原样输出标准 LF 换行 CSV，同时生成 data_profile.json 记录行数、去重实体数、"
        "行为占比、空值与异常时间分布等探查信息；", align="justify")
    w.p("（2）ODS 装载：先 TRUNCATE 再通过 pyodbc 执行 T-SQL BULK INSERT，将六字段原文批量导入 ods.user_behavior_raw，"
        "写入 ods.etl_load_log 记录装载行数、耗时与状态；", align="justify")
    w.p("（3）DWD 加工：通过贴源视图 ods.v_user_behavior 将小时文本按 UTC+8 解析为时间戳；在明细层将行为编码 1/2/3/4 映射为 pv/fav/cart/buy，"
        "剔除非法 ID 与不可解析时间，并限定在 2014-11-18 ~ 2014-12-18；按 user_id、item_id、category_id、behavior_type、event_ts "
        "五元组精确去重，behavior_cnt 记录合并次数；最后建立聚集列存储索引；", align="justify")
    w.p("（4）DWS 汇总：按日期、小时、用户、商品、类目、周期等粒度计算轻聚合指标；加购未购通过“加购用户左连接购买用户”识别；",
        align="justify")
    w.p("（5）维度回灌：dim_user 使用 NTILE(4) 对最近活跃、活跃天数、购买次数打分，生成 RFM 分层与买家层级；", align="justify")
    w.p("（6）ADS 应用：生成 17 张指标宽表与 KPI 字典；", align="justify")
    w.p("（7）质量校验与导出：执行 19 项一致性检查，输出 quality_report.json，并将 ADS 数据导出为 JSON 与 bundle.js。",
        align="justify")
    if qc_total:
        w.p(f"本次质检共 {qc_total} 项，通过 {qc_pass} 项，失败 {qc_fail} 项。校验内容包括 ODS 原始行为编码与时间可解析性、"
            f"ODS/DWD/DWS 行为总数一致性、事实表关键字段非空、维度主键唯一、转化率/留存率/复购率值域、日期连续性等。", align="justify")

    # 6.4
    w = A("6.4")
    w.p("系统采用 ODS-DWD-DWS-ADS 四层架构，各层职责与规模如下：", align="justify")
    w.image("architecture.png", 5.6, "图 6-2 数据仓库分层架构")
    w.table(["层 / 表", "行数", "职责"],
            [["ODS · user_behavior_raw", num(layer_map.get("ODS")), "原始日志原样落地"],
             ["DWD · fact_user_behavior", num(layer_map.get("DWD-fact")), "清洗去重后的事务事实"],
             ["DWD · dim_user / dim_item / dim_category",
              f'{num(layer_map.get("DWD-dim_user"))} / {num(layer_map.get("DWD-dim_item"))} / {num(layer_map.get("DWD-dim_category"))}',
              "一致性维度与画像"],
             ["DWS · user_day_agg", num(layer_map.get("DWS-user_day")), "用户日行为汇总"],
             ["DWS · item_day_agg", num(layer_map.get("DWS-item_day")), "商品日汇总"],
             ["DWS · category_day_agg", num(layer_map.get("DWS-category_day")), "类目日汇总"],
             ["DWS · hour_behavior_agg", num(layer_map.get("DWS-hour_behavior")), "小时 × 行为汇总"],
             ["DWS · funnel_day_agg", num(layer_map.get("DWS-funnel_day")), "日漏斗用户数"],
             ["DWS · user_period_agg", num(layer_map.get("DWS-user_period")), "用户全周期画像"],
             ["ADS · overview_daily", num(layer_map.get("ADS-overview_daily")), "大盘日报"],
             ["ADS · funnel_overall", num(layer_map.get("ADS-funnel_overall")), "整体漏斗"],
             ["ADS · top_items / category_kpi",
              f'{num(layer_map.get("ADS-top_items"))} / {num(layer_map.get("ADS-category_kpi"))}',
              "商品与类目 TopN"],
             ["ADS · hour_trend", num(layer_map.get("ADS-hour_trend")), "24 小时趋势"],
             ["ADS · user_segment", num(layer_map.get("ADS-user_segment")), "RFM 分层"]],
            widths=[2.6, 1.0, 1.9], caption="表 6-4 各层核心表行数")

    # 6.5
    w = A("6.5")
    w.p("KPI 体系统一在 ADS 层计算并写入 ads.kpi_dict，保证看板、报告、SQL 查询口径一致。核心指标如下：", align="justify")
    if kpi_rows:
        w.table(["指标", "取值", "单位", "口径定义"], kpi_rows,
                widths=[1.3, 0.9, 0.5, 2.9], caption="表 6-5 KPI 口径字典")
    w.p("主要指标计算公式：", bold=True)
    w.bullet("PV = Σ 行为类型为 pv 的行为次数；UV = 周期内有任意行为的去重用户数；")
    w.bullet("购买转化率 = 购买用户数 / 活跃用户数；")
    w.bullet("环节转化率 = 下一环节去重用户数 / 上一环节去重用户数（浏览→收藏→加购→购买）；")
    w.bullet("次日留存率 = 次日仍活跃用户数 / 当日活跃用户数；")
    w.bullet("复购率 = 购买次数 ≥ 2 的用户数 / 购买用户数；")
    w.bullet("加购未购用户数 = 加购用户数 − 加购用户中购买该商品的用户数。")

    # ============================================================
    # 7 多维分析与可视化
    # ============================================================
    w = A("7.")
    w.p("7.1 看板技术实现", bold=True, size=11)
    w.p("看板为纯静态单页应用（SPA），由 index.html、style.css、app.js 与 echarts.min.js 组成，数据通过 bundle.js 注入 window.DW_DATA。"
        "由于不依赖后端服务，直接用浏览器打开 index.html 即可访问，便于答辩演示；同时保留 fetch JSON 的加载分支，便于部署到静态服务器。"
        "看板包含“数仓概览、大盘概览、转化漏斗、留存复购、商品类目、用户时段”六个页面，支持开始/结束日期筛选和类目→商品下钻、上卷返回。",
        align="justify")
    w.p("7.2 大盘概览", bold=True, size=11)
    w.p(f"统计周期内，平台共产生 PV {num(pv_sum)} 次、行为 {num(beh_sum)} 次、购买 {num(buy_sum)} 次；活跃用户 {num(uv_total)} 人，"
        f"其中购买用户 {num(buyer_uv_total)} 人，购买转化率 {pct(buyer_rate)}，人均 PV {dec(pv_per_uv)} 次。"
        f"一周中 {wd_peak[0]} 的访问量最高（PV {num(wd_peak[1])}），说明周内存在明显的访问节律。", align="justify")
    w.image("shot_dashboard.png", 5.7, "图 7-1 大盘概览页面")
    w.p("7.3 转化漏斗", bold=True, size=11)
    if funnel_rows:
        w.p(f"周期内去重用户共 {funnel_rows[0][2]} 人产生浏览行为，最终 {funnel_rows[-1][2]} 人产生购买行为，"
            f"整体浏览→购买转化率为 {funnel_rows[-1][4]}。各环节去重用户数与转化率如下表：", align="justify")
        w.table(["步骤", "环节", "去重用户数", "环节转化率", "相对浏览转化率"], funnel_rows,
                widths=[0.6, 1.0, 1.3, 1.2, 1.4], caption="表 7-1 整体转化漏斗（到达口径）")
    else:
        w.p("漏斗数据尚未生成。", align="justify")
    w.image("shot_funnel.png", 5.7, "图 7-2 转化漏斗页面")
    w.p("7.4 留存与复购", bold=True, size=11)
    w.p(f"统计周期内的次日留存率为 {pct(ret_rate)}（各日留存率的算术平均，与 ads.kpi_dict 定义一致）；购买用户 {num(rep[0])} 人中复购用户 {num(rep[1])} 人，"
        f"复购率 {pct(rep[2])}，人均购买 {dec(rep[3])} 次；购买 ≥3 次的高频买家 {num(rep[4])} 人（{pct(rep[5])}）。"
        f"复购与留存共同反映用户黏性，是用户运营的核心观测指标。", align="justify")
    w.image("shot_retention.png", 5.7, "图 7-3 留存复购页面")
    w.p("7.5 商品与类目", bold=True, size=11)
    w.p(f"类目中排名第一的是类目 {top_cat[0]}，PV {num(top_cat[1])}、购买用户 {num(top_cat[2])} 人、"
        f"用户购买转化率 {pct(top_cat[3])}，PV 占比 {pct(top_cat[4])}；商品中排名第一的是商品 {top_item[0]}"
        f"（类目 {top_item[1]}），PV {num(top_item[2])}、购买 {num(top_item[3])} 次。看板支持点击类目柱条下钻查看该类目下 Top 商品，"
        f"并展示加购未购商品排行，为商品运营提供选品与促销依据。", align="justify")
    w.image("shot_product.png", 5.7, "图 7-4 商品类目页面")
    w.p("7.6 用户与时段", bold=True, size=11)
    w.p(f"24 小时趋势显示，{hour_peak[0]} 时 PV 最高（{num(hour_peak[1])} 次，占全天 {pct(hour_peak[2])}），"
        f"{hour_low[0]} 时最低（{num(hour_low[1])} 次），晚间为流量高峰，适合安排促销与推送。"
        f"用户 RFM 分层结果如下表，可用于差异化运营：", align="justify")
    if seg_rows:
        w.table(["用户分层", "用户数", "用户占比", "人均行为次数", "人均购买次数"], seg_rows,
                widths=[1.6, 1.2, 1.2, 1.4, 1.4], caption="表 7-2 用户 RFM 分层")
    w.image("shot_user.png", 5.7, "图 7-5 用户时段页面")
    w.p("7.7 面向主题的分析汇总", bold=True, size=11)
    w.p("以上分析按四个主题域组织，每个主题域对应明确的 DWS/ADS 支撑表与看板页面，并共享一致性维度以支持跨主题关联：", align="justify")
    w.image("subject_marts.png", 6.0, "图 7-6 四大主题域与 DWS/ADS 支撑表")
    w.table(["主题域", "分析结论摘要", "支撑表"],
            [["用户主题", f"活跃用户 {num(uv_total)} 人，购买用户 {num(buyer_uv_total)} 人，复购率 {pct(rep[2])}，次日留存率 {pct(ret_rate)}；RFM 分层用于差异化运营", "ads.user_segment、repurchase_summary、retention_daily"],
             ["商品主题", f"类目 {top_cat[0]} PV 最高（{num(top_cat[1])} 次，占 {pct(top_cat[4])}），商品 {top_item[0]} 购买 {num(top_item[3])} 次；加购未购商品可定向召回", "ads.category_kpi、top_items、cart_no_buy_items"],
             ["流量主题", f"PV {num(pv_sum)} 次、行为 {num(beh_sum)} 次；{hour_peak[0]} 时为流量峰值（PV {num(hour_peak[1])}，占 {pct(hour_peak[2])}），{wd_peak[0]} 周访问最高", "ads.overview_daily、hour_trend、weekday_trend、behavior_mix"],
             ["转化主题", f"浏览→购买整体转化率 {funnel_rows[-1][4] if funnel_rows else '-'}（到达口径）；收藏、加购是转化提升的关键环节，类目间转化率存在分化", "ads.funnel_overall、funnel_daily、category_kpi"]],
            widths=[0.85, 3.3, 2.4], caption="表 7-3 面向主题的分析结论汇总")
    w.p("跨主题分析示例（均由一致性维度键关联）：流量×转化——各小时/星期的 PV 与购买用户数、转化率；商品×转化——类目 PV 与转化率对比识别“高流量低转化”类目；"
        "用户×商品——按 dim_user.user_segment 关联事实表与 dim_category 分析各分层偏好类目。可执行查询见 sql/50_subject_analysis_examples.sql。", align="justify")
    w.p("7.8 分析结论与运营建议", bold=True, size=11)
    w.bullet("流量集中在晚间与特定星期，建议将营销资源向高峰时段倾斜，提高曝光转化效率；")
    w.bullet("浏览→收藏→加购→购买逐层流失，收藏与加购环节是转化提升的关键抓手，可针对加购未购商品做定向优惠券召回；")
    w.bullet("复购用户占比较低时，应加强会员体系与二次触达；高价值买家应重点维护；")
    w.bullet("头部类目贡献主要 PV，但转化率差异明显，应结合“高流量低转化”类目做详情页与价格优化。")

    # ============================================================
    # 8 结语
    # ============================================================
    w = A("8.")
    w.p("本项目围绕淘宝用户行为日志，完成了从数据获取、预处理、分层建模、ETL 加工、质量校验到可视化分析的完整闭环。"
        "系统按 ODS-DWD-DWS-ADS 四层组织数据；按 Kimball 四步法设计与实现事务事实表，用总线矩阵与一致性维度保证口径一致："
        "星型模型落地在 DWD，DWS 按用户、商品、流量、转化四个主题域派生聚合事实，ADS 面向看板输出 KPI 与多维指标，"
        "看板覆盖四个主题域并支持交互下钻，满足了企业离线决策分析的基本需求。", align="justify")
    w.p("项目仍存在一些局限：① 使用公开数据子集，未覆盖全量生产数据；② 采用全量重跑，尚未实现按日增量与调度平台集成；"
        "③ 未引入实时链路。后续可从三方面改进：引入 Airflow/调度器实现每日增量；按日期对事实表分区以降低扫描成本；"
        "接入 Flink/Kafka 构建实时漏斗与实时大屏。", align="justify")
    w.p("通过本次实践，小组成员掌握了维度建模方法、分层数仓设计、批量 ETL 开发、数据质量治理与可视化分析的全流程能力。",
        align="justify")

    # 删除哨兵
    sentinel._p.getparent().remove(sentinel._p)

    doc.save(str(OUT))
    print(f"报告已生成: {OUT}")
    print(f"  行数={rows_total}, 用户={users_total}, 漏斗={len(funnel_rows)} 环节, KPI={len(kpi_rows)} 项")


if __name__ == "__main__":
    build()
