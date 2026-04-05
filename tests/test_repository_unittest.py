import json
import tempfile
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.repository import DEFAULT_STORE, fresh_store, load_store, normalize_store, save_store


class RepositoryTests(unittest.TestCase):
    def test_load_store_creates_file(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store.json"
            store = load_store(store_path)
            self.assertEqual(store.keys(), DEFAULT_STORE.keys())
            self.assertTrue(store_path.exists())
            on_disk = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(on_disk, fresh_store())

    def test_default_contains_audit_bucket(self):
        self.assertIn("audit_logs", DEFAULT_STORE)

    def test_fresh_store_uses_new_list_instances(self):
        a = fresh_store()
        b = fresh_store()
        a["feedback"].append({"trace_id": "t1"})
        self.assertEqual(b["feedback"], [])

    def test_save_and_reload(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store.json"
            store = load_store(store_path)
            store["feedback"].append({"trace_id": "t1", "type": "inaccurate"})
            store["feedback"].append("bad-row")
            store["unknown"] = [{"x": 1}]  # type: ignore[index]
            save_store(store_path, store)
            reloaded = load_store(store_path)
            self.assertEqual(len(reloaded["feedback"]), 1)
            raw = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertIn("feedback", raw)
            self.assertNotIn("unknown", raw)
            self.assertFalse((store_path.with_suffix(store_path.suffix + ".tmp")).exists())

    def test_save_store_rejects_invalid_store_type(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store.json"
            with self.assertRaises(TypeError):
                save_store(store_path, ["bad"])  # type: ignore[arg-type]

    def test_load_store_recovers_corrupted_json(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store.json"
            store_path.parent.mkdir(parents=True, exist_ok=True)
            store_path.write_text("{broken json", encoding="utf-8")
            recovered = load_store(store_path)
            self.assertEqual(recovered.keys(), DEFAULT_STORE.keys())
            on_disk = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(on_disk.keys(), DEFAULT_STORE.keys())

    def test_load_store_rejects_directory_path(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store-dir"
            store_path.mkdir(parents=True, exist_ok=True)
            with self.assertRaises(IsADirectoryError):
                load_store(store_path)

    def test_load_store_recovers_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store.json"
            store_path.parent.mkdir(parents=True, exist_ok=True)
            store_path.write_bytes(b"\xff\xfe\xfa")
            recovered = load_store(store_path)
            self.assertEqual(recovered.keys(), DEFAULT_STORE.keys())
            on_disk = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(on_disk.keys(), DEFAULT_STORE.keys())

    def test_load_store_normalizes_existing_file_content(self):
        with tempfile.TemporaryDirectory() as td:
            store_path = Path(td) / "store.json"
            store_path.parent.mkdir(parents=True, exist_ok=True)
            store_path.write_text(
                json.dumps(
                    {
                        "feedback": [{"trace_id": "ok"}, "bad"],
                        "uploads": [],
                        "reviews": [],
                        "knowledge": [],
                        "audit_logs": [],
                        "extra": [1, 2, 3],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            normalized = load_store(store_path)
            self.assertEqual(len(normalized["feedback"]), 1)
            self.assertNotIn("extra", normalized)
            on_disk = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertNotIn("extra", on_disk)
            self.assertEqual(len(on_disk["feedback"]), 1)

    def test_normalize_store_drops_invalid_shapes(self):
        raw = {
            "feedback": [{"trace_id": "t1"}, "bad-row", 1],
            "uploads": {"invalid": "not a list"},
            "reviews": "invalid",
            "knowledge": [],
            "audit_logs": [],
        }
        normalized = normalize_store(
            raw
        )
        self.assertEqual(len(normalized["feedback"]), 1)
        self.assertEqual(normalized["feedback"][0]["trace_id"], "t1")
        normalized["feedback"][0]["trace_id"] = "changed"
        self.assertEqual(raw["feedback"][0]["trace_id"], "t1")
        self.assertEqual(normalized["uploads"], [])
        self.assertEqual(normalized["reviews"], [])
        self.assertEqual(DEFAULT_STORE["feedback"], [])


if __name__ == "__main__":
    unittest.main()
