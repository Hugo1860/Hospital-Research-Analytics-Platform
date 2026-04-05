import json
import subprocess
import tempfile
import unittest
import importlib.util
import argparse
from unittest.mock import patch
from io import StringIO
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.integrity import collect_integrity

_SPEC = importlib.util.spec_from_file_location(
    "check_system_integrity_script",
    ROOT / "scripts" / "check_system_integrity.py",
)
assert _SPEC and _SPEC.loader
check_system_integrity_script = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check_system_integrity_script)


class IntegrityTests(unittest.TestCase):
    def test_parse_exit_code_rejects_non_numeric_value(self):
        with self.assertRaises(argparse.ArgumentTypeError) as cm:
            check_system_integrity_script._parse_exit_code("abc")
        self.assertEqual(str(cm.exception), "strict-exit-code must be an integer between 1 and 255")

    def test_parse_nonnegative_int_rejects_non_numeric_value(self):
        with self.assertRaises(argparse.ArgumentTypeError) as cm:
            check_system_integrity_script._parse_nonnegative_int("abc")
        self.assertEqual(str(cm.exception), "indent must be an integer >= 0")

    def test_collect_integrity_reports_missing_buckets(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            store_path = td_path / "store.json"
            store_path.write_text("{}", encoding="utf-8")
            backlog = td_path / "backlog.csv"
            backlog.write_text("epic,status\nx,DONE\n", encoding="utf-8")
            payload = collect_integrity({}, store_path, backlog, now=datetime(2026, 3, 31, 0, 0, tzinfo=timezone.utc))
            self.assertEqual(payload["status"], "degraded")
            self.assertIn(payload["severity"], {"warning", "critical"})
            self.assertEqual(payload["checked_at"], "2026-03-31T00:00:00+00:00")
            self.assertTrue(any(item.startswith("missing_store_buckets:") for item in payload["issues"]))
            self.assertTrue(any(item.startswith("repair_store_schema:") for item in payload["remediations"]))
            self.assertIn("checks", payload)
            self.assertFalse(payload["checks"]["store_schema_complete"])

    def test_collect_integrity_skip_dependency_check_sets_ready(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            store_path = td_path / "store.json"
            store_path.write_text("{}", encoding="utf-8")
            backlog = td_path / "backlog.csv"
            backlog.write_text("epic,status\nx,DONE\n", encoding="utf-8")
            payload = collect_integrity(
                {
                    "feedback": [],
                    "uploads": [],
                    "reviews": [],
                    "knowledge": [],
                    "audit_logs": [],
                },
                store_path,
                backlog,
                now=datetime(2026, 3, 31, 0, 0, tzinfo=timezone.utc),
                check_dependencies=False,
            )
            self.assertTrue(payload["checks"]["dependencies_ready"])
            self.assertEqual(payload["status"], "ok")

    def test_check_system_integrity_script_outputs_json(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py")]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        payload = json.loads(result.stdout)
        self.assertIn("status", payload)
        self.assertIn("severity", payload)
        self.assertIn("checked_at", payload)
        self.assertIn("issue_count", payload)
        self.assertIn("dependencies", payload)
        self.assertIn("remediations", payload)
        self.assertIn("checks", payload)

    def test_check_system_integrity_quiet_suppresses_stdout(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--quiet"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "")

    def test_check_system_integrity_indent_zero_outputs_compact_json(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--indent", "0"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertNotIn("\n", result.stdout.strip())
        payload = json.loads(result.stdout)
        self.assertIn("status", payload)

    def test_check_system_integrity_status_only(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--status-only"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertIn(result.stdout.strip(), {"ok", "degraded"})

    def test_check_system_integrity_status_only_respects_quiet(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--status-only", "--quiet"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "")

    def test_check_system_integrity_severity_only(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--severity-only"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertIn(result.stdout.strip(), {"none", "warning", "critical"})

    def test_check_system_integrity_severity_only_respects_quiet(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--severity-only", "--quiet"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "")

    def test_check_system_integrity_checks_only(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--checks-only"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        checks = json.loads(result.stdout)
        self.assertIsInstance(checks, dict)
        self.assertIn("store_schema_complete", checks)

    def test_check_system_integrity_skip_dependency_check(self):
        cmd = [
            sys.executable,
            str(ROOT / "scripts" / "check_system_integrity.py"),
            "--skip-dependency-check",
            "--checks-only",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        checks = json.loads(result.stdout)
        self.assertTrue(checks["dependencies_ready"])

    def test_check_system_integrity_checks_only_respects_quiet(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--checks-only", "--quiet"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.strip(), "")

    def test_check_system_integrity_rejects_multiple_output_modes(self):
        cmd = [
            sys.executable,
            str(ROOT / "scripts" / "check_system_integrity.py"),
            "--checks-only",
            "--severity-only",
            "--status-only",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not allowed with argument", result.stderr)

    def test_check_system_integrity_status_only_still_writes_full_json_output(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "integrity.json"
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "check_system_integrity.py"),
                "--status-only",
                "--output",
                str(out_path),
                "--quiet",
            ]
            subprocess.run(cmd, capture_output=True, text=True, check=True)
            payload = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertIn("status", payload)
            self.assertIn("issue_count", payload)

    def test_check_system_integrity_checks_only_still_writes_full_json_output(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "integrity.json"
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "check_system_integrity.py"),
                "--checks-only",
                "--output",
                str(out_path),
                "--quiet",
            ]
            subprocess.run(cmd, capture_output=True, text=True, check=True)
            payload = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertIn("status", payload)
            self.assertIn("severity", payload)
            self.assertIn("checks", payload)
            self.assertIsInstance(payload["checks"], dict)

    def test_check_system_integrity_cli_returns_error_when_output_is_directory(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "out_dir"
            out_path.mkdir()
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "check_system_integrity.py"),
                "--output",
                str(out_path),
                "--quiet",
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(f"failed to write output file '{out_path}'", result.stderr)

    def test_check_system_integrity_cli_write_failure_suppresses_stdout(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "out_dir"
            out_path.mkdir()
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "check_system_integrity.py"),
                "--output",
                str(out_path),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")

    def test_check_system_integrity_rejects_negative_indent(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--indent", "-1"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("indent must be >= 0", result.stderr)

    def test_check_system_integrity_rejects_non_numeric_indent(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--indent", "xyz"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("indent must be an integer >= 0", result.stderr)

    def test_check_system_integrity_rejects_invalid_strict_exit_code(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--strict-exit-code", "0"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("strict-exit-code must be between 1 and 255", result.stderr)

    def test_check_system_integrity_rejects_strict_exit_code_above_range(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--strict-exit-code", "300"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("strict-exit-code must be between 1 and 255", result.stderr)

    def test_check_system_integrity_rejects_non_numeric_strict_exit_code(self):
        cmd = [sys.executable, str(ROOT / "scripts" / "check_system_integrity.py"), "--strict-exit-code", "abc"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("strict-exit-code must be an integer between 1 and 255", result.stderr)

    def test_check_system_integrity_strict_returns_nonzero_when_degraded(self):
        with patch.object(check_system_integrity_script, "load_store", return_value={}):
            with patch.object(
                check_system_integrity_script,
                "collect_integrity",
                return_value={"status": "degraded", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
            ):
                with patch.object(sys, "argv", ["check_system_integrity.py", "--strict", "--quiet"]):
                    code = check_system_integrity_script.main()
        self.assertEqual(code, 1)

    def test_check_system_integrity_strict_allows_custom_exit_code(self):
        with patch.object(check_system_integrity_script, "load_store", return_value={}):
            with patch.object(
                check_system_integrity_script,
                "collect_integrity",
                return_value={"status": "degraded", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
            ):
                with patch.object(
                    sys,
                    "argv",
                    ["check_system_integrity.py", "--strict", "--strict-exit-code", "7", "--quiet"],
                ):
                    code = check_system_integrity_script.main()
        self.assertEqual(code, 7)

    def test_check_system_integrity_strict_accepts_lower_bound_exit_code(self):
        with patch.object(check_system_integrity_script, "load_store", return_value={}):
            with patch.object(
                check_system_integrity_script,
                "collect_integrity",
                return_value={"status": "degraded", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
            ):
                with patch.object(
                    sys,
                    "argv",
                    ["check_system_integrity.py", "--strict", "--strict-exit-code", "1", "--quiet"],
                ):
                    code = check_system_integrity_script.main()
        self.assertEqual(code, 1)

    def test_check_system_integrity_strict_accepts_upper_bound_exit_code(self):
        with patch.object(check_system_integrity_script, "load_store", return_value={}):
            with patch.object(
                check_system_integrity_script,
                "collect_integrity",
                return_value={"status": "degraded", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
            ):
                with patch.object(
                    sys,
                    "argv",
                    ["check_system_integrity.py", "--strict", "--strict-exit-code", "255", "--quiet"],
                ):
                    code = check_system_integrity_script.main()
        self.assertEqual(code, 255)

    def test_check_system_integrity_custom_exit_code_is_ignored_without_strict(self):
        with patch.object(check_system_integrity_script, "load_store", return_value={}):
            with patch.object(
                check_system_integrity_script,
                "collect_integrity",
                return_value={"status": "degraded", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
            ):
                with patch.object(
                    sys,
                    "argv",
                    ["check_system_integrity.py", "--strict-exit-code", "9", "--quiet"],
                ):
                    code = check_system_integrity_script.main()
        self.assertEqual(code, 0)

    def test_check_system_integrity_strict_returns_zero_when_ok(self):
        with patch.object(check_system_integrity_script, "load_store", return_value={}):
            with patch.object(
                check_system_integrity_script,
                "collect_integrity",
                return_value={"status": "ok", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
            ):
                with patch.object(sys, "argv", ["check_system_integrity.py", "--strict", "--quiet"]):
                    code = check_system_integrity_script.main()
        self.assertEqual(code, 0)

    def test_check_system_integrity_output_writes_file(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "nested" / "integrity.json"
            with patch.object(check_system_integrity_script, "load_store", return_value={}):
                with patch.object(
                    check_system_integrity_script,
                    "collect_integrity",
                    return_value={"status": "ok", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
                ):
                    with patch.object(sys, "argv", ["check_system_integrity.py", "--output", str(out_path), "--quiet"]):
                        code = check_system_integrity_script.main()
            self.assertEqual(code, 0)
            payload = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "ok")

    def test_check_system_integrity_output_directory_returns_error(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "as_dir"
            out_path.mkdir()
            with patch.object(check_system_integrity_script, "load_store", return_value={}):
                with patch.object(
                    check_system_integrity_script,
                    "collect_integrity",
                    return_value={"status": "ok", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
                ):
                    with patch.object(sys, "argv", ["check_system_integrity.py", "--output", str(out_path), "--quiet"]):
                        with patch("sys.stderr", new_callable=StringIO) as stderr_buf:
                            code = check_system_integrity_script.main()
            self.assertEqual(code, 2)
            self.assertIn(f"failed to write output file '{out_path}'", stderr_buf.getvalue())

    def test_check_system_integrity_write_failure_does_not_print_payload(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "as_dir"
            out_path.mkdir()
            with patch.object(check_system_integrity_script, "load_store", return_value={}):
                with patch.object(
                    check_system_integrity_script,
                    "collect_integrity",
                    return_value={"status": "ok", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
                ):
                    with patch.object(sys, "argv", ["check_system_integrity.py", "--output", str(out_path)]):
                        with patch("sys.stderr", new_callable=StringIO):
                            with patch("sys.stdout", new_callable=StringIO) as stdout_buf:
                                code = check_system_integrity_script.main()
            self.assertEqual(code, 2)
            self.assertEqual(stdout_buf.getvalue(), "")

    def test_check_system_integrity_write_failure_overrides_strict_exit_code(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "as_dir"
            out_path.mkdir()
            with patch.object(check_system_integrity_script, "load_store", return_value={}):
                with patch.object(
                    check_system_integrity_script,
                    "collect_integrity",
                    return_value={"status": "degraded", "issues": ["x"], "checked_at": "2026-01-01T00:00:00+00:00"},
                ):
                    with patch.object(
                        sys,
                        "argv",
                        [
                            "check_system_integrity.py",
                            "--strict",
                            "--strict-exit-code",
                            "9",
                            "--output",
                            str(out_path),
                            "--quiet",
                        ],
                    ):
                        with patch("sys.stderr", new_callable=StringIO):
                            code = check_system_integrity_script.main()
            self.assertEqual(code, 2)

    def test_check_system_integrity_output_respects_indent_zero(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "integrity.json"
            with patch.object(check_system_integrity_script, "load_store", return_value={}):
                with patch.object(
                    check_system_integrity_script,
                    "collect_integrity",
                    return_value={"status": "ok", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
                ):
                    with patch.object(
                        sys,
                        "argv",
                        ["check_system_integrity.py", "--output", str(out_path), "--indent", "0", "--quiet"],
                    ):
                        code = check_system_integrity_script.main()
            self.assertEqual(code, 0)
            text = out_path.read_text(encoding="utf-8").strip()
            self.assertNotIn("\n", text)
            self.assertEqual(json.loads(text)["status"], "ok")

    def test_check_system_integrity_strict_with_output_writes_and_fails(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = Path(td) / "integrity.json"
            with patch.object(check_system_integrity_script, "load_store", return_value={}):
                with patch.object(
                    check_system_integrity_script,
                    "collect_integrity",
                    return_value={"status": "degraded", "issues": ["x"], "checked_at": "2026-01-01T00:00:00+00:00"},
                ):
                    with patch.object(
                        sys,
                        "argv",
                        ["check_system_integrity.py", "--strict", "--output", str(out_path), "--quiet"],
                    ):
                        code = check_system_integrity_script.main()
            self.assertEqual(code, 1)
            payload = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "degraded")

    def test_check_system_integrity_quiet_strict_suppresses_stdout(self):
        with patch.object(check_system_integrity_script, "load_store", return_value={}):
            with patch.object(
                check_system_integrity_script,
                "collect_integrity",
                return_value={"status": "degraded", "issues": [], "checked_at": "2026-01-01T00:00:00+00:00"},
            ):
                with patch.object(sys, "argv", ["check_system_integrity.py", "--strict", "--quiet"]):
                    buf = StringIO()
                    with redirect_stdout(buf):
                        code = check_system_integrity_script.main()
        self.assertEqual(code, 1)
        self.assertEqual(buf.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
