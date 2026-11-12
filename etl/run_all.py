"""run_all.py — 一键按层执行：数据准备 -> DDL -> ODS -> DWD -> DWS -> ADS -> 质检 -> 导出看板。"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime

from config import DATA_DIR, LOG_DIR, PROJECT_ROOT, RAW_ZIP

PY = sys.executable
LOG = LOG_DIR / f"etl_run_{datetime.now():%Y%m%d_%H%M%S}.log"


def log(msg: str) -> None:
    line = f"[{datetime.now():%H:%M:%S}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run_py(script: str, args: list[str] | None = None) -> None:
    t0 = time.time()
    log(f"运行 {script}{' ' + ' '.join(args) if args else ''}")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run([PY, script] + (args or []), cwd=PROJECT_ROOT, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        log("  " + line)
    if p.returncode != 0:
        for line in (p.stderr or "").splitlines():
            log("  [stderr] " + line)
        raise SystemExit(f"{script} 失败，返回码 {p.returncode}")
    log(f"完成 {script}（{time.time()-t0:.1f}s）")


def run_sql(name: str) -> None:
    run_py("etl/run_sql_file.py", [f"sql/{name}"])


def run_init_sql() -> None:
    t0 = time.time()
    log("初始化数据库与分层 Schema")
    p = subprocess.run(
        ["sqlcmd", "-S", "localhost", "-E", "-b", "-i", str(PROJECT_ROOT / "sql" / "00_init_database.sql")],
        capture_output=True, text=True, encoding="mbcs", errors="replace",
    )
    if p.returncode != 0:
        log(p.stdout or "")
        raise SystemExit("数据库初始化失败")
    log(f"完成 00_init_database.sql（{time.time()-t0:.1f}s）")


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log("=" * 60)
    log("淘宝用户行为离线数仓 ETL 开始")
    log("=" * 60)

    if not RAW_ZIP.exists():
        run_py("etl/00_download_data.py")
    run_py("etl/01_prepare_data.py")

    run_init_sql()
    for ddl in ["10_ods_ddl.sql", "20_dwd_ddl.sql", "30_dws_ddl.sql", "40_ads_ddl.sql"]:
        run_sql(ddl)

    run_py("etl/10_load_ods.py")

    run_sql("21_dwd_load.sql")
    run_sql("31_dws_load.sql")
    run_sql("22_dwd_dim_load.sql")
    run_sql("41_ads_load.sql")

    run_py("etl/03_quality_check.py")
    run_py("etl/04_export_dashboard_data.py")

    log("=" * 60)
    log("全部完成。看板数据已生成到 dashboard/data/")
    log(f"运行日志: {LOG}")


if __name__ == "__main__":
    main()
