import subprocess
import tempfile
import unittest
import zipfile
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class PackageScriptTests(unittest.TestCase):
    def test_package_project_creates_tar_gz(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "pkg.tar.gz"
            checksum = Path(td) / "pkg.sha256"
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "package_project.py"),
                "--root",
                str(ROOT),
                "--format",
                "tar.gz",
                "--output",
                str(output),
                "--checksum-file",
                str(checksum),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertTrue(output.exists())
            self.assertTrue(checksum.exists())
            self.assertIn("Archive:", result.stdout)
            self.assertIn("SHA256:", result.stdout)
            self.assertIn("pkg.tar.gz", checksum.read_text(encoding="utf-8"))

    def test_package_project_creates_zip(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "pkg.zip"
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "package_project.py"),
                "--root",
                str(ROOT),
                "--format",
                "zip",
                "--output",
                str(output),
            ]
            subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertTrue(output.exists())
            self.assertGreater(output.stat().st_size, 0)

    def test_package_project_honors_extra_exclude_glob(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "pkg.zip"
            cmd = [
                sys.executable,
                str(ROOT / "scripts" / "package_project.py"),
                "--root",
                str(ROOT),
                "--format",
                "zip",
                "--output",
                str(output),
                "--exclude",
                "README.md",
            ]
            subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertTrue(output.exists())
            with zipfile.ZipFile(output, "r") as zf:
                names = set(zf.namelist())
            self.assertNotIn(f"{ROOT.name}/README.md", names)

    def test_package_project_preview_mode(self):
        cmd = [
            sys.executable,
            str(ROOT / "scripts" / "package_project.py"),
            "--root",
            str(ROOT),
            "--preview",
            "--exclude",
            "*.md",
            "--sample-limit",
            "3",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["sample_limit"], 3)
        self.assertIn("files", payload)
        self.assertIn("total_bytes", payload)
        self.assertLessEqual(len(payload["sample"]), 3)


if __name__ == "__main__":
    unittest.main()
