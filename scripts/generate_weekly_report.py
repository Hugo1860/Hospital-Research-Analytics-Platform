#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.reporting import build_weekly_report, weekly_metrics
from app.repository import load_store


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate weekly pilot report from store.json")
    parser.add_argument("--store", default="data/store.json", help="Path to JSON store file")
    parser.add_argument("--days", type=int, default=7, help="Lookback window in days")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown", help="Output format")
    parser.add_argument("--now", default="", help="Optional ISO datetime anchor, e.g. 2026-03-31T00:00:00+00:00")
    parser.add_argument("--output", default="", help="Optional output file path")
    args = parser.parse_args()

    store = load_store(Path(args.store))
    days = max(1, args.days)
    now = None
    if args.now:
        try:
            now = datetime.fromisoformat(args.now)
        except ValueError as exc:
            raise SystemExit(f"Invalid --now value: {args.now}") from exc
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
    if args.format == "json":
        report = json.dumps(weekly_metrics(store, now=now, days=days), ensure_ascii=False, indent=2)
    else:
        report = build_weekly_report(store, now=now, days=days)

    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(report, encoding="utf-8")
        print(f"Report written to {output}")
        return

    print(report)


if __name__ == "__main__":
    main()
