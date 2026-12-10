"""Record each eval run in reports/evals-latest.json, which `make metrics` reads (P8)."""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "evals-latest.json"
SCENARIOS = Path(__file__).parent / "scenarios"

_outcomes: dict[str, str] = {}


def _invariant(test_id: str) -> str | None:
    """'...::test_scenario[wake_x]' -> that scenario's invariant."""
    _, bracket, name = test_id.partition("test_scenario[")
    if not bracket:
        return None
    name = name.rstrip("]")
    try:
        data = json.loads((SCENARIOS / f"{name}.json").read_text(encoding="utf-8"))
        return data["invariant"]
    except (OSError, ValueError, KeyError):
        return name.split("_")[0]  # a broken file still counts: files are <invariant>_<case>


def _git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def pytest_sessionstart(session: pytest.Session) -> None:
    _outcomes.clear()
    REPORT.unlink(missing_ok=True)  # a crashed run must not leave the previous result


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.failed:
        _outcomes[report.nodeid] = "failed"  # setup, call or teardown
    elif report.skipped:
        _outcomes.setdefault(report.nodeid, "skipped")
    elif report.when == "call":
        _outcomes.setdefault(report.nodeid, "passed")


def pytest_sessionfinish(session: pytest.Session) -> None:
    if not _outcomes:  # nothing ran (e.g. --collect-only or a collection error)
        return
    run = {
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": _git("rev-parse", "--short", "HEAD"),
        "dirty": bool(_git("status", "--porcelain")),
        "cases": [
            {"id": test_id, "invariant": _invariant(test_id), "outcome": outcome}
            for test_id, outcome in _outcomes.items()
        ],
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
