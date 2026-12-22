"""Exercise downloads against a local Range server, never fabricated production data."""
from __future__ import annotations

import hashlib
import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class DownloadTests(unittest.TestCase):
    def test_cache_cannot_be_relabelled_to_another_source(self):
        self.check_cached_rejected("http://127.0.0.1:1/other.zip")

    def test_cache_must_match_recorded_hash(self):
        self.check_cached_rejected("http://127.0.0.1:1/original.zip", bad_hash=True)

    def test_cache_must_match_explicit_expected_size(self):
        self.check_cached_rejected("http://127.0.0.1:1/original.zip", wrong_size=True)

    def check_cached_rejected(self, requested_url, bad_hash=False, wrong_size=False):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cache.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("fixture.csv", "header\n")
            original = {"source_url": "http://127.0.0.1:1/original.zip", "bytes": path.stat().st_size,
                        "sha256": "0" * 64 if bad_hash else hashlib.sha256(path.read_bytes()).hexdigest(),
                        "zip_crc_verified": True}
            manifest = path.with_suffix(".source.json")
            manifest.write_text(json.dumps(original), encoding="utf-8")
            args = [sys.executable, str(ROOT / "etl/00_download_data.py"), "--url", requested_url, "--out", str(path)]
            if wrong_size:
                args += ["--size", str(path.stat().st_size + 1)]
            result = subprocess.run(args, capture_output=True, timeout=10)
            self.assertNotEqual(result.returncode, 0, "cache must be checked against its existing provenance")
            self.assertEqual(json.loads(manifest.read_text(encoding="utf-8")), original)

    def run_download(self, payload: bytes):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                header = self.headers.get("Range", "")
                if header.startswith("bytes="):
                    lo, hi = map(int, header[6:].split("-"))
                    hi = min(hi, len(payload) - 1)
                    body = payload[lo:hi + 1]
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {lo}-{hi}/{len(payload)}")
                else:
                    body = payload
                    self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "data.zip"
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                result = subprocess.run(
                    [sys.executable, str(ROOT / "etl/00_download_data.py"),
                     "--url", f"http://127.0.0.1:{server.server_port}/data.zip",
                     "--out", str(out), "--size", "0", "--workers", "2"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                )
                manifest_path = out.with_suffix(".source.json")
                manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else None
                return result, out.read_bytes() if out.exists() else None, manifest
            finally:
                server.shutdown()
                server.server_close()
                worker.join()

    def test_rejects_html_even_when_download_size_matches(self):
        result, output, manifest = self.run_download(b"<!doctype html><title>Challenge page</title>")
        self.assertNotEqual(result.returncode, 0, "HTML must not be accepted as the dataset ZIP")
        self.assertIsNone(output)
        self.assertIsNone(manifest)

    def test_valid_zip_has_source_and_integrity_evidence(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("fixture.csv", "user_id,item_id,behavior_type,user_geohash,item_category,time\n")
        payload = archive.getvalue()
        result, output, manifest = self.run_download(payload)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(output, payload)
        self.assertIsNotNone(manifest, "a successful download must record source provenance")
        self.assertEqual(manifest["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(manifest["bytes"], len(payload))
        self.assertTrue(manifest["zip_crc_verified"])


class PreparationTests(unittest.TestCase):
    def test_hourly_repeated_actions_are_preserved_and_rejections_accounted(self):
        sys.path.insert(0, str(ROOT / "etl"))
        spec = importlib.util.spec_from_file_location("prepare_under_test", ROOT / "etl/01_prepare_data.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        rows = [
            "1,10,1,,100,2014-11-18 00",
            "1,10,1,,100,2014-11-18 00",
            "1,11,4,,100,2014-12-12 01",
            "-1,10,1,,100,2014-11-18 00",
            "1,10,1,,100,bad-time",
            "1,10,9,,100,2014-11-18 00",
            "1,10,1,,100,2015-01-01 00",
            "bad,fields",
            "not-an-id,10,1,,100,2014-11-18 00",
        ]
        with tempfile.TemporaryDirectory() as temp:
            module.RAW_ZIP = Path(temp) / "fixture.zip"
            module.RAW_CSV = Path(temp) / "raw.csv"
            module.PROFILE_JSON = Path(temp) / "profile.json"
            with zipfile.ZipFile(module.RAW_ZIP, "w") as archive:
                archive.writestr("fixture.csv", "\n".join(rows))
            with contextlib.redirect_stdout(io.StringIO()):
                module.main()
            profile = json.loads(module.PROFILE_JSON.read_text(encoding="utf-8"))
            self.assertEqual(profile["rows_read"], 9)
            self.assertEqual(profile["rows_kept"], 7)
            self.assertEqual(profile.get("dwd_accepted_behavior_count"), 3)
            self.assertEqual(profile.get("dwd_rejected_rows"), 4)
            self.assertEqual(sum(profile["dwd_rejection_reasons"].values()), 4)
            self.assertEqual(module.RAW_CSV.read_text().splitlines().count(rows[0]), 2)


if __name__ == "__main__":
    unittest.main()
