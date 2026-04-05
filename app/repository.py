from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

DEFAULT_STORE: Dict[str, List[dict]] = {
    "feedback": [],
    "uploads": [],
    "reviews": [],
    "knowledge": [],
    "audit_logs": [],
}


def fresh_store() -> Dict[str, List[dict]]:
    return {key: [] for key in DEFAULT_STORE}


def normalize_store(data: object) -> Dict[str, List[dict]]:
    normalized = fresh_store()
    if not isinstance(data, dict):
        return normalized
    for key in normalized.keys():
        value = data.get(key)
        if isinstance(value, list):
            normalized[key] = [dict(item) for item in value if isinstance(item, dict)]
    return normalized


def ensure_store_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.is_dir():
        raise IsADirectoryError(f"Store path points to a directory: {path}")
    if not path.exists():
        path.write_text(json.dumps(fresh_store(), ensure_ascii=False, indent=2), encoding="utf-8")


def load_store(path: Path) -> Dict[str, List[dict]]:
    ensure_store_file(path)
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError):
        # recover from corrupted file by resetting to a valid empty schema
        data = fresh_store()
        save_store(path, data)
    normalized = normalize_store(data)
    if normalized != data:
        save_store(path, normalized)
    return normalized


def save_store(path: Path, store: Dict[str, List[dict]]) -> None:
    if not isinstance(store, dict):
        raise TypeError("store must be a dict")
    ensure_store_file(path)
    normalized = normalize_store(store)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(normalized, f, ensure_ascii=False, indent=2)
    tmp.replace(path)
