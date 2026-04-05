import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ReportScriptTests(unittest.TestCase):
    def test_generate_weekly_report_writes_markdown_file(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            store_path = td_path / "store.json"
            report_path = td_path / "weekly.md"
            store_path.write_text(
                json.dumps(
                    {
                        "feedback": [{"type": "inaccurate", "status": "open", "timestamp": "2026-03-30T10:00:00+00:00"}],
                        "uploads": [],
                        "reviews": [],
                        "knowledge": [],
                        "audit_logs": [{"action": "query", "timestamp": "2026-03-30T09:00:00+00:00", "detail": {"risk_level": "high"}}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "generate_weekly_report.py"),
                "--store",
                str(store_path),
                "--days",
                "7",
                "--output",
                str(report_path),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertIn("Report written to", result.stdout)
            self.assertTrue(report_path.exists())
            content = report_path.read_text(encoding="utf-8")
            self.assertIn("# 试点周报（自动生成）", content)
            self.assertIn("高风险 Query 数", content)

    def test_generate_weekly_report_prints_to_stdout(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store.json"
            store_path.write_text(
                json.dumps(
                    {
                        "feedback": [],
                        "uploads": [],
                        "reviews": [],
                        "knowledge": [],
                        "audit_logs": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "generate_weekly_report.py"),
                "--store",
                str(store_path),
                "--days",
                "0",
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertIn("# 试点周报（自动生成）", result.stdout)
            self.assertIn("Query 总量：0", result.stdout)

    def test_generate_weekly_report_json_format(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            store_path = td_path / "store.json"
            output_path = td_path / "weekly.json"
            store_path.write_text(
                json.dumps(
                    {
                        "feedback": [],
                        "uploads": [],
                        "reviews": [],
                        "knowledge": [],
                        "audit_logs": [{"action": "query", "timestamp": "2026-03-30T09:00:00+00:00", "detail": {"risk_level": "high"}}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "generate_weekly_report.py"),
                "--store",
                str(store_path),
                "--days",
                "7",
                "--format",
                "json",
                "--now",
                "2026-03-31T00:00:00+00:00",
                "--output",
                str(output_path),
            ]
            subprocess.run(cmd, capture_output=True, text=True, check=True)
            payload = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertIn("query_count", payload)
            self.assertIn("high_risk_ratio", payload)
            self.assertTrue(payload["window_end"].startswith("2026-03-31T00:00:00"))

    def test_generate_weekly_report_rejects_invalid_now(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store.json"
            store_path.write_text(
                json.dumps(
                    {
                        "feedback": [],
                        "uploads": [],
                        "reviews": [],
                        "knowledge": [],
                        "audit_logs": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "generate_weekly_report.py"),
                "--store",
                str(store_path),
                "--now",
                "invalid-datetime",
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Invalid --now value", result.stderr + result.stdout)

    def test_generate_weekly_report_naive_now_assumes_utc(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            store_path = td_path / "store.json"
            output_path = td_path / "weekly.json"
            store_path.write_text(
                json.dumps(
                    {
                        "feedback": [],
                        "uploads": [],
                        "reviews": [],
                        "knowledge": [],
                        "audit_logs": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "generate_weekly_report.py"),
                "--store",
                str(store_path),
                "--format",
                "json",
                "--now",
                "2026-03-31T00:00:00",
                "--output",
                str(output_path),
            ]
            subprocess.run(cmd, capture_output=True, text=True, check=True)
            payload = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["window_end"], "2026-03-31T00:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
