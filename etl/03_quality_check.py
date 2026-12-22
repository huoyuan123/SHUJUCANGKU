"""03_quality_check.py — 分层数据质量校验。

校验项：
  * 行数一致性（ODS -> DWD -> DWS -> ADS）
  * 关键字段非空、行为类型合法
  * 维度主键唯一与事实表维度覆盖
  * 转化率/留存率/复购率值域 [0,1]
  * 时间范围与日期完整性
结果写入 logs/quality_report.json，并在控制台输出。
"""
from __future__ import annotations

import json
import hashlib
from datetime import datetime

import pyodbc

from config import LOG_DIR, ODBC_CONN_STR, PROFILE_JSON, RAW_ZIP


def scalar(cn, sql: str):
    return cn.execute(sql).fetchone()[0]


def main() -> None:
    if not PROFILE_JSON.is_file():
        raise FileNotFoundError(f"数据审计文件不存在: {PROFILE_JSON}，请先运行预处理")
    profile = json.loads(PROFILE_JSON.read_text(encoding="utf-8"))
    for field in ("rows_read", "rows_kept", "invalid_rows", "dwd_rejected_rows", "dwd_accepted_behavior_count"):
        if field not in profile:
            raise ValueError(f"数据审计文件缺少 {field}，请重新运行预处理: {PROFILE_JSON}")
    cn = pyodbc.connect(ODBC_CONN_STR, autocommit=True, timeout=600)
    cn.timeout = 600
    checks = []

    def add(name: str, ok: bool, detail: str, level: str = "ERROR") -> None:
        checks.append({"name": name, "status": "PASS" if ok else level, "detail": detail})

    try:
        ods_rows = scalar(cn, "SELECT COUNT_BIG(*) FROM ods.user_behavior_raw")
        fact_rows = scalar(cn, "SELECT COUNT_BIG(*) FROM dwd.fact_user_behavior")
        fact_behavior_sum = scalar(cn, "SELECT SUM(behavior_cnt) FROM dwd.fact_user_behavior")
        userday_sum = scalar(cn, "SELECT SUM(behavior_cnt) FROM dws.user_day_agg")
        behavior_mix_sum = scalar(cn, "SELECT SUM(behavior_cnt) FROM dws.behavior_period_agg")

        add("ODS 行数 > 0", ods_rows > 0, f"ODS={ods_rows:,}")

        bad_raw_behavior = scalar(cn, """
            SELECT COUNT_BIG(*) FROM ods.user_behavior_raw
            WHERE behavior_type NOT IN (1,2,3,4)""")
        add("ODS 原始行为编码合法", bad_raw_behavior == 0, f"越界记录={bad_raw_behavior:,}")

        bad_raw_time = scalar(cn, "SELECT COUNT_BIG(*) FROM ods.v_user_behavior WHERE event_ts IS NULL")
        add("ODS 原始时间可解析", bad_raw_time == 0, f"无法解析记录={bad_raw_time:,}")

        add("DWD 事实表非空", fact_rows > 0, f"DWD={fact_rows:,}")
        rejected = profile["dwd_rejected_rows"]
        dropped = sum(profile["invalid_rows"].values())
        add("预处理输入输出与剔除对账", profile["rows_read"] == profile["rows_kept"] + dropped,
            f"原始={profile['rows_read']:,}, 入仓={profile['rows_kept']:,}, 格式/值剔除={dropped:,}")
        add("ODS 与源文件审计行数一致", ods_rows == profile["rows_kept"],
            f"ODS={ods_rows:,}, 审计={profile['rows_kept']:,}")
        add("ODS = DWD 行为次数 + 清洗剔除", fact_behavior_sum + rejected == ods_rows,
            f"ODS={ods_rows:,}, DWD 行为次数={fact_behavior_sum:,}, 清洗剔除={rejected:,}；小时合并不属于剔除")
        add("DWD 与独立预处理审计一致", fact_behavior_sum == profile["dwd_accepted_behavior_count"],
            f"DWD={fact_behavior_sum:,}, 审计有效行为={profile['dwd_accepted_behavior_count']:,}")
        add("DWD 与 DWS 用户日行为总数一致", fact_behavior_sum == userday_sum,
            f"DWD={fact_behavior_sum:,}, DWS.user_day={userday_sum:,}")
        add("DWD 与 DWS 行为构成总数一致", fact_behavior_sum == behavior_mix_sum,
            f"DWD={fact_behavior_sum:,}, DWS.behavior_mix={behavior_mix_sum:,}")

        bad_behavior = scalar(cn, """
            SELECT COUNT_BIG(*) FROM dwd.fact_user_behavior
            WHERE behavior_code NOT IN ('pv','fav','cart','buy')""")
        add("行为类型合法", bad_behavior == 0, f"非法记录={bad_behavior:,}")

        null_keys = scalar(cn, """
            SELECT COUNT_BIG(*) FROM dwd.fact_user_behavior
            WHERE user_id IS NULL OR item_id IS NULL OR category_id IS NULL
               OR behavior_code IS NULL OR event_time IS NULL""")
        add("事实表关键字段非空", null_keys == 0, f"空值记录={null_keys:,}")

        dt_min, dt_max, dt_cnt = cn.execute(
            "SELECT MIN(dt), MAX(dt), COUNT(DISTINCT dt) FROM dwd.fact_user_behavior").fetchone()
        add("事实表完整日期覆盖", str(dt_min) == "2014-11-18" and str(dt_max) == "2014-12-18" and dt_cnt == 31,
            f"{dt_min} ~ {dt_max}，共 {dt_cnt} 天；预期 2014-11-18~2014-12-18")

        duplicate_grains = scalar(cn, """SELECT COUNT_BIG(*) FROM (
            SELECT user_id,item_id,category_id,behavior_code,event_ts
            FROM dwd.fact_user_behavior
            GROUP BY user_id,item_id,category_id,behavior_code,event_ts HAVING COUNT_BIG(*) > 1
        ) duplicate_groups""")
        add("事实表小时粒度唯一", duplicate_grains == 0, f"重复粒度组合={duplicate_grains}")
        nonpositive = scalar(cn, "SELECT COUNT_BIG(*) FROM dwd.fact_user_behavior WHERE behavior_cnt <= 0")
        add("事实行为次数为正", nonpositive == 0, f"非正计数={nonpositive}")

        for dimension, key, fact_key in [
            ("dim_user", "user_id", "user_id"), ("dim_item", "item_id", "item_id"),
            ("dim_category", "category_id", "category_id"), ("dim_date", "date_key", "date_key"),
            ("dim_hour", "hour_key", "hour_key"), ("dim_behavior", "behavior_code", "behavior_code"),
        ]:
            missing = scalar(cn, f"""SELECT COUNT_BIG(*) FROM dwd.fact_user_behavior f
                LEFT JOIN dwd.{dimension} d ON f.{fact_key}=d.{key} WHERE d.{key} IS NULL""")
            add(f"事实表引用 {dimension} 完整", missing == 0, f"无对应维度的事实行={missing}")

        fact_users = scalar(cn, "SELECT COUNT(DISTINCT user_id) FROM dwd.fact_user_behavior")
        dim_users = scalar(cn, "SELECT COUNT(*) FROM dwd.dim_user")
        add("用户维与事实表用户数一致", fact_users == dim_users,
            f"fact distinct users={fact_users:,}, dim_user={dim_users:,}")

        fact_cats = scalar(cn, "SELECT COUNT(DISTINCT category_id) FROM dwd.fact_user_behavior")
        dim_cats = scalar(cn, "SELECT COUNT(*) FROM dwd.dim_category")
        add("类目维与事实表类目数一致", fact_cats == dim_cats,
            f"fact distinct categories={fact_cats:,}, dim_category={dim_cats:,}")

        dup_user = scalar(cn, "SELECT COUNT(*) - COUNT(DISTINCT user_id) FROM dwd.dim_user")
        dup_item = scalar(cn, "SELECT COUNT(*) - COUNT(DISTINCT item_id) FROM dwd.dim_item")
        add("维度主键唯一", dup_user == 0 and dup_item == 0,
            f"dim_user 重复={dup_user}, dim_item 重复={dup_item}")

        bad_rates = scalar(cn, """
            SELECT COUNT(*) FROM ads.funnel_overall
            WHERE conv_from_first < 0 OR conv_from_first > 1
               OR (conv_from_prev IS NOT NULL AND (conv_from_prev < 0 OR conv_from_prev > 1))""")
        add("漏斗转化率位于 [0,1]", bad_rates == 0, f"越界记录={bad_rates}")

        bad_ret = scalar(cn, """
            SELECT COUNT(*) FROM ads.retention_daily
            WHERE retention_rate < 0 OR retention_rate > 1""")
        add("留存率位于 [0,1]", bad_ret == 0, f"越界记录={bad_ret}")

        bad_rep = scalar(cn, """
            SELECT COUNT(*) FROM ads.repurchase_summary
            WHERE repurchase_rate < 0 OR repurchase_rate > 1""")
        add("复购率位于 [0,1]", bad_rep == 0, f"越界记录={bad_rep}")

        ads_pv = scalar(cn, "SELECT SUM(pv_cnt) FROM ads.overview_daily")
        dws_pv = scalar(cn, "SELECT SUM(pv_cnt) FROM dws.user_day_agg")
        add("ADS 大盘 PV 与 DWS 一致", ads_pv == dws_pv, f"ADS={ads_pv:,}, DWS={dws_pv:,}")

        days = scalar(cn, "SELECT COUNT(*) FROM ads.overview_daily")
        add("ADS 大盘日报完整", days == dt_cnt, f"ADS 天数={days}, 事实表天数={dt_cnt}")

        for lower, upper, label in [(8, 9, "8-9 天"), (10, 19, "10-19 天"), (20, 31, "20 天及以上")]:
            expected = cn.execute("SELECT COUNT(*) FROM dws.user_period_agg WHERE active_days BETWEEN ? AND ?", lower, upper).fetchone()[0]
            actual = cn.execute("SELECT COALESCE(SUM(user_cnt),0) FROM ads.user_activity_dist WHERE active_days_bucket=?", label).fetchone()[0]
            add(f"活跃天数 {label} 分桶准确", expected == actual, f"期望={expected}, 实际={actual}")

        expected_ret = scalar(cn, "SELECT SUM(next_day_active_uv)*1.0/NULLIF(SUM(active_uv),0) FROM ads.retention_daily")
        actual_ret = scalar(cn, "SELECT TRY_CONVERT(float,kpi_value) FROM ads.kpi_dict WHERE kpi_code='avg_retention'")
        add("KPI 加权留存口径一致", expected_ret is not None and actual_ret is not None and abs(float(expected_ret)-actual_ret) <= 0.00005,
            f"精确值={expected_ret}, 字典四位小数={actual_ret}")

        schema_counts = dict(cn.execute("""SELECT s.name,COUNT(*) FROM sys.tables t
            JOIN sys.schemas s ON s.schema_id=t.schema_id
            WHERE s.name IN ('ods','dwd','dws','ads') GROUP BY s.name""").fetchall())
        add("分层表对象齐全", schema_counts == {"ods": 2, "dwd": 7, "dws": 12, "ads": 17}, str(schema_counts))

        if dt_min and dt_max:
            from datetime import timedelta
            add("日期序列连续", dt_cnt == (dt_max - dt_min).days + 1,
                f"实际 {dt_cnt} 天，跨度 {(dt_max-dt_min).days+1} 天")
    finally:
        cn.close()

    failed = [c for c in checks if c["status"] == "ERROR"]
    warned = [c for c in checks if c["status"] == "WARN"]
    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_checks": len(checks),
        "passed": len(checks) - len(failed) - len(warned),
        "failed": len(failed),
        "warned": len(warned),
        "checks": checks,
    }
    manifest_path = RAW_ZIP.with_suffix(".source.json")
    if RAW_ZIP.is_file() and manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        digest = hashlib.sha256()
        with RAW_ZIP.open("rb") as source:
            for block in iter(lambda: source.read(8*1024*1024), b""):
                digest.update(block)
        if digest.hexdigest() != manifest.get("sha256") or RAW_ZIP.stat().st_size != manifest.get("bytes"):
            raise ValueError("原始 ZIP 与来源审计 SHA-256/字节数不匹配")
        report["source_sha256"] = digest.hexdigest()
        report["source_url"] = manifest["source_url"]
    else:
        raise FileNotFoundError("缺少原始 ZIP 或来源审计文件，请重新执行下载校验")
    out = LOG_DIR / "quality_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    width = max(len(c["name"]) for c in checks) + 2
    print(f"\n{'校验项'.ljust(width)} 结果    说明")
    print("-" * (width + 50))
    for c in checks:
        print(f"{c['name'].ljust(width)} {c['status']:<7} {c['detail']}")
    print(f"\n通过 {report['passed']}/{len(checks)}，失败 {report['failed']}，警告 {report['warned']}")
    print(f"报告已写入: {out}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
