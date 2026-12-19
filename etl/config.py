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
PROFILE_JSON = DATA_DIR / "data_profile.json"

ODBC_DRIVER = os.environ.get("DW_ODBC_DRIVER", "ODBC Driver 17 for SQL Server")
ODBC_CONN_STR = (
    f"DRIVER={{{ODBC_DRIVER}}};SERVER={SERVER};DATABASE={DATABASE};"
    "Trusted_Connection=yes;TrustServerCertificate=yes;"
)

for d in (DATA_DIR, LOG_DIR, DASHBOARD_DATA_DIR):
    d.mkdir(parents=True, exist_ok=True)
