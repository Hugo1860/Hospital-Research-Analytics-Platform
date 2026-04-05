from __future__ import annotations

import fnmatch
import hashlib
import tarfile
import zipfile
from pathlib import Path

DEFAULT_EXCLUDES = {".git", ".venv", "__pycache__", ".pytest_cache"}


def should_exclude(path: Path, root: Path, patterns: set[str]) -> bool:
    rel = path.relative_to(root).as_posix()
    for part in path.parts:
        if part in DEFAULT_EXCLUDES:
            return True
    for pattern in patterns:
        if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(path.name, pattern):
            return True
    return False


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(8192)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def package_project(root: Path, output: Path, fmt: str, extra_excludes: set[str] | None = None) -> Path:
    patterns = set(extra_excludes or set())
    output.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "tar.gz":
        with tarfile.open(output, "w:gz") as tar:
            for item in root.rglob("*"):
                if should_exclude(item, root, patterns):
                    continue
                arcname = root.name / item.relative_to(root)
                tar.add(item, arcname=str(arcname))
        return output

    if fmt == "zip":
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in root.rglob("*"):
                if item.is_dir() or should_exclude(item, root, patterns):
                    continue
                arcname = root.name / item.relative_to(root)
                zf.write(item, arcname=str(arcname))
        return output

    raise ValueError(f"Unsupported format: {fmt}")


def package_preview(root: Path, extra_excludes: set[str] | None = None, sample_limit: int = 20) -> dict:
    patterns = set(extra_excludes or set())
    files = 0
    total_bytes = 0
    sample: list[str] = []
    for item in root.rglob("*"):
        if item.is_dir() or should_exclude(item, root, patterns):
            continue
        files += 1
        total_bytes += item.stat().st_size
        if len(sample) < sample_limit:
            sample.append(item.relative_to(root).as_posix())
    return {"files": files, "total_bytes": total_bytes, "sample": sample, "exclude": sorted(patterns)}
