#!/usr/bin/env python3
"""`make metrics`: session logs + latest eval run -> reports/metrics-latest.md (P8)."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from redwater.metrics import combine, parse_session, render

ROOT = Path(__file__).resolve().parents[1]


def build_report(reports: Path) -> str:
    sessions = combine(
        parse_session(path.read_text(encoding="utf-8", errors="replace").splitlines())
        for path in sorted((reports / "sessions").glob("*.jsonl"))
    )
    try:
        run = json.loads((reports / "evals-latest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        run = None
    return render(sessions, run, datetime.now(UTC).isoformat(timespec="seconds"))


def main(reports: Path = ROOT / "reports") -> int:
    report = build_report(reports)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "metrics-latest.md").write_text(report, encoding="utf-8")
    print(report)
    print(f"Written: {reports / 'metrics-latest.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
