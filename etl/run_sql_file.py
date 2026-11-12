"""按 GO 批次执行 SQL 文件（供各 ETL 步骤与总调度复用）。"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import pyodbc

from config import ODBC_CONN_STR


def connect() -> pyodbc.Connection:
    return pyodbc.connect(ODBC_CONN_STR, autocommit=True, timeout=30)


def run_sql_file(path: str | Path) -> None:
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    batches = [b.strip() for b in re.split(r"(?im)^\s*GO\s*$", text) if b.strip()]
    print(f"\n==> 执行 {path.name} ({len(batches)} 个批次)")
    cn = connect()
    cn.timeout = 0
    try:
        for i, batch in enumerate(batches, 1):
            t0 = time.time()
            try:
                cn.execute(batch)
            except Exception:
                print(f"[失败] 批次 {i}/{len(batches)}:\n{batch[:800]}")
                raise
            print(f"  批次 {i:02d} 完成 ({time.time()-t0:.1f}s)")
    finally:
        cn.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("用法: python etl/run_sql_file.py sql/xx.sql [more.sql...]")
    for f in sys.argv[1:]:
        run_sql_file(f)
