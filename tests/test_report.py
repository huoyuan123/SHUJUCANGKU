"""The report must be portable, use the course template and fill real members."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from docx import Document

ROOT = Path(__file__).resolve().parents[1]


class ReportTests(unittest.TestCase):
    def test_generates_from_project_template_and_preserves_source(self):
        template = ROOT / "期末大作业文档模版.docx"
        original_hash = hashlib.sha256(template.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.docx"
            result = subprocess.run(
                [os.environ.get("DW_DOC_PYTHON", sys.executable), str(ROOT / "docs/generate_report.py"), "--output", str(output)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue(output.is_file())
            doc = Document(output)
            self.assertEqual(doc.paragraphs[0].text, "淘宝用户行为数仓系统的设计与实现")
            self.assertEqual(len(doc.sections), 2)
            self.assertEqual(len(doc.tables[0].rows), 5)
            for row, expected in zip(doc.tables[0].rows[1:], ["经伟昊", "霍俊燃", "郑宗豪", "杜奕含"]):
                self.assertEqual(row.cells[0].text, expected + "\n学号：")
                self.assertEqual(row.cells[1].text, "共同参与项目开发")
            expected_headings = [p.text for p in Document(template).paragraphs if p.style.name in ["Heading 2", "Heading 3"]]
            actual_headings = [p.text for p in doc.paragraphs if p.style.name in ["Heading 2", "Heading 3"]]
            self.assertEqual(actual_headings, expected_headings)
            text = "\n".join(p.text for p in doc.paragraphs)
            self.assertIn("12,256,906", text)
            self.assertIn("小时", text)
            self.assertIn("不是顺序", text)
            self.assertNotIn("49.31% 的记录为完全重复日志", text)
        self.assertEqual(hashlib.sha256(template.read_bytes()).hexdigest(), original_hash)
