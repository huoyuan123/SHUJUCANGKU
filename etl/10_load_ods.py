"""10_load_ods.py — 将贴源 6 字段 CSV 原样批量装载到 ODS（T-SQL BULK INSERT）。"""
from __future__ import annotations

import time
from datetime import datetime

import pyodbc

from config import DATABASE, ODBC_CONN_STR, RAW_CSV, SERVER


def log_load(layer: str, table: str, source: str, rows: int, status: str, message: str, t0: float) -> None:
    cn = pyodbc.connect(ODBC_CONN_STR, autocommit=True, timeout=30)
    try:
        cn.execute(
            """INSERT INTO ods.etl_load_log
               (layer, table_name, source_file, row_count, status, message, start_time, end_time)
               VALUES (?,?,?,?,?,?,?,?)""",
            layer, table, source, rows, status, message[:1000],
            datetime.fromtimestamp(t0), datetime.now(),
        )
    finally:
        cn.close()


def main() -> None:
    if not RAW_CSV.exists():
        raise FileNotFoundError(f"缺少规范化文件 {RAW_CSV}，请先运行 etl/01_prepare_data.py")

    cn = pyodbc.connect(ODBC_CONN_STR, autocommit=True, timeout=600)
    cn.timeout = 0
    try:
        cur = cn.cursor()
        cur.execute("TRUNCATE TABLE ods.user_behavior_raw")

        sql = (
            "BULK INSERT ods.user_behavior_raw "
            f"FROM N'{RAW_CSV.resolve()}' "
            "WITH (FIELDTERMINATOR=',', ROWTERMINATOR='0x0a', CODEPAGE='65001', "
            "TABLOCK, BATCHSIZE=1000000, MAXERRORS=0)"
        )
        print(f"执行 BULK INSERT: {SERVER}.{DATABASE}.ods.user_behavior_raw")
        print(f"数据文件: {RAW_CSV.resolve()} ({RAW_CSV.stat().st_size:,} bytes)")
        t0 = time.time()
        try:
            cur.execute(sql)
        except Exception as exc:
            log_load("ODS", "user_behavior_raw", str(RAW_CSV), 0, "FAILED", str(exc), t0)
            raise RuntimeError(f"BULK INSERT 装载失败: {exc}") from exc

        rows = cur.execute("SELECT COUNT_BIG(*) FROM ods.user_behavior_raw").fetchone()[0]
        log_load("ODS", "user_behavior_raw", str(RAW_CSV), rows, "SUCCESS", "BULK INSERT", t0)
        print(f"ODS 装载完成：{rows:,} 行，用时 {time.time()-t0:.1f}s")
    finally:
        cn.close()


if __name__ == "__main__":
    main()
