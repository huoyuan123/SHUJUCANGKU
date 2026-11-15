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
    fig, ax = plt.subplots(figsize=(8, 3.9), dpi=180)
    ax.set_xlim(0, 8); ax.set_ylim(0, 3.9); ax.axis("off")
    steps = [
        ("ODS", "贴源层\n原始六字段落地", CYAN, "原始日志与审计"),
        ("DWD", "明细层\n小时合并与计数", BLUE, "事实与六个维度"),
        ("DWS", "汇总层\n主题与周期汇总", VIOLET, "用户、商品、时段"),
        ("ADS", "应用层\nKPI 与分析结果", ORANGE, "面向看板与报告"),
    ]
    w, h, gap = 1.7, 1.5, 0.25
    x = 0.2
    for i, (t, s, c, lab) in enumerate(steps):
        box(ax, x, 1.1, w, h, t, s, color=c, fs=18, sfs=12)
        if i:
            arrow(ax, x - gap + 0.03, 1.85, x - 0.03, 1.85, color=c)
        ax.text(x + w / 2, 0.65, lab, ha="center", fontsize=11, color=MUTED)
        x += w + gap
    ax.text(4, 3.5, "淘宝用户行为数仓分层架构", ha="center",
            fontsize=18, fontweight="bold", color=NAVY)
    ax.text(4, 3.0, "历史日志输入 · SQL Server 离线全量批处理", ha="center",
            fontsize=12, color=MUTED)
    fig.tight_layout()
    fig.savefig(OUT / "architecture.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def bus_matrix():
    themes = ["浏览行为", "收藏行为", "加购行为", "购买行为"]
    dims = ["日期维", "小时维", "行为维", "用户维", "商品维", "类目维"]
    m = {theme: [1, 1, 1, 1, 1, 1] for theme in themes}
    fig, ax = plt.subplots(figsize=(8.4, 4.2), dpi=180)
    ax.axis("off")
    colw, rowh, x0, y0 = 1.02, 0.66, 1.8, 3.05
    for j, d in enumerate(dims):
        ax.text(x0 + j * colw + colw / 2, y0 + 0.42, d, ha="center", va="center",
                fontsize=14, fontweight="bold", color=NAVY, rotation=0)
    for i, t in enumerate(themes):
        y = y0 - (i + 1) * rowh
        ax.text(x0 - 0.12, y + rowh / 2, t, ha="right", va="center",
                fontsize=13, fontweight="bold", color=INK)
        for j in range(len(dims)):
            ax.add_patch(FancyBboxPatch((x0 + j * colw + 0.08, y + 0.07), colw - 0.16, rowh - 0.14,
                                        boxstyle="round,pad=0.01,rounding_size=0.01",
                                        facecolor="#e8fbfd" if m[t][j] else "#f6f8fb",
                                        edgecolor="#dce7f2", linewidth=1))
            if m[t][j]:
                ax.text(x0 + j * colw + colw / 2, y + rowh / 2, "√", ha="center", va="center",
                        fontsize=15, color=CYAN, fontweight="bold")
    ax.text(x0 + len(dims) * colw / 2, y0 + 0.95, "总线矩阵（业务过程 × 一致性维度）",
            ha="center", fontsize=17, fontweight="bold", color=NAVY)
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
        (7.20, 4.55, 2.35, 0.95, "dim_user", "用户维（行为画像）"),
        (7.20, 0.45, 2.35, 0.95, "dim_item", "商品维"),
    ]
    c = (5.0, 3.0)
    for x, y, w, h, t, s in dims:
        p = (x + w / 2, y + h / 2)
        arrow(ax, p[0], p[1], c[0] + (0.15 if p[0] < c[0] else -0.15),
              c[1] + (0.1 if p[1] < c[1] else -0.1), color="#b8c7d9")
    box(ax, 3.65, 2.35, 2.7, 1.3, "fact_user_behavior", "小时粒度行为计数\nbehavior_cnt 保留次数",
        color=ORANGE, fs=15, sfs=13)
    for x, y, w, h, t, s in dims:
        box(ax, x, y, w, h, t, s, color=BLUE, fs=14, sfs=13)
    ax.text(5, 5.85, "DWD 星型模型（1 事实 + 6 维度）", ha="center",
            fontsize=18, fontweight="bold", color=NAVY)
    fig.tight_layout()
    fig.savefig(OUT / "star_schema.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def etl_flow():
    steps = [
        ("① 数据获取", "Kaggle 镜像分片下载\nZIP CRC 与 SHA-256", CYAN),
        ("② 数据预处理", "字段与类型校验\n统一换行·审计计数", GREEN),
        ("③ ODS 装载", "BULK INSERT 导入\n原始 6 字段原样落地", CYAN),
        ("④ DWD 加工", "时间解析·小时合并\n计数保留·星型建模", BLUE),
        ("⑤ DWS 汇总", "用户/商品/类目/时段\n主题汇总·维度回灌", VIOLET),
        ("⑥ ADS 应用", "行为到达·留存\nTopN·行为分层", ORANGE),
        ("⑦ 质检与导出", "分层对账·引用校验\nJSON 与质量报告", GREEN),
    ]
    fig, ax = plt.subplots(figsize=(9.4, 4.8), dpi=180)
    ax.set_xlim(0, 9.4); ax.set_ylim(0, 4.8); ax.axis("off")
    positions = [(0.2 + 2.3 * col, 2.7) for col in range(4)]
    positions += [(0.2 + 2.3 * col, 0.6) for col in [3, 2, 1]]
    for i, ((title, subtitle, color), (x, y)) in enumerate(zip(steps, positions)):
        box(ax, x, y, 1.95, 1.3, title, subtitle, color=color, fs=15, sfs=13)
        if i and i != 4:
            previous_x, previous_y = positions[i - 1]
            if y == 2.7:
                arrow(ax, previous_x + 1.97, y + 0.65, x - 0.02, y + 0.65, color=color)
            else:
                arrow(ax, previous_x - 0.02, y + 0.65, x + 1.97, y + 0.65, color=color)
    arrow(ax, 8.075, 2.68, 8.075, 1.92, color=VIOLET)
    arrow(ax, 2.48, 1.25, 2.17, 1.25, color=GREEN)
    ax.text(1.175, 1.45, "已校验数据", ha="center", fontsize=15, fontweight="bold", color=NAVY)
    ax.text(1.175, 0.95, "JSON 与本地看板", ha="center", fontsize=13, color=MUTED)
    ax.text(4.7, 4.45, "离线 ETL 主流程", ha="center",
            fontsize=20, fontweight="bold", color=NAVY)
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
