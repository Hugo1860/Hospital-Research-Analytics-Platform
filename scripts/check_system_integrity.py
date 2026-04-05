#!/usr/bin/env python3
from __future__ import annotations

import json
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.integrity import collect_integrity
from app.repository import load_store


def _parse_nonnegative_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("indent must be an integer >= 0") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("indent must be >= 0")
    return value


def _parse_exit_code(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("strict-exit-code must be an integer between 1 and 255") from exc
    if value < 1 or value > 255:
        raise argparse.ArgumentTypeError("strict-exit-code must be between 1 and 255")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Check system integrity and print JSON result.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return non-zero exit code when integrity status is not 'ok'.",
    )
    parser.add_argument(
        "--strict-exit-code",
        type=_parse_exit_code,
        default=1,
        help="Exit code used when --strict is set and integrity status is not 'ok'.",
    )
    parser.add_argument(
        "--output",
        default="",
        help="Optional output file path to persist integrity JSON payload.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress stdout JSON output (useful with --output in automation).",
    )
    parser.add_argument(
        "--indent",
        type=_parse_nonnegative_int,
        default=2,
        help="JSON indent spaces (set 0 for compact one-line JSON).",
    )
    output_mode_group = parser.add_mutually_exclusive_group()
    output_mode_group.add_argument(
        "--status-only",
        action="store_true",
        help="Print only integrity status text to stdout instead of full JSON.",
    )
    output_mode_group.add_argument(
        "--severity-only",
        action="store_true",
        help="Print only integrity severity text to stdout instead of full JSON.",
    )
    output_mode_group.add_argument(
        "--checks-only",
        action="store_true",
        help="Print only integrity checks JSON to stdout instead of full payload.",
    )
    parser.add_argument(
        "--skip-dependency-check",
        action="store_true",
        help="Skip python dependency availability check (useful in offline environments).",
    )
    args = parser.parse_args()

    store_path = ROOT / "data" / "store.json"
    backlog_path = ROOT / "docs" / "implementation-backlog.csv"
    store = load_store(store_path)
    payload = collect_integrity(
        store,
        store_path,
        backlog_path,
        check_dependencies=not args.skip_dependency_check,
    )
    indent = None if args.indent == 0 else args.indent
    serialized = json.dumps(payload, ensure_ascii=False, indent=indent)
    if args.output:
        out_path = Path(args.output)
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(serialized, encoding="utf-8")
        except OSError as exc:
            print(f"failed to write output file '{out_path}': {exc}", file=sys.stderr)
            return 2
    if not args.quiet:
        if args.checks_only:
            print(json.dumps(payload.get("checks", {}), ensure_ascii=False))
        elif args.severity_only:
            print(str(payload.get("severity", "unknown")))
        elif args.status_only:
            print(str(payload.get("status", "unknown")))
        else:
            print(serialized)
    if args.strict and payload.get("status") != "ok":
        return args.strict_exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
