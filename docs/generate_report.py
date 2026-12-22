"""Build the course report from its retained template and verified ETL exports."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from datetime import datetime

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "dashboard/data"
IMAGES = ROOT / "docs/images"
TEMPLATE = ROOT / "期末大作业文档模版.docx"
OUT = ROOT / "docs/淘宝用户行为离线数据仓库_期末大作业.docx"


def read_json(path):
    if not path.is_file():
        raise FileNotFoundError(f"缺少 {path}；请先运行 etl/run_all.py 并导出数据")
    return json.loads(path.read_text(encoding="utf-8"))


def audit_file(name):
    local = ROOT / "data" / name
    return local if local.is_file() else ROOT / "docs/verification" / name


def num(value):
    return f"{int(value):,}"


def pct(value):
    return f"{float(value) * 100:.2f}%"


class Writer:
    def __init__(self, doc, anchor):
        self.doc, self.anchor = doc, anchor
        section = doc.sections[-1]
        self.width = (section.page_width - section.left_margin - section.right_margin) / 914400

    def p(self, text, bold=False, size=11, align=None, keep=False):
        paragraph = self.doc.add_paragraph()
        self.anchor.addprevious(paragraph._p)
        paragraph.paragraph_format.line_spacing = 1.5
        paragraph.paragraph_format.space_after = Pt(5)
        paragraph.paragraph_format.keep_with_next = keep
        paragraph.paragraph_format.widow_control = True
        grid = OxmlElement("w:snapToGrid")
        grid.set(qn("w:val"), "0")
        paragraph._p.get_or_add_pPr().append(grid)
        if align is not None:
            paragraph.alignment = align
        else:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            paragraph.paragraph_format.first_line_indent = Pt(22)
        run = paragraph.add_run(str(text))
        run.bold = bold
        run.font.size = Pt(size)
        run.font.name = "Times New Roman"
        run.font.color.rgb = RGBColor(0, 0, 0)
        run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "宋体")
        return paragraph

    def sub(self, text):
        paragraph = self.p(text, bold=True, keep=True)
        paragraph.paragraph_format.first_line_indent = Pt(0)
        paragraph.paragraph_format.space_before = Pt(8)
        return paragraph

    def table(self, caption, headers, rows, weights=None):
        self.p(caption, size=9, keep=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        table = self.doc.add_table(rows=1, cols=len(headers))
        self.anchor.addprevious(table._tbl)
        table.style = self.doc.tables[0].style
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        weights = weights or [1] * len(headers)
        widths = [self.width * weight / sum(weights) for weight in weights]
        for column, width in zip(table.columns, widths):
            column.width = Inches(width)
        for row, values in [(table.rows[0], headers)] + [(table.add_row(), values) for values in rows]:
            for cell, value, width in zip(row.cells, values, widths):
                cell.width = Inches(width)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                paragraph = cell.paragraphs[0]
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                paragraph.paragraph_format.line_spacing = 1.15
                paragraph.paragraph_format.space_after = Pt(3)
                paragraph.paragraph_format.space_before = Pt(3)
                grid = OxmlElement("w:snapToGrid")
                grid.set(qn("w:val"), "0")
                paragraph._p.get_or_add_pPr().append(grid)
                run = paragraph.add_run(str(value))
                run.font.name = "Times New Roman"
                run.font.size = Pt(9.5)
                run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "宋体")
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        header_props = table.rows[0]._tr.get_or_add_trPr()
        header_props.append(OxmlElement("w:tblHeader"))
        for cell in table.rows[0].cells:
            for run in cell.paragraphs[0].runs:
                run.bold = True
        return table

    def image(self, filename, caption, width=None):
        path = IMAGES / filename
        if not path.is_file():
            raise FileNotFoundError(f"缺少报告插图: {path}")
        paragraph = self.doc.add_paragraph()
        self.anchor.addprevious(paragraph._p)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.keep_with_next = True
        with Image.open(path) as picture:
            natural_width, natural_height = picture.size
        fitted_width = min(width or self.width, 4.6 * natural_width / natural_height)
        paragraph.add_run().add_picture(str(path), width=Inches(fitted_width))
        self.p(caption, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)

    def code(self, text):
        paragraph = self.p(text, size=8.5, align=WD_ALIGN_PARAGRAPH.LEFT)
        paragraph.paragraph_format.line_spacing = 1.1
        paragraph.paragraph_format.keep_together = True
        paragraph.paragraph_format.first_line_indent = Pt(0)
        paragraph.runs[0].font.name = "Consolas"


def completed_run():
    paths = list((ROOT / "logs").glob("etl_run_*.log"))
    paths += list((ROOT / "docs/verification").glob("etl_run_*.log"))
    for path in sorted(paths, key=lambda path: path.name, reverse=True):
        text = path.read_text(encoding="utf-8")
        if "全部完成" not in text:
            continue
        times = re.findall(r"^\[(\d{2}:\d{2}:\d{2})\]", text, flags=re.M)
        seconds = (datetime.strptime(times[-1], "%H:%M:%S") - datetime.strptime(times[0], "%H:%M:%S")).total_seconds()
        if seconds < 0:
            seconds += 86400
        phases = []
        current = None
        for line in text.splitlines():
            started = re.search(r"\] 运行 (.+)$", line)
            if started:
                current = started.group(1)
            finished = re.search(r"\] 完成 .+?（([\d.]+)s）", line)
            if finished and current:
                phases.append((current.split()[-1], finished.group(1)))
                current = None
        return path.name, seconds, phases
    raise FileNotFoundError("没有完整成功的 ETL 日志；请先运行 etl/run_all.py")


def build(output=OUT, template=TEMPLATE):
    original_hash = hashlib.sha256(template.read_bytes()).hexdigest()
    project = read_json(ROOT / "project.json")
    profile = read_json(audit_file("data_profile.json"))
    quality = read_json(ROOT / "logs/quality_report.json")
    source = read_json(audit_file("taobao_behavior_sample.source.json"))
    exports = {name: read_json(DATA / f"{name}.json") for name in [
        "meta", "overview", "layer_counts", "kpi_dict", "funnel_overall",
        "funnel_daily", "retention", "repurchase_summary", "repurchase_dist",
        "user_segment", "activity_dist", "category_kpi", "top_items", "hour_trend", "weekday_trend",
        "cross_theme",
    ]}
    if quality["failed"] or quality["passed"] != quality["total_checks"]:
        raise ValueError("质量检查未全部通过，不能据此生成通过验收的报告")
    if quality.get("source_sha256") != source["sha256"]:
        raise ValueError("质量报告与数据来源的 SHA-256 不一致")
    overview = exports["overview"]
    if sum(row["behavior_cnt"] for row in overview) != profile["dwd_accepted_behavior_count"]:
        raise ValueError("看板导出数据与源文件审计不一致")
    run_name, elapsed, phases = completed_run()
    layers = {row["table"]: row["rows"] for row in exports["layer_counts"]}
    counts = {layer: sum(row["layer"] == layer for row in exports["layer_counts"]) for layer in ["ODS", "DWD", "DWS", "ADS"]}
    kpis = {row["kpi_code"]: row for row in exports["kpi_dict"]}
    fact_count = layers["dwd.fact_user_behavior"]
    total = profile["rows_kept"]
    weighted_ret = sum(row["next_day_active_uv"] for row in exports["retention"]) / sum(row["active_uv"] for row in exports["retention"])
    rep = exports["repurchase_summary"][0]
    top_day = max(overview, key=lambda row: row["pv_cnt"])
    top_hour = max(exports["hour_trend"], key=lambda row: row["pv_cnt"])
    top_category = exports["category_kpi"][0]
    top_item = exports["top_items"][0]
    daily_dec12 = next(row for row in exports["funnel_daily"] if row["dt"].startswith("2014-12-12"))

    doc = Document(template)
    title = doc.paragraphs[0]
    title.runs[0].text = project["title"]
    for run in title.runs[1:]:
        run.text = ""
    for row, member in zip(doc.tables[0].rows[1:], project["members"]):
        row.cells[0].text = member["name"] + "\n学号：" + member["student_id"]
        row.cells[1].text = member["role"]
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.core_properties.title = project["title"]
    doc.core_properties.author = "、".join(member["name"] for member in project["members"])
    doc.core_properties.subject = "数据仓库期末课程设计"
    headings = [paragraph for paragraph in doc.paragraphs if re.match(r"^[1-8]\.", paragraph.text)]
    sentinel = doc.add_paragraph()
    keys = [paragraph.text for paragraph in headings]

    def section(prefix):
        index = next(i for i, text in enumerate(keys) if text.startswith(prefix))
        anchor = headings[index + 1]._p if index + 1 < len(headings) else sentinel._p
        return Writer(doc, anchor)

    w = section("1.")
    w.p("淘宝移动端的浏览、收藏、加购和购买日志可以反映用户的活跃程度、商品关注度及购买行为。直接查询原始日志会重复处理相同字段，且不同报表容易出现人数、次数和时间范围混用。为此，本项目围绕电商运营分析，设计并实现一个离线用户行为数仓系统。")
    w.p(f"项目使用公开镜像中的淘宝移动端用户行为日志，覆盖 2014 年 11 月 18 日至 12 月 18 日，共 {num(total)} 条原始记录、{num(profile['unique_users'])} 名用户、{num(profile['unique_items'])} 个商品和 {num(profile['unique_categories'])} 个类目。数据为历史脱敏样本，结论仅针对该样本，不外推至当前淘宝全量业务。")
    w.p("建设过程采用 Kimball 维度建模的业务过程、粒度、维度和事实四项决策，并按 ODS、DWD、DWS、ADS 组织数据，形成数据获取、预处理、分层计算、质量校验及可视化分析的完整流程。[1][2][3]")

    w = section("2.")
    w.sub("2.1 业务需求与分析主题")
    w.p("面向平台管理、流量运营、用户运营和商品运营，系统回答访问规模如何变化、各类行为覆盖多少用户、用户是否次日回访、哪些商品与类目值得关注，以及一天中何时更活跃等问题。分析需求必须受原始字段约束：没有订单号、价格、金额和退款记录，因此不计算 GMV、利润、退款率或标准的金额型 RFM。")
    w.table("表 2-1 分析需求与输出", ["分析主题", "业务问题", "输出指标"], [
        ["流量行为", "每天访问和购买规模如何变化", "PV、UV、购买用户、行为次数"],
        ["行为到达", "哪些浏览用户达到收藏、加购或购买层级", "区间去重人数、嵌套到达比例"],
        ["留存复购", "用户是否回来、是否多次出现购买行为", "加权次日留存、购买日志复购率"],
        ["商品类目", "关注和购买集中在哪些商品与类目", "TopN、购买/浏览次数比、加购未购"],
        ["用户时段", "用户活跃程度和时段分布如何", "行为分层、活跃天数、24 小时分布"],
    ], [1, 2, 2])
    w.sub("2.2 面向主题的分析设计")
    w.p("按照 Kimball 面向主题的思想，系统不按源表或功能模块堆叠汇总表，而是按业务问题组织为用户、商品、流量、转化四个主题域；每个主题域有明确的业务问题、DWS 主题汇总表、ADS 应用指标表与看板页面，并通过一致性维度支持跨主题分析。", keep=True)
    w.table("表 2-2 四个主题域与支撑表", ["主题域", "核心业务问题", "DWS 支撑表", "ADS 支撑表"], [
        ["用户主题", "是否回访、是否复购、价值如何分层", "user_day_agg、user_period_agg", "retention_daily、repurchase_*、user_segment、buyer_level_dist"],
        ["商品主题", "商品/类目表现、加购未购", "item_day_agg、category_day_agg、cart_abandon_item_agg", "top_items、category_kpi、category_top_items、cart_no_buy_items"],
        ["流量主题", "访问规模、行为构成、24 小时与星期节律", "hour_behavior_agg、hour_agg、weekday_agg", "overview_daily、hour_trend、weekday_trend、behavior_mix"],
        ["转化主题", "浏览到购买各环节到达人数与转化", "funnel_day_agg、user_period_agg", "funnel_overall、funnel_daily、category_kpi"],
    ], [0.8, 1.5, 1.6, 2.0])
    w.image("subject_marts.png", "图 2-1 面向主题的分析：四大主题域与 DWS/ADS 支撑表")
    w.p("四个主题域共享 dim_date、dim_hour、dim_behavior、dim_user、dim_item、dim_category 六个一致性维度，因此可以在同一口径下做跨主题分析，例如流量×转化（时段购买率）、商品×转化（高流量低转化类目）、用户×商品（不同人群偏好类目）。跨主题页与 sql/50_subject_analysis_examples.sql 给出可复核结果。")
    w.sub("2.3 功能与非功能需求")
    w.p("功能上，系统应支持真实数据获取、字段校验、原始日志落地、维度与事实建模、主题汇总、统一 KPI、分层对账及交互看板。看板应提供日期筛选和类目下钻；筛选后的行为到达人数必须按用户在所选区间重新去重，不能把每日 UV 简单相加。")
    w.p("非功能上，优先保证口径准确、来源可追溯、脚本可重复执行和路径可迁移。数据库连接统一读取环境变量，脚本失败即停止。当前系统采用人工触发的离线全量批处理，未实现每日增量调度；静态看板的交互响应与数据库离线加工耗时分别评价。")

    w = section("3.")
    w.sub("3.1 事实表设计：Kimball 四步法")
    w.p("事实表设计按 Kimball 四步法顺序推导，不凭经验想当然：① 选择业务过程；② 声明粒度；③ 确定维度；④ 确定事实。先定粒度再定维度与度量，避免“一行代表什么”含糊。[1][2]", keep=True)
    w.table("表 3-1 Kimball 四步法推导", ["步骤", "推导内容", "本项目结论"], [
        ["① 选择业务过程", "源数据只有行为日志，无订单、支付、退款、物流", "业务过程 = 用户浏览/收藏/加购/购买商品；四类行为共享粒度与维度，合并为一张事务事实表，由 dim_behavior 区分"],
        ["② 声明粒度", "源时间精确到小时，同小时可能多次操作", "粒度 = 用户 × 商品 × 类目 × 行为 × 北京时间小时（六元组去重后一行），behavior_cnt 保留原始记录次数"],
        ["③ 确定维度", "日期、小时、行为、用户、商品、类目；地理哈希缺失约 68% 且语义未知", "6 个一致性维度；用户/商品/类目为行为回灌画像维度，无 SCD"],
        ["④ 确定事实", "无金额、数量、订单号，唯一可度量的业务事实是行为次数", "度量 = behavior_cnt，可加；UV、比率等不可加指标在 DWS/ADS 按目标粒度重算"],
    ], [0.9, 1.8, 2.6])
    w.sub("3.2 事实表类型选型")
    w.table("表 3-2 事实表类型比较与选型", ["事实表类型", "一行代表", "适用场景", "本项目结论"], [
        ["事务事实表", "某一时刻发生的一次业务事件", "事件日志、可加度量、任意维度组合", "采用：dwd.fact_user_behavior 为事务事实表"],
        ["周期快照事实表", "实体在固定周期末的累计状态", "库存、余额、日/月累计", "不单独建 DWD 快照表；DWS 日/周期汇总表是事务事实的派生聚合，避免双重计数"],
        ["累积快照事实表", "流程实例的多个里程碑", "订单下单→支付→发货→签收→退款", "不适用：无订单号与流程节点字段"],
    ], [0.9, 1.2, 1.3, 2.3])
    w.sub("3.3 业务过程与事实粒度")
    w.p("业务过程包括浏览、收藏、加购和购买，四类记录共享相同的来源字段和小时精度，因此以行为类型维度区分并存储在同一事实表。建模首先声明一行代表“用户 × 商品 × 类目 × 行为 × 北京时间小时”的原始记录计数，再确定维度与度量。[1]")
    w.p(f"源时间只精确到小时。同一用户在一小时内多次浏览同一商品，既可能是正常多次操作，也可能含重复上报；源数据没有事件唯一标识，无法判定。DWD 将 {num(total)} 条记录合并为 {num(fact_count)} 个小时粒度组合，behavior_cnt 保留每个组合的原始记录次数。约 {pct(1-fact_count/total)} 的行数压缩不能解释为已识别出同等比例的错误重复数据。")
    w.sub("3.4 概念结构：总线矩阵，不使用数据库 E-R 图")
    w.p("数据仓库概念结构用总线矩阵（业务过程 × 一致性维度）和维度—事实关系表达，不使用数据库 E-R 图：E-R 图面向关系数据库/3NF，描述实体属性与联系基数，属于数据库概念/逻辑表示，字段类型与主外键应留给逻辑/物理设计。", keep=True)
    w.image("bus_matrix.png", "图 3-1 总线矩阵（业务过程 × 一致性维度）")
    w.sub("3.5 逻辑结构与维度度量")
    w.p("逻辑结构用星型模型表达：事实表列出指向 6 张维度表的维度外键、退化属性（event_ts、event_time、dt）与可加度量 behavior_cnt；user_id、item_id、category_id 等是维度外键而非退化维度。维度属性留在 dim_* 表中，画像计数/评分不是事实度量，不能累加求行为总量。", keep=True)
    w.table("表 3-4 一致性维度", ["维度", "关键属性", "设计说明"], [
        ["日期", "date_key、日期、年月日、星期", "北京时间日历属性"],
        ["小时", "hour_key、时段、高峰标记", "0—23 小时"],
        ["行为", "behavior_code、名称、层级", "pv、fav、cart、buy"],
        ["用户", "user_id、活跃与购买统计、分层", "脱敏自然键、周期行为画像"],
        ["商品", "item_id、类目、行为规模", "脱敏自然键，不含价格或商品名称"],
        ["类目", "category_id、商品数、行为规模", "脱敏类目编号，不推测真实类目名称"],
    ], [0.7, 2.0, 2.3])
    w.p("唯一可加的基础度量为 behavior_cnt，按行为类型求和可得到浏览、收藏、加购和购买日志次数。UV 和比例属于需按目标分析粒度重新计算的指标。当前单源、固定历史区间采用自然键作维度主键；没有维度历史版本和 SCD，引用完整性通过质量检查验证。[1][4]")
    w.image("star_schema.png", "图 3-2 DWD 星型模型：事务事实表 + 6 一致性维度")
    w.sub("3.6 星型模型与 ODS-DWD-DWS-ADS 分层的关系")
    w.p("星型模型是“建模方法”（回答事实表与维度表如何组织），ODS-DWD-DWS-ADS 是“数据加工架构”（回答数据如何从原始日志流转为指标），二者正交，星型模型不是第五层：", keep=True)
    w.table("表 3-3 星型模型与分层架构的逐层对应", ["层", "职责", "与星型模型的关系"], [
        ["ODS", "原样保留六字段原文", "不套用星型模型，结构跟随源系统，含重复与未映射编码"],
        ["DWD", "清洗、映射、小时合并与计数", "星型模型落地层：1 张事务事实表 + 6 张一致性维度表"],
        ["DWS", "按主题域轻度汇总", "基于星型模型的派生聚合事实层：以 DWD 事实为唯一来源，按日/周期聚合，复用一致性维度键，不另建维表"],
        ["ADS", "面向看板的指标宽表", "基于星型模型的应用宽表层：预计算比率、TopN、分桶，可冗余少量维度属性，口径可追溯到同一星型模型"],
    ], [0.5, 1.6, 3.4])

    w = section("4.")
    w.sub("4.1 分层逻辑结构")
    w.table("表 4-1 分层职责与表数量", ["层", "表数", "主要对象与职责"], [
        ["ODS", counts["ODS"], "原始六字段行为表、ETL 装载日志表"],
        ["DWD", counts["DWD"], "1 张小时粒度行为事实表、6 张维度表"],
        ["DWS", counts["DWS"], "用户、商品、类目、时段的日及全周期汇总"],
        ["ADS", counts["ADS"], "大盘、行为到达、留存、复购、排行和 KPI 字典"],
    ], [0.6, 0.5, 3.9])
    w.sub("4.2 原始表与事实表")
    w.table("表 4-2 ODS 原始字段", ["字段", "类型", "含义"], [
        ["user_id / item_id", "BIGINT", "脱敏用户和商品编号"],
        ["behavior_type", "TINYINT", "1 浏览、2 收藏、3 加购、4 购买"],
        ["user_geohash", "NVARCHAR(20)", "地理哈希，可缺失"],
        ["item_category", "BIGINT", "脱敏商品类目编号"],
        ["event_time_text", "NVARCHAR(20)", "原始北京时间文本，精确到小时"],
    ], [1.7, 1.1, 2.2])
    w.table("表 4-3 DWD 行为事实表", ["字段", "类型", "逻辑含义"], [
        ["user_id / item_id / category_id", "BIGINT", "用户、商品、类目维度引用"],
        ["behavior_code", "VARCHAR(10)", "pv、fav、cart、buy"],
        ["event_ts", "BIGINT", "由源时间解析的 Unix 秒数，仍仅有小时精度"],
        ["event_time / dt", "DATETIME2 / DATE", "北京时间小时及日期"],
        ["date_key / hour_key", "INT / TINYINT", "日期键与小时键"],
        ["behavior_cnt", "INT", "该小时粒度组合的原始记录次数"],
    ], [1.7, 1.1, 2.2])
    w.sub("4.3 汇总表及数据依赖")
    w.p("DWS 的 user_day_agg、item_day_agg、category_day_agg 和 hour_behavior_agg 分别按用户日、商品日、类目日、日期小时行为汇总；funnel_day_agg 保存日行为到达人数。user_period_agg、item_period_agg、category_period_agg、hour_agg、weekday_agg、behavior_period_agg 和 cart_abandon_item_agg 提供全周期与专项汇总，共 12 张表。")
    w.p("用户、商品及类目维度的画像属性来自 DWS 周期汇总，因此实际执行顺序为 DWD 基础时间与行为维度、DWD 事实、DWS、画像维度回灌、ADS。此依赖不是循环计算：DWS 从事实表直接汇总，画像维度在 ADS 分析前完成加载。")

    w = section("5.")
    w.sub("5.1 部署与存储")
    runtime = exports["meta"].get("runtime", {})
    w.table("表 5-1 本次运行环境", ["组件", "实际环境或用途"], [
        ["操作系统", runtime.get("platform", "Windows")],
        ["数据库", "SQL Server " + runtime.get("sql_server", "2019") + "，Windows 身份认证"],
        ["Python", runtime.get("python", "3") + "，pyodbc、标准库负责离线流程"],
        ["数据库驱动", runtime.get("odbc_driver", "ODBC Driver 17 for SQL Server")],
        ["可视化", "本地 ECharts、原生 HTML/CSS/JavaScript"],
        ["报告", "python-docx，复用课程模板，读取已校验导出数据"],
    ], [1, 4])
    w.p("物理上在 taobao_dw 数据库内以四个 Schema 隔离分层。ODS 采用 BULK INSERT、TABLOCK 与每批 1,000,000 行的批量装载参数。DWD 事实表使用聚集列存储索引，以支持全表聚合扫描；维度表以自然键为主键，DWS 与 ADS 按各自业务粒度设置主键或索引。")
    w.p("当前数据为固定 31 天区间，不建立物理分区和增量水位。重跑会清空或重建相应业务表，再按固定依赖加载；装载日志和运行时间属于审计信息，不要求重复运行完全相同。数据库服务账户需要读取项目 data 目录中的 CSV。")
    w.sub("5.2 可迁移性与性能验证")
    w.p("DW_SERVER、DW_DATABASE、DW_ODBC_DRIVER 统一控制连接；SQL 文件执行器会将初始化和各脚本中的默认数据库名称替换为配置值。文件路径相对项目根目录计算，报告模板也从项目内读取，不依赖原作者的个人路径。")
    w.p(f"本机完整运行记录为 logs/{run_name}，从开始到导出完成耗时约 {elapsed:.0f} 秒。该时间包括缓存 ZIP 校验、预处理、数据库重建与装载、分层计算、质检和导出，不包含首次公网下载耗时。此前的分步运行与此次完整重跑均使用同一真实数据，关键 KPI、到达人数、用户分层和活跃天数分布用于重复性核对。")
    w.table("表 5-2 本次主要阶段耗时", ["执行阶段", "耗时（秒）"], [[name, seconds] for name, seconds in phases if any(key in name for key in ["prepare", "load_ods", "21_dwd", "31_dws", "22_dwd", "41_ads", "quality", "export"])], [4, 1])

    w = section("6.")
    w.p("本章按开发工具、数据来源、ETL、数据分层与 KPI 说明具体实现。实现结果与后续看板、报告均来自同一次经过质量检查的数据导出，不使用手工填写的业务指标。")

    w = section("6.1")
    w.p("Python 负责数据下载、ZIP 校验、格式规范化、流程编排、质量检查和 JSON 导出；SQL Server 执行 T-SQL 分层加工；ECharts 在浏览器中读取 bundle.js 并渲染静态看板。数据库驱动和数据处理依赖列入 requirements.txt，浏览器回归测试依赖列入 requirements-dev.txt。")
    w.code("python -m venv .venv\n.venv\\Scripts\\python -m pip install -r requirements-dev.txt\n.venv\\Scripts\\python -m playwright install chromium\n.venv\\Scripts\\python etl/run_all.py\n.venv\\Scripts\\python -m unittest discover -s tests -v")

    w = section("6.2")
    w.p("数据文件来自 Kaggle 公开镜像 yijiajia/taobao-userbehavior 的固定版本 1，镜像内容标识为 tianchi_mobile_recommend_train_user。报告记录的是获取渠道与可校验文件，不把镜像标签视为已经独立验证原始采集真实性的充分证据。[5]")
    w.p("下载地址：" + source["source_url"])
    w.p(f"压缩包字节数：{num(source['bytes'])}；已通过 ZIP 成员 CRC 检查。来源审计位于 data/taobao_behavior_sample.source.json，文件 SHA-256 为：", keep=True)
    w.code(source["sha256"])
    w.p(f"预处理共读取 {num(profile['rows_read'])} 行，ODS 接收 {num(profile['rows_kept'])} 行，格式或值异常剔除 {sum(profile['invalid_rows'].values())} 行；DWD 条件剔除 {profile['dwd_rejected_rows']} 行。源时间范围为 {profile['min_time_utc8']} 至 {profile['max_time_utc8']}，按北京时间解释，不将其直接作为 UTC 时间。")
    w.table("表 6-1 数据探查结果", ["项目", "实测结果"], [
        ["用户 / 商品 / 类目", f"{num(profile['unique_users'])} / {num(profile['unique_items'])} / {num(profile['unique_categories'])}"],
        ["原始记录 / 小时粒度组合", f"{num(total)} / {num(fact_count)}"],
        ["浏览 / 收藏", f"{num(profile['behavior_rows']['1'])} / {num(profile['behavior_rows']['2'])}"],
        ["加购 / 购买", f"{num(profile['behavior_rows']['3'])} / {num(profile['behavior_rows']['4'])}"],
        ["地理哈希缺失", f"{num(profile['profile']['empty_user_geohash'])}（{pct(profile['profile']['empty_user_geohash']/total)}）"],
        ["非法行为 / 时间异常 / 时间越界", f"{profile['profile']['invalid_behavior_type']} / {profile['profile']['invalid_time']} / {profile['profile']['out_of_range_time']}"],
    ], [2, 3])
    w.p("地理哈希缺失比例较高且没有可靠地理维表，因此仅在 ODS 中保留，不构造地域标签。商品和类目只展示脱敏编号，不补造名称。")

    w = section("6.3")
    w.image("etl_flow.png", "图 6-1 离线 ETL 执行流程")
    for text in [
        "（1）下载与校验：探测远端真实长度，分片响应必须与 Range 匹配，拒绝 HTML 页面；拼接后校验 ZIP CRC 并记录 SHA-256。复用缓存时核对原来源、长度与哈希，不用新的 URL 覆盖旧文件的来源记录。",
        "（2）预处理：去除表头、统一换行与字段首尾空白，校验字段数量和数字类型；保留同小时多次行为，独立统计 DWD 入口将剔除的记录及原因。",
        "（3）ODS 装载：将六字段 CSV 批量装入原始表，写入装载行数、状态和耗时。ODS 保留原始行为编码和时间文本；贴源视图负责派生可供后续加工的时间戳。",
        "（4）DWD 加工：映射四类行为、检查 ID 与时间范围；按声明的小时粒度分组，以 COUNT(*) 写入 behavior_cnt，然后建立列存索引。",
        "（5）DWS 与维度回灌：计算用户、商品、类目、时段的日及周期汇总；基于最近活跃、活跃天数、购买次数进行评分，并以 user_id 打破并列排序，保证重复执行一致。",
        "（6）ADS 与导出：生成 17 张应用表、执行分层质量检查，再导出 JSON 和 bundle.js。浏览器自选区间的用户指标从用户日明细重新去重计算。",
    ]:
        w.p(text)
    w.sub("6.3.1 质量对账与失败处理")
    w.p(f"本次质量检查为 {quality['passed']}/{quality['total_checks']} 项通过，失败 {quality['failed']} 项。检查不仅比较数量大小，还要求“ODS 行数 = DWD 行为次数 + 经过审计的清洗剔除行数”；小时粒度合并只减少存储行数，不减少行为次数。还检查粒度唯一、六个维度引用、日期覆盖、活动分桶和留存字典口径。")
    w.table("表 6-2 本次质量检查结果", ["检查项", "结果"], [[check["name"], check["status"]] for check in quality["checks"]], [4, 1])

    w = section("6.4")
    w.image("architecture.png", "图 6-2 四层数仓架构")
    w.table("表 6-3 主要对象的实测行数", ["对象", "行数"], [
        [name, num(layers[name])] for name in [
            "ods.user_behavior_raw", "dwd.fact_user_behavior", "dwd.dim_user", "dwd.dim_item",
            "dwd.dim_category", "dws.user_day_agg", "dws.item_day_agg", "dws.category_day_agg",
            "dws.hour_behavior_agg", "ads.overview_daily", "ads.funnel_overall", "ads.user_activity_dist",
        ]
    ], [3.5, 1.5])
    w.p("看板的表数量由 sys.tables、sys.schemas 和 sys.partitions 枚举全部分层对象得到，不能把少数导出用于画图的表当作该层全部表。ODS 装载日志计入表数量，但不计入原始行为日志总数。")

    w = section("6.5")
    w.table("表 6-4 核心 KPI 口径", ["指标", "本次值", "定义"], [
        ["浏览次数 PV", num(kpis["pv_total"]["kpi_value"]), "pv 的 behavior_cnt 合计"],
        ["活跃用户 UV", num(kpis["uv_total"]["kpi_value"]), "周期内任意行为用户去重"],
        ["购买用户", num(kpis["buyer_uv"]["kpi_value"]), "周期内 buy 用户去重"],
        ["购买日志次数", num(kpis["buy_total"]["kpi_value"]), "buy 的 behavior_cnt 合计，不等于订单数"],
        ["用户购买率", pct(kpis["buyer_rate"]["kpi_value"]), "购买用户 / 活跃用户"],
        ["浏览用户购买覆盖率", pct(kpis["pv_to_buy"]["kpi_value"]), "同时浏览且购买用户 / 浏览用户"],
        ["加权次日留存率", pct(weighted_ret), "各观察日次日回访人数合计 / 当日活跃人数合计"],
        ["购买日志复购率", pct(rep["repurchase_rate"]), "购买日志次数≥2 的用户 / 购买用户"],
    ], [1.4, 0.9, 2.7])
    w.p("行为到达采用嵌套集合：浏览用户；有浏览且发生收藏、加购或购买的用户；有浏览且发生加购或购买的用户；有浏览且购买的用户。各层不要求同一商品，也不判断先后，因此不是顺序漏斗，不能解释为用户必然先收藏再加购。")
    w.p("用户分层的三个评分分别来自最近活跃日期、活跃天数和购买日志次数。购买次数不是金额，分层名称采用“高活跃高频买家”“活跃低频买家”等可由现有数据支撑的表述，不把这些结果称作标准金额型 RFM 或直接等同客户营收价值。")
    w.p("自选区间的类目与小时图基于日汇总，人数指标明确标为活跃人日、购买人日，加权日购买率为二者之比；全周期图使用 ADS 周期去重人数。这两种指标不能直接当成同一口径比较。商品购买/浏览次数比与用户购买率也属于不同指标。")

    w = section("7.")
    w.sub("7.1 看板实现与大盘分析")
    w.p("看板包含数仓概览、大盘概览、行为到达、留存复购、商品类目和用户时段六页。ECharts 与数据均保存在本地，直接打开 dashboard/index.html 即可查看，也可使用 Python 静态 HTTP 服务；日期筛选可通过输入框或 URL 参数指定。")
    w.p(f"全周期 PV 为 {num(kpis['pv_total']['kpi_value'])}，活跃用户 {num(kpis['uv_total']['kpi_value'])}，购买用户 {num(kpis['buyer_uv']['kpi_value'])}，用户购买率 {pct(kpis['buyer_rate']['kpi_value'])}。PV 最高的日期为 {str(top_day['dt'])[:10]}，PV {num(top_day['pv_cnt'])}，当日用户购买率 {pct(top_day['buyer_rate'])}。历史日志与活动日期的对应属于描述性发现，不能仅凭单一峰值作因果结论。")
    w.image("shot_dashboard.png", "图 7-1 本次数据导出后的大盘页面")
    w.sub("7.2 行为到达与日期筛选验证")
    w.table("表 7-1 全周期行为到达人数", ["层级", "用户数", "占浏览用户比例"], [[row["step_name"], num(row["user_cnt"]), pct(row["conv_from_first"])] for row in exports["funnel_overall"]], [2, 1, 2])
    w.p(f"选择 2014-12-12 单日时，页面应显示浏览 {num(daily_dec12['pv_uv'])} 人、收藏及更深 {num(daily_dec12['fav_uv'])} 人、加购及更深 {num(daily_dec12['cart_uv'])} 人、购买 {num(daily_dec12['buy_uv'])} 人，与 SQL 日报一致。跨日筛选按用户在区间内的行为重新聚合，不能继续显示全周期数据。")
    w.image("shot_funnel.png", "图 7-2 行为到达分析页面")
    w.sub("7.3 留存复购与活跃程度")
    w.p(f"全周期加权次日留存率为 {pct(weighted_ret)}；购买用户 {num(rep['buyer_uv'])} 人，其中购买日志次数不少于 2 次的用户 {num(rep['repurchase_uv'])} 人，复购率 {pct(rep['repurchase_rate'])}。由于购买行为没有订单号，同小时多条 buy 也无法识别是否同一订单，结果应按购买日志解释。")
    w.table("表 7-2 全周期活跃天数分布", ["活跃天数", "用户数", "比例"], [[row["active_days_bucket"], num(row["user_cnt"]), pct(row["user_ratio"])] for row in exports["activity_dist"]], [2, 1, 2])
    w.p("活跃天数明确区分 8—9、10—19 和 20 天及以上，避免将更长期活跃用户归入 8—9 天。针对 2014-11-18 至 2014-12-17 的独立回归检查，8—9 天活跃用户为 433 人，至少 10 天活跃用户为 8,576 人。")
    w.image("shot_retention.png", "图 7-3 次日留存趋势图")
    w.sub("7.4 商品类目与用户时段")
    w.p(f"全周期类目 #{top_category['category_id']} 的 PV 排名最高，为 {num(top_category['pv_cnt'])}；商品 #{top_item['item_id']} 位于购买次数排行首位，购买日志次数为 {num(top_item['buy_cnt'])}。类目柱条支持下钻查看候选 Top 商品，商品编号和类目编号均为脱敏值。")
    w.p("自选区间的商品与类目榜单基于导出的候选集重排，而非扫描全部商品；候选集来自日 TopN、全周期购买及加购阈值、头部类目商品。展示结果应解释为候选集内排名，不能保证任意筛选区间的全库精确 TopN。“加购未购”指区间内同用户同商品有加购而没有购买，不判断行为先后，不等同严格弃单率。")
    w.image("shot_product.png", "图 7-4 商品购买日志次数排行")
    w.p(f"24 小时汇总中，{top_hour['hour_key']} 时 PV 最高，为 {num(top_hour['pv_cnt'])}，占全天 PV {pct(top_hour['pv_share'])}。该结果可用于提出晚间投放实验的假设；是否能提升真实销售仍需额外的活动或实验数据验证。")
    w.table("表 7-3 活跃与购买行为分层", ["分层", "用户数", "占比", "人均购买日志次数"], [[row["segment_name"], num(row["user_cnt"]), pct(row["user_ratio"]), f"{row['avg_buy']:.2f}"] for row in exports["user_segment"]], [2, 0.8, 0.8, 1.4])
    w.image("shot_user.png", "图 7-5 用户行为分层图表")
    w.sub("7.5 跨主题分析")
    cross = exports["cross_theme"]
    seg_rows = sorted(cross["segments"], key=lambda r: (r["segment_order"], r["rn"]))
    top_by_seg = []
    for seg_order in sorted({r["segment_order"] for r in seg_rows}):
        rows = [r for r in seg_rows if r["segment_order"] == seg_order and r["rn"] == 1]
        if rows:
            r = rows[0]
            top_by_seg.append([r["user_segment"], "#" + str(r["category_id"]), num(r["behavior_cnt"]), pct(r["behavior_cnt"] / r["segment_total"] if r["segment_total"] else 0)])
    if top_by_seg:
        w.table("表 7-4 各用户人群互动最多的类目（跨主题：用户 × 商品）", ["用户分层", "首位类目", "互动次数", "占该组行为比例"], top_by_seg, [1.4, 0.8, 0.9, 1.0])
    low_cats = cross["categories"]
    if low_cats:
        r = low_cats[0]
        w.p(f"商品 × 转化：在全库 PV 前 100 类目中，筛选 PV 不低于均值、购买率低于均值的类目，购买率最低的是类目 #{r['category_id']}：PV {num(r['pv_cnt'])}，活跃用户 {num(r['uv'])}，购买用户 {num(r['buyer_uv'])}，购买率 {pct(r['buyer_rate'])}，低于前 100 类目等权均值 {pct(r['avg_rate'])}。该结果只提示继续下钻商品排查，不能据此归因于价格或页面质量。")
    hours = cross["hours"]
    if hours:
        top_h = max(hours, key=lambda r: r["pv_cnt"])
        top_br = max(hours, key=lambda r: r["buyer_rate"] or 0)
        w.p(f"流量 × 转化：按小时分别去重后，{top_h['hour_key']} 时 PV 最高（{num(top_h['pv_cnt'])}，购买率 {pct(top_h['buyer_rate'])}），购买率最高的是 {top_br['hour_key']} 时（{pct(top_br['buyer_rate'])}）。跨小时用户会重复出现，不能把 24 小时活跃人数相加当作全期人数。")
    w.p("跨主题分析固定使用全周期画像；三个结果集与 dashboard/index.html#cross 和 sql/50_subject_analysis_examples.sql 一致，可由数据库只读查询复核。")
    w.sub("7.6 功能验收")
    w.p("浏览器回归检查覆盖六页渲染、单日到达人数、活跃天数分桶和分层表数量。下载测试以独立的本地 HTTP Range 服务构造正常 ZIP 与 HTML 响应，检验完整性和来源缓存保护；这些仅为测试输入，不进入生产数据。数据库配置和审计文件缺失也有独立的失败场景检查。实际测试命令与质量报告保存在项目中，便于复验。")

    w = section("8.")
    w.p(f"本项目围绕电商用户行为，按 Kimball 四步法设计小时粒度事务事实表，以总线矩阵与 6 个一致性维度保证口径一致，完成 {counts['ODS']+counts['DWD']+counts['DWS']+counts['ADS']} 张分层表及静态分析看板。星型模型落地在 DWD，DWS 是用户、商品、流量、转化四个主题域的派生聚合事实，ADS 是面向看板的应用宽表；真实数据在本机完成全链路运行，{quality['passed']} 项质量检查全部通过。核心改进是使事实粒度、人数去重、分桶边界和业务解释一致，并以来源哈希、清洗审计和可重复执行脚本支撑报告中的数值。")
    w.p("项目边界包括：固定历史样本、单一脱敏来源、小时精度、没有订单与金额、无维度历史版本、无增量调度或实时链路。用户行为到达和购买日志复购不能替代严格的交易路径与订单分析；候选榜单和累计人日指标也具有明确适用范围。后续应先补充订单级、金额及更细时间粒度的数据，再考虑增量调度、分区和多源维度整合。")
    w.sub("参考文献与数据来源")
    for citation in [
        "[1] Kimball Group. Kimball Dimensional Modeling Techniques, 2013. Fundamental Concepts、Grain、Additive and Non-Additive Facts.",
        "[2] Kimball R., Ross M. The Data Warehouse Toolkit, 3rd Edition. Wiley, 2013.",
        "[3] 阿里巴巴数据技术及产品部. 大数据之路：阿里巴巴大数据实践. 电子工业出版社, 2017. 第 9.3 节模型设计.",
        "[4] Vaisman A., Zimányi E. Data Warehouse Systems: Design and Implementation, 2nd Edition. Springer, 2022. 第 10 章设计方法.",
        "[5] Kaggle. yijiajia/taobao-userbehavior, version 1. 获取记录及 SHA-256 见本报告第 6.2 节.",
        "[6] Inmon W. H. Building the Data Warehouse, 4th Edition. Wiley, 2005. 第 2 章数据仓库环境.",
    ]:
        w.p(citation, size=9)

    sentinel._p.getparent().remove(sentinel._p)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output)
    if hashlib.sha256(template.read_bytes()).hexdigest() != original_hash:
        raise RuntimeError("原始模板意外发生变化")
    print(f"报告已生成: {output}")
    print(f"来源 SHA-256: {source['sha256']}; 质量检查: {quality['passed']}/{quality['total_checks']}; ETL: {run_name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--template", type=Path, default=TEMPLATE)
    args = parser.parse_args()
    build(args.output, args.template)
