"""Measurements from session logs and the latest eval run (P8). Pure functions, no devices.

Four numbers: reply latency, interruption stop time, wake accuracy and eval pass rate.
"""

from __future__ import annotations

import json
import math
import statistics
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

REPLY_EVENTS = {"Heard", "SummaryRequested"}  # the only events a timed reply can follow


@dataclass
class SessionStats:
    reply_ms: list[float] = field(default_factory=list)
    stop_ms: list[float] = field(default_factory=list)
    interruptions: int = 0
    bad_lines: int = 0
    sessions: int = 0


@dataclass
class EvalStats:
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    wake_passed: int = 0
    wake_total: int = 0  # skipped cases are not counted
    failures: list[str] = field(default_factory=list)


def _number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def parse_session(lines: Iterable[str]) -> SessionStats:
    """One session log (reports/sessions/<id>.jsonl).

    `response_ms` is the latest reply time and repeats on later records, so a reply is counted
    when `replies` goes up. Logs from before P8 have no `replies`: there, a reply is a changed
    value on an event that can be answered (two equal times in a row count once).
    """
    stats = SessionStats(sessions=1)
    replies = 0
    last_ms: float | None = None
    for line in lines:
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            record = None
        if not isinstance(record, dict):
            stats.bad_lines += 1  # e.g. cut off when the program was killed
            continue
        ms = record.get("response_ms")
        count = record.get("replies")
        if _number(count):
            new = count > replies
            replies = count
        else:
            new = record.get("event") in REPLY_EVENTS and ms != last_ms
        if new and _number(ms):
            stats.reply_ms.append(ms)
        last_ms = ms
        if _number(record.get("stop_ms")):
            stats.stop_ms.append(record["stop_ms"])
        if _number(record.get("interruptions")):  # a running total
            stats.interruptions = max(stats.interruptions, record["interruptions"])
    return stats


def combine(sessions: Iterable[SessionStats]) -> SessionStats:
    total = SessionStats()
    for s in sessions:
        total.reply_ms += s.reply_ms
        total.stop_ms += s.stop_ms
        total.interruptions += s.interruptions
        total.bad_lines += s.bad_lines
        total.sessions += s.sessions
    return total


def eval_stats(run: dict[str, Any]) -> EvalStats:
    """Totals from reports/evals-latest.json (written by evals/conftest.py)."""
    stats = EvalStats()
    for case in run.get("cases", []):
        outcome = case["outcome"]
        if outcome == "skipped":
            stats.skipped += 1
            continue
        ok = outcome == "passed"
        if ok:
            stats.passed += 1
        else:
            stats.failed += 1
            stats.failures.append(case["id"])
        if case.get("invariant") == "wake":
            stats.wake_total += 1
            stats.wake_passed += ok
    return stats


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile of a non-empty list."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(pct / 100 * len(ordered)) - 1)]


def _timing(values: list[float]) -> str:
    if not values:
        return "no data"
    return (
        f"p50 {statistics.median(values):.0f} ms · p95 {percentile(values, 95):.0f} ms · "
        f"max {max(values):.0f} ms (n={len(values)})"
    )


def _rate(passed: int, total: int) -> str:
    if not total:
        return "no data"
    pct = math.floor(1000 * passed / total) / 10  # round down: 100% only when all pass
    return f"{pct:.1f}% ({passed}/{total})"


def render(sessions: SessionStats, run: dict[str, Any] | None, generated: str) -> str:
    evals = eval_stats(run or {})
    stop = _timing(sessions.stop_ms)
    untimed = sessions.interruptions - len(sessions.stop_ms)
    if untimed > 0:
        stop += f"; {untimed} interruption(s) with no stop time logged"
    lines = [
        "# Red Water measurements",
        "",
        f"- **Generated:** {generated}",
        f"- **Session logs:** {sessions.sessions}"
        + (f" ({sessions.bad_lines} unreadable line(s) skipped)" if sessions.bad_lines else ""),
        "- **Eval run:** "
        + (
            f"{run.get('timestamp', '?')} at commit {run.get('commit') or '?'}"
            + (" (uncommitted changes)" if run.get("dirty") else "")
            if run
            else "none found (run `make evals`)"
        ),
        "",
        "| Measurement | Value |",
        "|---|---|",
        f"| Reply latency | {_timing(sessions.reply_ms)} |",
        f"| Interruption stop time | {stop} |",
        f"| Wake accuracy (wake evals) | {_rate(evals.wake_passed, evals.wake_total)} |",
        f"| Eval pass rate | {_rate(evals.passed, evals.passed + evals.failed)}"
        + (f", {evals.skipped} skipped" if evals.skipped else "")
        + " |",
        "",
        "## What is measured",
        "",
        "- **Reply latency:** transcript ready → reply handed to the voice. Leaves out "
        "speech-to-text and voice synthesis. Every logged session counts, including ones run "
        "with the scripted `--offline` model.",
        "- **Interruption stop time:** stop requested → speaker silent, using the output delay "
        "the audio device reports. Leaves out the time to detect that someone is talking.",
        "- **Wake accuracy:** share of scripted wake scenarios that behave as expected (text in, "
        "not audio, so speech-to-text mistakes are not covered).",
        "- **Eval pass rate:** all cases in the latest eval run.",
    ]
    if evals.failures:
        lines += ["", "## Failing evals", ""] + [f"- `{f}`" for f in evals.failures]
    return "\n".join(lines) + "\n"
