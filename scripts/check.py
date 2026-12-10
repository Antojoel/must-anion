#!/usr/bin/env python3
"""The `make check` gate: run every step, print a summary, write reports/check-latest.{json,md}.

Every step runs even if an earlier one fails, so one run shows everything that is wrong.
Exit code is 0 only if all steps pass. Agents and the overnight run read the JSON report.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "reports"


@dataclass
class Step:
    name: str
    cmd: list[str]
    junit: bool = False  # pytest step: collect counts and failing test names


@dataclass
class StepResult:
    name: str
    cmd: str
    passed: bool
    duration_s: float
    counts: dict[str, int] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)
    output_tail: str = ""


def default_steps() -> list[Step]:
    py = [sys.executable, "-m"]
    return [
        Step("lint", [*py, "ruff", "check", "."]),
        Step("format", [*py, "ruff", "format", "--check", "."]),
        Step("tests", [*py, "pytest", "tests", "-q"], junit=True),
        Step("evals", [*py, "pytest", "evals", "-q"], junit=True),
    ]


def parse_junit(path: Path) -> tuple[dict[str, int], list[str]]:
    """Counts and failing test ids from a pytest JUnit XML file."""
    if not path.exists() or path.stat().st_size == 0:
        return {}, []
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    failures: list[str] = []
    for case in ET.parse(path).getroot().iter("testcase"):
        test_id = f"{case.get('classname', '')}::{case.get('name', '')}"
        if case.find("failure") is not None or case.find("error") is not None:
            counts["failed"] += 1
            failures.append(test_id)
        elif case.find("skipped") is not None:
            counts["skipped"] += 1
        else:
            counts["passed"] += 1
    return counts, failures


def run_step(step: Step, cwd: Path) -> StepResult:
    with tempfile.TemporaryDirectory() as tmp:
        junit = Path(tmp) / "junit.xml"
        cmd = [*step.cmd, f"--junitxml={junit}"] if step.junit else step.cmd
        start = time.perf_counter()
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        duration = time.perf_counter() - start
        counts, failures = parse_junit(junit) if step.junit else ({}, [])
    output = (proc.stdout + proc.stderr).strip()
    return StepResult(
        name=step.name,
        cmd=" ".join(step.cmd),
        passed=proc.returncode == 0,
        duration_s=round(duration, 2),
        counts=counts,
        failures=failures,
        output_tail="\n".join(output.splitlines()[-30:]),
    )


def git_info(cwd: Path) -> dict[str, object]:
    def git(*args: str) -> str:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else ""

    return {
        "branch": git("branch", "--show-current"),
        "commit": git("rev-parse", "--short", "HEAD"),
        "dirty": bool(git("status", "--porcelain", "--untracked-files=no")),
    }


def counts_text(r: StepResult) -> str:
    if not r.counts:
        return "-"
    return ", ".join(f"{v} {k}" for k, v in r.counts.items() if v) or "0 tests"


def summary_table(results: list[StepResult]) -> str:
    lines = [
        "| Step | Result | Time | Counts |",
        "|---|---|---|---|",
    ]
    for r in results:
        mark = "✅ PASS" if r.passed else "❌ FAIL"
        lines.append(f"| {r.name} | {mark} | {r.duration_s:.2f}s | {counts_text(r)} |")
    return "\n".join(lines)


def render_markdown(report: dict, results: list[StepResult]) -> str:
    git = report["git"]
    verdict = "✅ PASSED" if report["passed"] else "❌ FAILED"
    parts = [
        f"# make check — {verdict}",
        "",
        f"- **When:** {report['timestamp']}",
        f"- **Branch:** {git['branch']} @ {git['commit']}"
        + (" (uncommitted changes)" if git["dirty"] else ""),
        f"- **Total time:** {report['duration_s']:.2f}s",
        "",
        summary_table(results),
    ]
    for r in results:
        if r.passed:
            continue
        parts += ["", f"## ❌ {r.name}", ""]
        if r.failures:
            parts += [f"- `{f}`" for f in r.failures] + [""]
        parts += ["```", r.output_tail, "```"]
    return "\n".join(parts) + "\n"


def run_check(steps: list[Step], cwd: Path, report_dir: Path) -> tuple[bool, dict]:
    start = time.perf_counter()
    results = []
    for step in steps:
        print(f"▶ {step.name} ...", flush=True)
        results.append(run_step(step, cwd))
    report = {
        "timestamp": datetime.now(UTC).isoformat(timespec="seconds"),
        "git": git_info(cwd),
        "passed": all(r.passed for r in results),
        "duration_s": round(time.perf_counter() - start, 2),
        "steps": [asdict(r) for r in results],
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "check-latest.json").write_text(json.dumps(report, indent=2) + "\n")
    markdown = render_markdown(report, results)
    (report_dir / "check-latest.md").write_text(markdown)
    return report["passed"], {"report": report, "markdown": markdown}


def main() -> int:
    passed, out = run_check(default_steps(), ROOT, REPORT_DIR)
    # Print everything after the "# make check" title line.
    print("\n" + out["markdown"].split("\n", 2)[2])
    print("✅ make check passed" if passed else "❌ make check FAILED")
    print(f"Report: {REPORT_DIR.relative_to(ROOT)}/check-latest.md (.json for agents)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
