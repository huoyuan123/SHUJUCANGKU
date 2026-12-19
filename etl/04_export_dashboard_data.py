"""04_export_dashboard_data.py — 将 ADS 宽表导出为看板 JSON。"""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

import pyodbc

from config import DASHBOARD_DATA_DIR, LOG_DIR, ODBC_CONN_STR, PROFILE_JSON


def to_jsonable(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def fetch_dicts(cn, sql: str) -> list[dict]:
    cur = cn.execute(sql)
    cols = [c[0] for c in cur.description]
    return [{c: to_jsonable(v) for c, v in zip(cols, row)} for row in cur.fetchall()]


BUNDLE: dict = {}


def write(name: str, data) -> None:
    p = DASHBOARD_DATA_DIR / f"{name}.json"
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    BUNDLE[name] = data
    print(f"  写出 {p.name} ({len(data) if isinstance(data, list) else 1} 条)")


def write_compact(name: str, data) -> None:
    p = DASHBOARD_DATA_DIR / f"{name}.json"
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    BUNDLE[name] = data
    size = sum(len(v) for v in data.values() if isinstance(v, list))
    print(f"  写出 {p.name} ({p.stat().st_size/1048576:.1f} MB, {size} 行)")


CAND_ITEMS_CTE = """
;WITH daily_top AS
(
    SELECT item_id FROM (
        SELECT item_id, ROW_NUMBER() OVER (PARTITION BY dt ORDER BY buy_cnt DESC, pv_cnt DESC, item_id) AS rn
        FROM dws.item_day_agg
    ) t WHERE rn <= 100
    UNION
    SELECT item_id FROM (
        SELECT item_id, ROW_NUMBER() OVER (PARTITION BY dt ORDER BY cart_cnt DESC, pv_cnt DESC, item_id) AS rn
        FROM dws.item_day_agg
    ) t WHERE rn <= 100
),
cand AS
(
    SELECT item_id FROM dws.item_period_agg WHERE buy_cnt >= 5
    UNION SELECT item_id FROM dws.cart_abandon_item_agg WHERE cart_uv >= 5
    UNION SELECT item_id FROM daily_top
    UNION
    SELECT item_id FROM (
        SELECT item_id, ROW_NUMBER() OVER (PARTITION BY category_id ORDER BY buy_cnt DESC, pv_cnt DESC, item_id) AS rn
        FROM dws.item_period_agg
        WHERE category_id IN (SELECT TOP (10) category_id FROM dws.category_period_agg ORDER BY pv_cnt DESC)
    ) t WHERE rn <= 10
)
"""

CAND_CATS_CTE = """
;WITH daily_cat AS
(
    SELECT category_id FROM (
        SELECT category_id, ROW_NUMBER() OVER (PARTITION BY dt ORDER BY pv_cnt DESC, category_id) AS rn
        FROM dws.category_day_agg
    ) t WHERE rn <= 50
),
candc AS
(
    SELECT category_id FROM (SELECT TOP (200) category_id FROM dws.category_period_agg ORDER BY pv_cnt DESC) t
    UNION SELECT category_id FROM daily_cat
)
"""


def build_range_data(cn) -> dict:
    """导出日期筛选所需的日粒度明细（商品/类目候选集 + 用户日 + 小时日）。"""
    days = [r[0] for r in cn.execute("SELECT DISTINCT dt FROM dws.user_day_agg ORDER BY dt").fetchall()]
    day_idx = {d: i for i, d in enumerate(days)}
    users = [int(r[0]) for r in cn.execute("SELECT user_id FROM dws.user_period_agg ORDER BY user_id").fetchall()]
    user_idx = {u: i for i, u in enumerate(users)}

    user_days = [
        [user_idx[int(u)], day_idx[d], int(b), int(y)]
        for u, d, b, y in cn.execute(
            "SELECT user_id, dt, behavior_cnt, buy_cnt FROM dws.user_day_agg").fetchall()
    ]

    hour_days = [
        [day_idx[d], int(h), int(pv), int(buy), int(uv), int(bu)]
        for d, h, pv, buy, uv, bu in cn.execute("""
            SELECT dt, hour_key,
                   SUM(CASE WHEN behavior_code = 'pv'  THEN behavior_cnt ELSE 0 END),
                   SUM(CASE WHEN behavior_code = 'buy' THEN behavior_cnt ELSE 0 END),
                   COUNT(DISTINCT user_id),
                   COUNT(DISTINCT CASE WHEN behavior_code = 'buy' THEN user_id END)
            FROM dwd.fact_user_behavior
            GROUP BY dt, hour_key
            ORDER BY dt, hour_key""").fetchall()
    ]

    items = [[int(i), int(c)] for i, c in cn.execute(
        CAND_ITEMS_CTE + """
        SELECT p.item_id, p.category_id
        FROM dws.item_period_agg p JOIN cand c ON c.item_id = p.item_id
        ORDER BY p.item_id""").fetchall()]
    item_idx = {it[0]: i for i, it in enumerate(items)}

    item_days = [[item_idx[int(i)], day_idx[d], int(pv), int(cart), int(buy)]
                 for i, d, pv, cart, buy in cn.execute(
        CAND_ITEMS_CTE + """
        SELECT d.item_id, d.dt, d.pv_cnt, d.cart_cnt, d.buy_cnt
        FROM dws.item_day_agg d JOIN cand c ON c.item_id = d.item_id
        ORDER BY d.item_id, d.dt""").fetchall()]

    item_pairs = [[item_idx[int(i)], user_idx[int(u)], day_idx[d], 1 if beh == "buy" else 2]
                  for i, u, d, beh in cn.execute(
        CAND_ITEMS_CTE + """
        SELECT f.item_id, f.user_id, f.dt, f.behavior_code
        FROM dwd.fact_user_behavior f JOIN cand c ON c.item_id = f.item_id
        WHERE f.behavior_code IN ('cart','buy')
        GROUP BY f.item_id, f.user_id, f.dt, f.behavior_code""").fetchall()]

    cats = [int(r[0]) for r in cn.execute(
        CAND_CATS_CTE + " SELECT category_id FROM candc ORDER BY category_id").fetchall()]
    cat_idx = {c: i for i, c in enumerate(cats)}
    cat_days = [[cat_idx[int(c)], day_idx[d], int(pv), int(cart), int(buy), int(uv), int(bu)]
                for c, d, pv, cart, buy, uv, bu in cn.execute(
        CAND_CATS_CTE + """
        SELECT d.category_id, d.dt, d.pv_cnt, d.cart_cnt, d.buy_cnt, d.uv, d.buyer_uv
        FROM dws.category_day_agg d JOIN candc c ON c.category_id = d.category_id
        ORDER BY d.category_id, d.dt""").fetchall()]

    return {
        "days": [d.isoformat() for d in days],
        "users": users,
        "user_days": user_days,
        "hour_days": hour_days,
        "items": items,
        "item_days": item_days,
        "item_pairs": item_pairs,
        "cats": cats,
        "cat_days": cat_days,
    }


def write_bundle() -> None:
    p = DASHBOARD_DATA_DIR / "bundle.js"
    payload = json.dumps(BUNDLE, ensure_ascii=False, separators=(",", ":"))
    p.write_text(f"window.DW_DATA = {payload};\n", encoding="utf-8")
    print(f"  写出 {p.name} ({p.stat().st_size} bytes)")


def main() -> None:
    cn = pyodbc.connect(ODBC_CONN_STR, autocommit=True, timeout=600)
    try:
        print("导出 ADS 数据到 dashboard/data ...")
        write("overview", fetch_dicts(cn, "SELECT * FROM ads.overview_daily ORDER BY dt"))
        write("funnel_overall", fetch_dicts(cn, "SELECT * FROM ads.funnel_overall ORDER BY step_no"))
        write("funnel_daily", fetch_dicts(cn, "SELECT * FROM ads.funnel_daily ORDER BY dt"))
        write("retention", fetch_dicts(cn, "SELECT * FROM ads.retention_daily ORDER BY dt"))
        write("repurchase_summary", fetch_dicts(cn, "SELECT * FROM ads.repurchase_summary"))
        write("repurchase_dist", fetch_dicts(cn, "SELECT * FROM ads.repurchase_dist ORDER BY bucket_order"))
        write("top_items", fetch_dicts(cn, "SELECT TOP (30) * FROM ads.top_items ORDER BY rank_no"))
        write("category_kpi", fetch_dicts(cn, "SELECT TOP (30) * FROM ads.category_kpi ORDER BY rank_no"))
        write("hour_trend", fetch_dicts(cn, "SELECT * FROM ads.hour_trend ORDER BY hour_key"))
        write("weekday_trend", fetch_dicts(cn, "SELECT * FROM ads.weekday_trend ORDER BY weekday_num"))
        write("user_segment", fetch_dicts(cn, "SELECT * FROM ads.user_segment ORDER BY segment_order"))
        write("cart_no_buy_items", fetch_dicts(cn, "SELECT TOP (30) * FROM ads.cart_no_buy_items ORDER BY rank_no"))
        write("behavior_mix", fetch_dicts(cn, "SELECT * FROM ads.behavior_mix"))
        write("activity_dist", fetch_dicts(cn, "SELECT * FROM ads.user_activity_dist ORDER BY bucket_order"))
        write("category_top_items", fetch_dicts(
            cn, "SELECT * FROM ads.category_top_items ORDER BY category_id, item_rank"))
        write("buyer_level", fetch_dicts(
            cn, "SELECT * FROM ads.buyer_level_dist ORDER BY level_order"))
        write("kpi_dict", fetch_dicts(cn, "SELECT * FROM ads.kpi_dict ORDER BY kpi_code"))
        write_compact("range", build_range_data(cn))

        layer_counts = [
            {"layer": "ODS", "table": "ods.user_behavior_raw",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM ods.user_behavior_raw").fetchone()[0]},
            {"layer": "DWD", "table": "dwd.fact_user_behavior",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM dwd.fact_user_behavior").fetchone()[0]},
            {"layer": "DWD", "table": "dwd.dim_user",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM dwd.dim_user").fetchone()[0]},
            {"layer": "DWD", "table": "dwd.dim_item",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM dwd.dim_item").fetchone()[0]},
            {"layer": "DWD", "table": "dwd.dim_category",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM dwd.dim_category").fetchone()[0]},
            {"layer": "DWS", "table": "dws.user_day_agg",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM dws.user_day_agg").fetchone()[0]},
            {"layer": "DWS", "table": "dws.item_day_agg",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM dws.item_day_agg").fetchone()[0]},
            {"layer": "DWS", "table": "dws.user_period_agg",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM dws.user_period_agg").fetchone()[0]},
            {"layer": "DWS", "table": "dws.item_period_agg",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM dws.item_period_agg").fetchone()[0]},
            {"layer": "ADS", "table": "ads.overview_daily",
             "rows": cn.execute("SELECT COUNT_BIG(*) FROM ads.overview_daily").fetchone()[0]},
        ]
        write("layer_counts", layer_counts)

        profile = json.loads(PROFILE_JSON.read_text(encoding="utf-8")) if PROFILE_JSON.exists() else {}
        meta = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "project": "淘宝用户行为离线数据仓库（ODS-DWD-DWS-ADS）",
            "data_source": profile.get("source_note", "阿里天池 UserBehavior 数据集"),
            "date_range": [profile.get("min_time_utc8"), profile.get("max_time_utc8")],
            "rows_kept": profile.get("rows_kept"),
            "unique_users": profile.get("unique_users"),
            "unique_items": profile.get("unique_items"),
            "unique_categories": profile.get("unique_categories"),
        }
        write("meta", meta)

        qr = LOG_DIR / "quality_report.json"
        if qr.exists():
            write("quality", json.loads(qr.read_text(encoding="utf-8")))

        write_bundle()
    finally:
        cn.close()
    print("导出完成。")


if __name__ == "__main__":
    main()
