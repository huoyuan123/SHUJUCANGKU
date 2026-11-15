"""按 GO 批次执行 SQL 文件（供各 ETL 步骤与总调度复用）。"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

import pyodbc

from config import DATABASE, connection_string


def connect(database: str | None = None) -> pyodbc.Connection:
    return pyodbc.connect(connection_string(database), autocommit=True, timeout=30)


def run_sql_file(path: str | Path, initial_database: str | None = None) -> None:
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    identifier = "[" + DATABASE.replace("]", "]]") + "]"
    literal = DATABASE.replace("'", "''")
    text = text.replace("DB_ID(N'taobao_dw')", f"DB_ID(N'{literal}')")
    text = re.sub(r"\b(CREATE\s+DATABASE|USE)\s+taobao_dw\b",
                  lambda match: match.group(1) + " " + identifier, text, flags=re.I)
    batches = [b.strip() for b in re.split(r"(?im)^\s*GO\s*$", text) if b.strip()]
    print(f"\n==> 执行 {path.name} ({len(batches)} 个批次)")
    cn = connect(initial_database)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial-database", default=None)
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    for f in args.files:
        run_sql_file(f, initial_database=args.initial_database)
