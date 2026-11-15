"""
01_prepare_data.py — 解压、校验原始日志并生成 ODS 贴源文件

数据源：阿里天池淘宝移动端用户行为数据集（tianchi_mobile_recommend_train_user 公开镜像）
字段：user_id,item_id,behavior_type,user_geohash,item_category,time
行为编码：1=浏览(pv) 2=收藏(fav) 3=加购(cart) 4=购买(buy)
时间粒度：小时（北京时间 UTC+8）

规则：
  * ODS 贴源：六个原始字段原样输出，不改写行为编码、时间文本与任何数值
  * 仅做格式规范化：去表头、CRLF→LF、跳过字段数不为 6 的畸形行
  * 同时完成数据探查：空值、非法行为、异常时间、行为占比、时间范围
  * 输出 data/UserBehavior_raw.csv 供 BULK INSERT 装载
  * 输出 data/data_profile.json 记录来源、行数与探查结论
"""
from __future__ import annotations

import calendar
import json
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone

from config import PROFILE_JSON, RAW_CSV, RAW_ZIP

UTC8_OFFSET = 8 * 3600
VALID_BEHAVIOR = {b"1", b"2", b"3", b"4"}


def find_member(zf: zipfile.ZipFile) -> str:
    for name in zf.namelist():
        if name.lower().endswith(".csv"):
            return name
    raise RuntimeError("压缩包内未找到 CSV 文件")


def parse_time(s: str) -> int | None:
    """'YYYY-MM-DD HH'（北京时间）-> Unix 时间戳（UTC 秒）。仅用于探查。"""
    for fmt in ("%Y-%m-%d %H", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(s, fmt)
            return calendar.timegm(dt.timetuple()) - UTC8_OFFSET
        except ValueError:
            continue
    return None


def main() -> None:
    if not RAW_ZIP.exists():
        raise FileNotFoundError(f"缺少原始压缩包: {RAW_ZIP}，请先运行 etl/00_download_data.py")

    total = written = bad_field = bad_value = 0
    empty_geohash = empty_category = empty_time = 0
    invalid_behavior = invalid_time = out_of_range = 0
    behaviors = Counter()
    rejected = Counter()
    time_cache = {}
    min_ts = None
    max_ts = None
    users = set()
    items = set()
    categories = set()
    header_skipped = False
    range_lo = calendar.timegm(datetime(2014, 11, 18).timetuple()) - UTC8_OFFSET
    range_hi = calendar.timegm(datetime(2014, 12, 19).timetuple()) - UTC8_OFFSET

    with zipfile.ZipFile(RAW_ZIP) as zf:
        member = find_member(zf)
        print(f"读取压缩包成员: {member}")
        with zf.open(member) as src, open(RAW_CSV, "wb") as out:
            for raw in src:
                line = raw.rstrip(b"\r\n")
                if not line:
                    continue
                parts = line.split(b",")
                if not header_skipped and parts[0].strip().lower() == b"user_id":
                    header_skipped = True
                    continue
                total += 1
                if len(parts) != 6:
                    bad_field += 1
                    continue

                user_b, item_b, beh_b, geo_b, cat_b, time_b = (p.strip() for p in parts)
                if not geo_b:
                    empty_geohash += 1
                if not cat_b:
                    empty_category += 1
                if not time_b:
                    empty_time += 1
                if beh_b not in VALID_BEHAVIOR:
                    invalid_behavior += 1

                try:
                    int(user_b)
                    int(item_b)
                    int(cat_b) if cat_b else None
                except ValueError:
                    bad_value += 1
                    continue

                if beh_b in VALID_BEHAVIOR:
                    behaviors[beh_b.decode()] += 1
                users.add(int(user_b))
                items.add(int(item_b))
                if cat_b:
                    categories.add(int(cat_b))

                if time_b not in time_cache:
                    time_cache[time_b] = parse_time(time_b.decode("ascii", "ignore")) if time_b else None
                ts = time_cache[time_b]
                if ts is None:
                    invalid_time += 1
                else:
                    min_ts = ts if min_ts is None else min(min_ts, ts)
                    max_ts = ts if max_ts is None else max(max_ts, ts)
                    if not (range_lo <= ts < range_hi):
                        out_of_range += 1

                # Audit DWD filters independently of hourly aggregation. Repeated
                # actions within an hour are retained, not classified as rejects.
                if int(user_b) <= 0 or int(item_b) <= 0 or not cat_b or int(cat_b) <= 0:
                    rejected["invalid_id"] += 1
                elif beh_b not in VALID_BEHAVIOR:
                    rejected["invalid_behavior"] += 1
                elif ts is None:
                    rejected["invalid_time"] += 1
                elif not (range_lo <= ts < range_hi):
                    rejected["time_out_of_range"] += 1

                # 原样保留六个字段（仅统一换行与去除首尾空白）
                out.write(b",".join([user_b, item_b, beh_b, geo_b, cat_b, time_b]) + b"\n")
                written += 1

    tz = timezone(timedelta(hours=8))
    total_valid = sum(behaviors.values())
    shares = {k: (v / total_valid if total_valid else 0) for k, v in behaviors.items()}
    profile = {
        "source_zip": str(RAW_ZIP),
        "raw_csv": str(RAW_CSV),
        "dataset": "淘宝移动端用户行为数据集（tianchi_mobile_recommend_train_user）",
        "source_note": "阿里天池淘宝移动端用户行为数据集（tianchi_mobile_recommend_train_user 公开镜像，2014-11-18~2014-12-18）",
        "source_fields": ["user_id", "item_id", "behavior_type", "user_geohash", "item_category", "time"],
        "ods_fields": ["user_id", "item_id", "behavior_type", "user_geohash", "item_category", "event_time_text"],
        "behavior_encoding": {"1": "pv", "2": "fav", "3": "cart", "4": "buy"},
        "time_granularity": "hour",
        "timezone": "UTC+8",
        "rows_read": total,
        "rows_kept": written,
        "rows_written": written,
        "dwd_rejected_rows": sum(rejected.values()),
        "dwd_rejection_reasons": dict(rejected),
        "dwd_accepted_behavior_count": written - sum(rejected.values()),
        "invalid_rows": {
            "bad_field_count": bad_field,
            "bad_value": bad_value,
        },
        "profile": {
            "empty_user_geohash": empty_geohash,
            "empty_item_category": empty_category,
            "empty_time": empty_time,
            "invalid_behavior_type": invalid_behavior,
            "invalid_time": invalid_time,
            "out_of_range_time": out_of_range,
        },
        "behavior_rows": dict(behaviors),
        "behavior_shares": shares,
        "unique_users": len(users),
        "unique_items": len(items),
        "unique_categories": len(categories),
        "min_timestamp": min_ts,
        "max_timestamp": max_ts,
        "min_time_utc8": datetime.fromtimestamp(min_ts, tz).strftime("%Y-%m-%d %H:%M:%S") if min_ts else None,
        "max_time_utc8": datetime.fromtimestamp(max_ts, tz).strftime("%Y-%m-%d %H:%M:%S") if max_ts else None,
        "generated_at": datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S"),
    }
    PROFILE_JSON.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"原始行数: {total:,}  ODS 贴源行数: {written:,}  畸形行: {bad_field:,}  非法值行: {bad_value:,}")
    print(f"用户: {len(users):,}  商品: {len(items):,}  类目: {len(categories):,}")
    print(f"时间范围(UTC+8): {profile['min_time_utc8']} ~ {profile['max_time_utc8']}")
    print(f"行为分布: {dict(behaviors)}")
    print(f"空值: geohash={empty_geohash:,} 类目={empty_category:,} 时间={empty_time:,}")
    print(f"异常: 非法行为={invalid_behavior:,} 非法时间={invalid_time:,} 越界时间={out_of_range:,}")
    print(f"贴源文件: {RAW_CSV} ({RAW_CSV.stat().st_size/1048576:.1f} MB)")


if __name__ == "__main__":
    main()
