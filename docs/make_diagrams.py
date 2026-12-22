# -*- coding: utf-8 -*-
"""生成报告用示意图：分层架构、总线矩阵、星型模型、ETL 流程。"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

plt.rcParams["font.family"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

OUT = Path(__file__).resolve().parent / "images"
OUT.mkdir(parents=True, exist_ok=True)

NAVY, CYAN, BLUE, VIOLET, ORANGE, GREEN = "#0e1a2b", "#16c5d8", "#3b82f6", "#7c6cf6", "#f59e0b", "#10b981"
INK, MUTED = "#0f1b2d", "#6b7a90"


def box(ax, x, y, w, h, title, sub="", color=CYAN, fc="#ffffff", tc=INK, fs=11, sfs=8.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02",
                                linewidth=1.6, edgecolor=color, facecolor=fc))
    ax.text(x + w / 2, y + h * (0.62 if sub else 0.5), title, ha="center", va="center",
            fontsize=fs, fontweight="bold", color=tc)
    if sub:
        ax.text(x + w / 2, y + h * 0.27, sub, ha="center", va="center", fontsize=sfs, color=MUTED)


def arrow(ax, x1, y1, x2, y2, color=CYAN):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=16,
                                 linewidth=2, color=color, shrinkA=0, shrinkB=0))


def architecture():
    fig, ax = plt.subplots(figsize=(12, 5.2), dpi=170)
    ax.set_xlim(0, 11.3); ax.set_ylim(0, 4.3); ax.axis("off")
    steps = [
        ("数据源", "淘宝移动端行为\n阿里天池日志", "#5b6b80", "原始粒度（6 字段）"),
        ("ODS", "贴源层\n原文落库（非维度模型）", CYAN, "贴源·可追溯"),
        ("DWD", "明细层\n清洗·小时合并·星型模型", BLUE, "事务事实 + 6 一致性维度"),
        ("DWS", "汇总层\n按主题域派生聚合事实", VIOLET, "4 主题域·12 表"),
        ("ADS", "应用层\nKPI 宽表·看板", ORANGE, "应用宽表·17 表"),
    ]
    w, h, gap = 1.9, 1.5, 0.35
    x = 0.2
    for i, (t, s, c, lab) in enumerate(steps):
        box(ax, x, 1.35, w, h, t, s, color=c, fs=16, sfs=9.5)
        if i:
            arrow(ax, x - gap + 0.03, 2.1, x - 0.03, 2.1, color=c)
        ax.text(x + w / 2, 0.95, lab, ha="center", fontsize=9.5, color=MUTED)
        x += w + gap
    ax.text(5.6, 3.85, "淘宝用户行为数仓系统分层架构", ha="center",
            fontsize=17, fontweight="bold", color=NAVY)
    ax.text(5.6, 3.35, "星型模型落地在 DWD；DWS/ADS 是基于星型模型的派生汇总与应用层", ha="center",
            fontsize=10.5, color=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "architecture.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def bus_matrix():
    # Kimball 总线矩阵：行 = 业务过程，列 = 一致性维度
    processes = [
        ("用户浏览商品（pv）", "事务事实"),
        ("用户收藏商品（fav）", "事务事实"),
        ("用户加购商品（cart）", "事务事实"),
        ("用户购买商品（buy）", "事务事实"),
    ]
    dims = ["dim_date", "dim_hour", "dim_behavior", "dim_user", "dim_item", "dim_category"]
    m = {p: [1, 1, 1, 1, 1, 1] for p, _ in processes}
    fig, ax = plt.subplots(figsize=(10.4, 5.0), dpi=170)
    ax.axis("off")
    rowh, colw, x0, y0 = 0.62, 1.28, 2.55, 3.55
    for j, d in enumerate(dims):
        ax.text(x0 + j * colw + colw / 2, y0 + 0.36, d, ha="center", va="center",
                fontsize=9.5, fontweight="bold", color=NAVY)
    for i, (proc, _) in enumerate(processes):
        y = y0 - (i + 1) * rowh
        ax.text(x0 - 0.12, y + rowh / 2, proc, ha="right", va="center",
                fontsize=10.5, fontweight="bold", color=INK)
        for j in range(len(dims)):
            ax.add_patch(FancyBboxPatch((x0 + j * colw + 0.07, y + 0.06), colw - 0.14, rowh - 0.12,
                                        boxstyle="round,pad=0.01,rounding_size=0.01",
                                        facecolor="#e8fbfd" if m[proc][j] else "#f6f8fb",
                                        edgecolor="#dce7f2", linewidth=1))
            if m[proc][j]:
                ax.text(x0 + j * colw + colw / 2, y + rowh / 2, "√", ha="center", va="center",
                        fontsize=12, color=CYAN, fontweight="bold")
    ax.text(x0 + len(dims) * colw / 2, y0 + 0.95, "总线矩阵：业务过程 × 一致性维度",
            ha="center", fontsize=15, fontweight="bold", color=NAVY)
    ax.text(x0 + len(dims) * colw / 2, y0 - len(processes) * rowh - 0.38,
            "四个业务过程共享粒度与维度，落地为一张事务事实表 dwd.fact_user_behavior（由 dim_behavior 区分）；\n"
            "分析专题按主题域（用户/商品/流量/转化）映射到 DWS/ADS 支撑表。",
            ha="center", va="top", fontsize=9, color=MUTED)
    ax.set_xlim(0, x0 + len(dims) * colw + 0.2)
    ax.set_ylim(0.05, y0 + 1.2)
    fig.tight_layout()
    fig.savefig(OUT / "bus_matrix.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def subject_marts():
    # 面向主题的分析：四个主题域及其 DWS/ADS 支撑表
    domains = [
        ("用户主题", "留存 / 复购 / 行为分层 / 买家层级", "#16c5d8",
         ["dws.user_day_agg", "dws.user_period_agg", "dws.funnel_day_agg"],
         ["ads.retention_daily", "ads.repurchase_*", "ads.user_segment",
          "ads.buyer_level_dist", "ads.user_activity_dist"], "留存复购 / 用户时段"),
        ("商品主题", "商品/类目 TopN / 加购未购", "#3b82f6",
         ["dws.item_day_agg", "dws.item_period_agg", "dws.category_*_agg",
          "dws.cart_abandon_item_agg"],
         ["ads.top_items", "ads.category_kpi", "ads.category_top_items",
          "ads.cart_no_buy_items"], "商品类目"),
        ("流量主题", "PV/UV / 行为构成 / 时段节律", "#7c6cf6",
         ["dws.user_day_agg", "dws.hour_behavior_agg", "dws.hour_agg",
          "dws.weekday_agg", "dws.behavior_period_agg"],
         ["ads.overview_daily", "ads.hour_trend", "ads.weekday_trend",
          "ads.behavior_mix"], "大盘概览 / 用户时段"),
        ("转化主题", "浏览→收藏及更深→加购及更深→购买漏斗", "#f59e0b",
         ["dws.funnel_day_agg", "dws.user_period_agg", "dws.category_period_agg",
          "dws.cart_abandon_item_agg"],
         ["ads.funnel_overall", "ads.funnel_daily", "ads.category_kpi",
          "ads.cart_no_buy_items"], "转化漏斗 / 商品类目"),
    ]
    fig, ax = plt.subplots(figsize=(12.6, 6.0), dpi=170)
    ax.set_xlim(0, 12.6); ax.set_ylim(0, 6.0); ax.axis("off")
    w, gap, x = 2.85, 0.22, 0.3
    top, bottom = 5.25, 0.95
    for name, q, color, dws, ads, page in domains:
        ax.add_patch(FancyBboxPatch((x, bottom), w, top - bottom, boxstyle="round,pad=0.012,rounding_size=0.04",
                                    linewidth=1.8, edgecolor=color, facecolor="#ffffff"))
        ax.add_patch(FancyBboxPatch((x, top - 0.72), w, 0.72, boxstyle="round,pad=0.012,rounding_size=0.04",
                                    linewidth=1.8, edgecolor=color, facecolor="#f7fbff"))
        ax.text(x + w / 2, top - 0.28, name, ha="center", va="center", fontsize=13,
                fontweight="bold", color=INK)
        ax.text(x + w / 2, top - 0.56, q, ha="center", va="center", fontsize=8.0, color=MUTED)
        yy = top - 0.98
        ax.text(x + 0.15, yy, "DWS 主题汇总", fontsize=8.2, fontweight="bold", color=color)
        yy -= 0.24
        for t in dws:
            ax.text(x + 0.18, yy, "• " + t, fontsize=7.8, color=INK)
            yy -= 0.22
        yy -= 0.10
        ax.text(x + 0.15, yy, "ADS 应用指标", fontsize=8.2, fontweight="bold", color=color)
        yy -= 0.24
        for t in ads:
            ax.text(x + 0.18, yy, "• " + t, fontsize=7.8, color=INK)
            yy -= 0.22
        ax.text(x + w / 2, bottom + 0.14, "看板：" + page, ha="center", va="center",
                fontsize=8.0, color=MUTED)
        x += w + gap
    ax.text(6.3, 5.72, "面向主题的分析：四大主题域 × DWS/ADS 支撑表", ha="center",
            fontsize=15, fontweight="bold", color=NAVY)
    ax.text(6.3, 0.52,
            "公共一致性维度（跨主题复用）：dim_date · dim_hour · dim_behavior · dim_user · dim_item · dim_category",
            ha="center", fontsize=9.2, color=INK)
    ax.text(6.3, 0.20,
            "说明：一张表可服务多个主题域；所有主题共享同一套一致性维度，支持跨主题关联分析（如流量×转化、商品×转化、用户×商品）。",
            ha="center", fontsize=8.4, color=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "subject_marts.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def star_schema():
    fig, ax = plt.subplots(figsize=(10, 6), dpi=170)
    ax.set_xlim(0, 10); ax.set_ylim(-0.75, 6); ax.axis("off")
    dims = [
        (0.45, 4.55, 2.35, 0.95, "dim_date", "日期维"),
        (0.45, 0.45, 2.35, 0.95, "dim_hour", "小时维"),
        (3.55, 0.35, 2.35, 0.95, "dim_behavior", "行为类型维"),
        (4.15, 4.75, 1.70, 0.80, "dim_category", "类目维"),
        (7.20, 4.55, 2.35, 0.95, "dim_user", "用户维（行为画像）"),
        (7.20, 0.45, 2.35, 0.95, "dim_item", "商品维"),
    ]
    c = (5.0, 3.0)
    for x, y, w, h, t, s in dims:
        p = (x + w / 2, y + h / 2)
        arrow(ax, p[0], p[1], c[0] + (0.15 if p[0] < c[0] else -0.15),
              c[1] + (0.1 if p[1] < c[1] else -0.1), color="#b8c7d9")
    box(ax, 3.65, 2.35, 2.7, 1.3, "fact_user_behavior", "行为事实表（事务粒度）",
        color=ORANGE, fs=12, sfs=8.5)
    for x, y, w, h, t, s in dims:
        box(ax, x, y, w, h, t, s, color=BLUE, fs=11, sfs=8.5)
    ax.text(5, 5.85, "DWD 星型模型（事务事实表 + 6 一致性维度）", ha="center",
            fontsize=15, fontweight="bold", color=NAVY)
    ax.text(5, -0.10, "粒度：用户 × 商品 × 类目 × 行为 × 北京时间小时  |  度量：behavior_cnt（同小时原始记录次数，可加）  |  退化属性：event_ts、event_time、dt",
            ha="center", fontsize=8.6, color=MUTED)
    ax.text(5, -0.34, "维度外键：user_id / item_id / category_id / date_key / hour_key / behavior_code",
            ha="center", fontsize=8.6, color=MUTED)
    ax.text(5, -0.60, "星型模型是建模方法，落地在 DWD 层；DWS 为其上的派生聚合事实，ADS 为应用宽表",
            ha="center", fontsize=8.8, color=INK)
    fig.tight_layout()
    fig.savefig(OUT / "star_schema.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def etl_flow():
    steps = [
        ("① 数据获取", "Kaggle 镜像分片并行下载\nzip 完整性校验", CYAN),
        ("② 数据预处理", "解压·字段校验·类型校验\nCRLF→LF·生成审计 Profile", GREEN),
        ("③ ODS 装载", "BULK INSERT 导入\n原始 6 字段原样落地", CYAN),
        ("④ DWD 加工", "时区还原·小时合并\n维度关联·星型建模", BLUE),
        ("⑤ DWS 汇总", "用户/商品/类目/时段\n主题轻聚合", VIOLET),
        ("⑥ ADS 应用", "KPI 宽表·行为到达·留存\nTopN·用户行为分层", ORANGE),
        ("⑦ 质检与导出", "35 项质量校验\nJSON + bundle.js 导出", GREEN),
    ]
    fig, ax = plt.subplots(figsize=(12.5, 3.4), dpi=170)
    ax.set_xlim(0, 12.5); ax.set_ylim(0, 3.2); ax.axis("off")
    w, gap = 1.55, 0.18
    x = 0.12
    for i, (t, s, c) in enumerate(steps):
        box(ax, x, 0.75, w, 1.6, t, s, color=c, fs=10.5, sfs=7.8)
        if i:
            arrow(ax, x - gap + 0.01, 1.55, x - 0.01, 1.55, color=c)
        x += w + gap
    ax.text(6.25, 2.95, "ETL 主流程（一键 run_all.py 编排）", ha="center",
            fontsize=14, fontweight="bold", color=NAVY)
    fig.tight_layout()
    fig.savefig(OUT / "etl_flow.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    bus_matrix()
    subject_marts()
    star_schema()
    etl_flow()
    for p in sorted(OUT.glob("*.png")):
        print(p.name, p.stat().st_size)
