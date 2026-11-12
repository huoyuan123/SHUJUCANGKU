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
        ("数据源", "淘宝移动端行为\n阿里天池日志", "#5b6b80", "原始粒度"),
        ("ODS", "贴源层\n原始日志落地", CYAN, "原样落地"),
        ("DWD", "明细层\n清洗·去重·维度关联", BLUE, "事务事实"),
        ("DWS", "汇总层\n主题轻度聚合", VIOLET, "轻聚合"),
        ("ADS", "应用层\nKPI 宽表·看板", ORANGE, "指标化"),
    ]
    w, h, gap = 1.9, 1.5, 0.35
    x = 0.2
    for i, (t, s, c, lab) in enumerate(steps):
        box(ax, x, 1.35, w, h, t, s, color=c, fs=16, sfs=9.5)
        if i:
            arrow(ax, x - gap + 0.03, 2.1, x - 0.03, 2.1, color=c)
        ax.text(x + w / 2, 0.95, lab, ha="center", fontsize=9.5, color=MUTED)
        x += w + gap
    ax.text(5.6, 3.85, "淘宝用户行为离线数据仓库分层架构", ha="center",
            fontsize=17, fontweight="bold", color=NAVY)
    ax.text(5.6, 3.35, "SQL Server 2019 离线 T+1 批处理 · Kimball 维度建模", ha="center",
            fontsize=10.5, color=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "architecture.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def bus_matrix():
    themes = ["流量行为", "转化漏斗", "留存复购", "商品类目", "时间分布"]
    dims = ["dim_date", "dim_hour", "dim_behavior", "dim_user", "dim_item", "dim_category"]
    m = {
        "流量行为": [1, 1, 1, 1, 1, 1],
        "转化漏斗": [1, 0, 1, 1, 1, 0],
        "留存复购": [1, 0, 0, 1, 0, 0],
        "商品类目": [1, 0, 1, 1, 1, 1],
        "时间分布": [1, 1, 1, 1, 0, 0],
    }
    fig, ax = plt.subplots(figsize=(9.6, 4.6), dpi=170)
    ax.axis("off")
    colw, rowh, x0, y0 = 1.32, 0.66, 1.95, 3.35
    for j, d in enumerate(dims):
        ax.text(x0 + j * colw + colw / 2, y0 + 0.42, d, ha="center", va="center",
                fontsize=10, fontweight="bold", color=NAVY, rotation=0)
    for i, t in enumerate(themes):
        y = y0 - (i + 1) * rowh
        ax.text(x0 - 0.12, y + rowh / 2, t, ha="right", va="center",
                fontsize=11, fontweight="bold", color=INK)
        for j in range(len(dims)):
            ax.add_patch(FancyBboxPatch((x0 + j * colw + 0.08, y + 0.07), colw - 0.16, rowh - 0.14,
                                        boxstyle="round,pad=0.01,rounding_size=0.01",
                                        facecolor="#e8fbfd" if m[t][j] else "#f6f8fb",
                                        edgecolor="#dce7f2", linewidth=1))
            if m[t][j]:
                ax.text(x0 + j * colw + colw / 2, y + rowh / 2, "√", ha="center", va="center",
                        fontsize=13, color=CYAN, fontweight="bold")
    ax.text(x0 + len(dims) * colw / 2, y0 + 0.95, "总线矩阵（业务过程 × 一致性维度）",
            ha="center", fontsize=15, fontweight="bold", color=NAVY)
    ax.set_xlim(0, x0 + len(dims) * colw + 0.2)
    ax.set_ylim(0.1, y0 + 1.2)
    fig.tight_layout()
    fig.savefig(OUT / "bus_matrix.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def star_schema():
    fig, ax = plt.subplots(figsize=(10, 6), dpi=170)
    ax.set_xlim(0, 10); ax.set_ylim(0, 6); ax.axis("off")
    dims = [
        (0.45, 4.55, 2.35, 0.95, "dim_date", "日期维"),
        (0.45, 0.45, 2.35, 0.95, "dim_hour", "小时维"),
        (3.55, 0.35, 2.35, 0.95, "dim_behavior", "行为类型维"),
        (4.15, 4.75, 1.70, 0.80, "dim_category", "类目维"),
        (7.20, 4.55, 2.35, 0.95, "dim_user", "用户维（RFM 画像）"),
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
    ax.text(5, 5.85, "DWD 星型模型（1 事实 + 6 维度）", ha="center",
            fontsize=15, fontweight="bold", color=NAVY)
    ax.text(5, 1.95, "度量：behavior_cnt=1（去重后次数）\n退化属性：event_ts、dt、date_key、hour_key",
            ha="center", fontsize=9, color=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "star_schema.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def etl_flow():
    steps = [
        ("① 数据获取", "Kaggle 镜像分片并行下载\nzip 完整性校验", CYAN),
        ("② 数据预处理", "解压·字段校验·类型校验\nCRLF→LF·生成审计 Profile", GREEN),
        ("③ ODS 装载", "BULK INSERT 导入\n原始 6 字段原样落地", CYAN),
        ("④ DWD 加工", "时区转换·精确去重\n维度关联·星型建模", BLUE),
        ("⑤ DWS 汇总", "用户/商品/类目/时段\n主题轻聚合", VIOLET),
        ("⑥ ADS 应用", "KPI 宽表·漏斗·留存\nTopN·RFM 分层", ORANGE),
        ("⑦ 质检与导出", "19 项一致性校验\nJSON + bundle.js 导出", GREEN),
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
    star_schema()
    etl_flow()
    for p in sorted(OUT.glob("*.png")):
        print(p.name, p.stat().st_size)
