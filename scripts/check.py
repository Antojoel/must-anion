#!/usr/bin/env python3
"""The `make check` gate: run every step, print a summary, write reports/check-latest.{json,md}.

Every step runs even if an earlier one fails, so one run shows everything that is wrong.
Exit code is 0 only if all steps pass. Agents and the overnight run read the JSON report.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path


def kill_tree(pid: int) -> None:
    """Kill a process and everything it started (P23: Windows has no process groups/killpg)."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, check=False)
        return
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "reports"
DEFAULT_STEP_TIMEOUT_S = 300  # a hanging step fails instead of hanging the gate (review E4 #1)


def step_timeout() -> float:
    try:
        value = float(os.environ.get("REDWATER_CHECK_TIMEOUT", DEFAULT_STEP_TIMEOUT_S))
    except ValueError:
        return DEFAULT_STEP_TIMEOUT_S
    return value if value > 0 else DEFAULT_STEP_TIMEOUT_S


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
        test_id = _node_id(case.get("classname", ""), case.get("name", ""))
        if case.find("failure") is not None or case.find("error") is not None:
            counts["failed"] += 1
            failures.append(test_id)
        elif case.find("skipped") is not None:
            counts["skipped"] += 1
        else:
            counts["passed"] += 1
    return counts, failures


def _node_id(classname: str, name: str) -> str:
    """JUnit 'tests.test_x' + 'test_y' -> pytest's 'tests/test_x.py::test_y' (pasteable).

    A collection error (e.g. an import error) has no classname and the dotted module as its
    name: 'tests.test_bad' -> 'tests/test_bad.py'.
    """
    if not classname:
        return "/".join(name.split(".")) + ".py" if name else name
    parts = classname.split(".")
    for i in range(len(parts), 0, -1):  # the module part ends where a Class part begins
        if not parts[i - 1][:1].isupper():
            module, classes = parts[:i], parts[i:]
            return "::".join(["/".join(module) + ".py", *classes, name])
    return f"{classname}::{name}"


def run_step(step: Step, cwd: Path, timeout_s: float | None = None) -> StepResult:
    """Run one step. Never raises: a timeout or crash becomes a FAIL (review E4 #1-2)."""
    timeout_s = step_timeout() if timeout_s is None else timeout_s
    start = time.perf_counter()
    counts: dict[str, int] = {}
    failures: list[str] = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            junit = Path(tmp) / "junit.xml"
            cmd = [*step.cmd, f"--junitxml={junit}"] if step.junit else step.cmd
            # Own process group, so a timeout also kills what the step started (review E11 #2).
            proc = subprocess.Popen(
                cmd,
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
            )
            try:
                stdout, stderr = proc.communicate(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                kill_tree(proc.pid)
                stdout, stderr = proc.communicate()
                raise subprocess.TimeoutExpired(cmd, timeout_s, stdout, stderr) from None
            passed = proc.returncode == 0
            output = (stdout + stderr).strip()
            if step.junit:
                try:
                    counts, failures = parse_junit(junit)
                except ET.ParseError as err:
                    passed, output = False, f"{output}\nunreadable JUnit report: {err}"
    except subprocess.TimeoutExpired as err:
        passed = False
        partial = "".join(
            p.decode(errors="replace") if isinstance(p, bytes) else p
            for p in (err.stdout or "", err.stderr or "")
        )
        output = f"{partial.strip()}\nTIMED OUT after {timeout_s:.0f}s (REDWATER_CHECK_TIMEOUT)"
    except Exception as err:  # e.g. missing executable
        passed, output = False, f"could not run step: {type(err).__name__}: {err}"
    return StepResult(
        name=step.name,
        cmd=" ".join(step.cmd),
        passed=passed,
        duration_s=round(time.perf_counter() - start, 2),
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
        "dirty": bool(git("status", "--porcelain")),  # untracked files count (review E4 #4)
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


def run_check(
    steps: list[Step], cwd: Path, report_dir: Path, timeout_s: float | None = None
) -> tuple[bool, dict]:
    start = time.perf_counter()
    # No stale report: remove the previous one first, so a crash leaves no misleading PASS.
    for name in ("check-latest.json", "check-latest.md"):
        (report_dir / name).unlink(missing_ok=True)
    results = []
    for step in steps:
        print(f"▶ {step.name} ...", flush=True)
        results.append(run_step(step, cwd, timeout_s))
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
