from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List


def collect_integrity(
    store: Dict[str, List[dict]],
    store_path: Path,
    backlog_path: Path,
    now: datetime | None = None,
    check_dependencies: bool = True,
) -> dict:
    checked_at = now or datetime.now(timezone.utc)
    if checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=timezone.utc)
    issues: List[str] = []
    remediations: List[str] = []
    expected_buckets = {"feedback", "uploads", "reviews", "knowledge", "audit_logs"}
    missing = sorted(expected_buckets - set(store.keys()))
    if missing:
        issues.append(f"missing_store_buckets:{','.join(missing)}")
        remediations.append("repair_store_schema:python -c \"from app.repository import load_store;from pathlib import Path;load_store(Path('data/store.json'))\"")

    if not store_path.exists():
        issues.append("store_file_missing")
        remediations.append("create_store_file:python -c \"from app.repository import load_store;from pathlib import Path;load_store(Path('data/store.json'))\"")
    if not backlog_path.exists():
        issues.append("backlog_file_missing")
        remediations.append("restore_backlog_file:ensure docs/implementation-backlog.csv exists")

    if check_dependencies:
        dependency_flags = {
            "fastapi": importlib.util.find_spec("fastapi") is not None,
            "uvicorn": importlib.util.find_spec("uvicorn") is not None,
            "pydantic": importlib.util.find_spec("pydantic") is not None,
        }
        missing_deps = sorted([k for k, ok in dependency_flags.items() if not ok])
        if missing_deps:
            issues.append(f"missing_dependencies:{','.join(missing_deps)}")
            remediations.append("install_dependencies:pip install -r requirements.txt")
    else:
        dependency_flags = {"fastapi": True, "uvicorn": True, "pydantic": True}
        missing_deps = []

    checks = {
        "store_file_present": store_path.exists(),
        "backlog_file_present": backlog_path.exists(),
        "store_schema_complete": len(missing) == 0,
        "dependencies_ready": len(missing_deps) == 0,
    }
    severity = "none"
    if issues:
        if (not checks["dependencies_ready"]) or (not checks["store_file_present"]) or (not checks["backlog_file_present"]):
            severity = "critical"
        else:
            severity = "warning"

    return {
        "status": "ok" if not issues else "degraded",
        "severity": severity,
        "checked_at": checked_at.isoformat(),
        "issue_count": len(issues),
        "issues": issues,
        "remediations": sorted(set(remediations)),
        "checks": checks,
        "store_path": str(store_path),
        "backlog_path": str(backlog_path),
        "dependencies": dependency_flags,
    }
