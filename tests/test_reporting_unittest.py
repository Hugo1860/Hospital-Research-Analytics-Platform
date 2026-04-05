import unittest
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.reporting import build_weekly_report, weekly_metrics


class ReportingTests(unittest.TestCase):
    def test_weekly_metrics_counts_queries_and_feedback(self):
        now = datetime(2026, 3, 30, 12, 0, tzinfo=timezone.utc)
        store = {
            "audit_logs": [
                {"action": "query", "timestamp": "2026-03-29T10:00:00+00:00", "detail": {"risk_level": "high"}},
                {"action": "query", "timestamp": "2026-03-28T10:00:00+00:00", "detail": {"risk_level": "low"}},
                {"action": "upload", "timestamp": "2026-03-29T10:00:00+00:00", "detail": {}},
            ],
            "feedback": [
                {"type": "inaccurate", "status": "open", "timestamp": "2026-03-29T11:00:00+00:00"},
                {"type": "outdated", "status": "resolved", "timestamp": "2026-03-27T11:00:00+00:00"},
            ],
        }
        metrics = weekly_metrics(store, now=now, days=7)
        self.assertEqual(metrics["query_count"], 2)
        self.assertEqual(metrics["high_risk_count"], 1)
        self.assertEqual(metrics["negative_feedback_count"], 2)
        self.assertEqual(metrics["feedback_status"]["open"], 1)
        self.assertEqual(metrics["feedback_status"]["resolved"], 1)

    def test_build_weekly_report_contains_sections(self):
        now = datetime(2026, 3, 30, 12, 0, tzinfo=timezone.utc)
        report = build_weekly_report({"audit_logs": [], "feedback": []}, now=now, days=7)
        self.assertIn("# 试点周报（自动生成）", report)
        self.assertIn("## 反馈状态分布", report)

    def test_weekly_metrics_clamps_non_positive_days(self):
        now = datetime(2026, 3, 30, 12, 0, tzinfo=timezone.utc)
        store = {"audit_logs": [], "feedback": []}
        metrics = weekly_metrics(store, now=now, days=0)
        self.assertEqual(metrics["window_start"], "2026-03-29T12:00:00+00:00")
        self.assertEqual(metrics["window_end"], "2026-03-30T12:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
