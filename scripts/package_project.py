#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.packaging import package_preview, package_project, sha256_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Package project files for local download")
    parser.add_argument("--root", default=".", help="Project root directory")
    parser.add_argument("--format", choices=["tar.gz", "zip"], default="tar.gz", help="Archive format")
    parser.add_argument("--output", default="", help="Output archive path")
    parser.add_argument("--checksum-file", default="", help="Optional path to write SHA256 checksum")
    parser.add_argument("--exclude", action="append", default=[], help="Additional glob pattern(s) to exclude")
    parser.add_argument("--preview", action="store_true", help="Preview packaging result without creating archive")
    parser.add_argument("--sample-limit", type=int, default=20, help="Sample file count for preview mode")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if args.preview:
        sample_limit = max(1, min(args.sample_limit, 100))
        preview = package_preview(root, set(args.exclude), sample_limit=sample_limit)
        preview["sample_limit"] = sample_limit
        print(json.dumps(preview, ensure_ascii=False, indent=2))
        return

    if args.output:
        output = Path(args.output).resolve()
    else:
        suffix = ".tar.gz" if args.format == "tar.gz" else ".zip"
        output = root.parent / f"{root.name}-package{suffix}"

    archive = package_project(root, output, args.format, set(args.exclude))
    digest = sha256_file(archive)
    if args.checksum_file:
        checksum_path = Path(args.checksum_file).resolve()
        checksum_path.parent.mkdir(parents=True, exist_ok=True)
        checksum_path.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    print(f"Archive: {archive}")
    print(f"SHA256: {digest}")


if __name__ == "__main__":
    main()
