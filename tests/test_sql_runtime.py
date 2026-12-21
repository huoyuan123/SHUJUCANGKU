"""Read-only integration checks for configured SQL execution."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("DW_TEST_SQL") == "1", "set DW_TEST_SQL=1 for local SQL Server checks")
class SqlRuntimeTests(unittest.TestCase):
    def test_cross_theme_matches_exported_snapshot(self):
        probe = """
import importlib, json
from pathlib import Path
from contextlib import closing

export = importlib.import_module("04_export_dashboard_data")
with closing(export.pyodbc.connect(export.ODBC_CONN_STR, autocommit=True)) as cn:
    data = export.build_cross_theme(cn)
snapshot = Path("../dashboard/data/cross_theme.json")
assert data == json.loads(snapshot.read_text(encoding="utf8"))
assert sum(row["segment_total"] for row in data["segments"] if row["rn"] == 1) == 12256906
assert [row["hour_key"] for row in data["hours"]] == list(range(24))
"""
        subprocess.run([sys.executable, "-c", probe], cwd=ROOT / "etl", check=True, timeout=90)

    def test_missing_source_audit_is_reported_before_sql_queries(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run(
                [sys.executable, str(ROOT / "etl/03_quality_check.py")],
                env={**os.environ, "DW_DATABASE": "master", "DW_PROFILE_PATH": str(Path(temp) / "missing-profile.json"),
                     "PYTHONIOENCODING": "utf-8"},
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing-profile.json", result.stderr)

    def test_configured_database_is_used_inside_sql_files(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "probe.sql"
            path.write_text("USE taobao_dw;\nGO\nIF DB_NAME() <> N'master' THROW 50001, 'Wrong database', 1;\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(ROOT / "etl/run_sql_file.py"), str(path)],
                env={**os.environ, "DW_DATABASE": "master", "PYTHONIOENCODING": "utf-8"},
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
