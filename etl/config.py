"""统一配置：数据库连接与项目路径。"""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"
SQL_DIR = PROJECT_ROOT / "sql"
DASHBOARD_DATA_DIR = PROJECT_ROOT / "dashboard" / "data"

SERVER = os.environ.get("DW_SERVER", "localhost")
DATABASE = os.environ.get("DW_DATABASE", "taobao_dw")

RAW_ZIP = DATA_DIR / "taobao_behavior_sample.zip"
RAW_CSV = DATA_DIR / "UserBehavior_raw.csv"
PROFILE_JSON = Path(os.environ.get("DW_PROFILE_PATH", str(DATA_DIR / "data_profile.json")))

ODBC_DRIVER = os.environ.get("DW_ODBC_DRIVER", "ODBC Driver 17 for SQL Server")


def connection_string(database: str | None = None) -> str:
    def value(text: str) -> str:
        return "{" + text.replace("}", "}}") + "}"
    return (f"DRIVER={value(ODBC_DRIVER)};SERVER={value(SERVER)};"
            f"DATABASE={value(database or DATABASE)};"
            "Trusted_Connection=yes;TrustServerCertificate=yes;")


ODBC_CONN_STR = connection_string()

for d in (DATA_DIR, LOG_DIR, DASHBOARD_DATA_DIR):
    d.mkdir(parents=True, exist_ok=True)
