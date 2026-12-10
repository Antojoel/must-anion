#!/usr/bin/env python3
"""Unattended overnight run: work through docs/overnight-queue.md, then write a morning report.

    make overnight                         # until 07:00, $15 total (keeps the Mac awake)
    uv run python scripts/overnight.py --until 06:30 --budget 10 --only P7,P8
    uv run python scripts/overnight.py --dry-run     # show the plan, run nothing

For each queued task: claim it (scripts/task.py start), builder agent, reviewer agent, at most
one fix round (builder addresses the review, reviewer re-reviews), then `make check` in the
task's worktree. Every agent run has a time limit and a cost cap, and the whole night has a
deadline and a total budget. A failing task never stops the queue.

It NEVER merges and NEVER pushes: the lead reads the morning report and merges with
`scripts/task.py merge <ID>`. Report: reports/overnight-<date>.md, plus a copy committed in
docs/overnight/ as evidence.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent as agentmod  # noqa: E402
import task as taskmod  # noqa: E402

QUEUE = Path("docs/overnight-queue.md")
DEFAULT_BUDGET_USD = 15.0
DEFAULT_TASK_BUDGET_USD = 3.0
DEFAULT_TASK_MINUTES = 45.0
MIN_MINUTES_TO_START = 10.0  # don't start an agent with less time than this left
MIN_USD_TO_START = 0.5
LIMIT_SLACK_S = 120  # wait this much past the usage-limit reset before retrying
LIMIT_MIN_WAIT_S = 300  # never retry sooner than this (a stale resetsAt must not spin)
LIMIT_RETRIES = 3
# Best-effort guard for unattended agents (E9 is the real path guard): no merge, no push.
DISALLOWED = (
    "Bash(git push:*),Bash(git merge:*),Bash(git rebase:*),Bash(git reset:*),"
    "Bash(scripts/task.py merge:*),Bash(uv run python scripts/task.py merge:*),"
    "Bash(uv run python -c:*)"
)
BOOKKEEPING = ("board: ", "agent-run: ", "overnight: ", "review index")

BUILDER_SUFFIX = """

You are running UNATTENDED overnight: nobody can answer questions. Read CLAUDE.md,
docs/handoff.md and this task's row and acceptance criteria in docs/tasks.md first. Work only in
this task's worktree and stay in scope. When `make check` passes: append your worklog line,
commit, then run `scripts/task.py review {id}`. If you are blocked, say exactly why in your final
reply and stop; do not guess at product decisions — list them as questions for the lead."""

FIX_PROMPT = """The reviewer asked for changes: read docs/reviews/{id}.md in your worktree and fix
every blocking finding (and the easy non-blocking ones). Add tests for what you fix. When
`make check` passes, commit (the task is already in review; do not run task.py again)."""

REVIEW_PROMPT = """Review task {id} on its branch against main, against its row and acceptance
criteria in docs/tasks.md and the hand-off in docs/agent-runs/{id}/ on main. This is an
unattended overnight run: the lead will read your verdict in the morning. Follow your checklist,
run make check yourself, write docs/reviews/{id}.md and commit only that file."""

REREVIEW_PROMPT = """Re-review task {id}: the builder addressed your findings in the latest
commit(s). Check each earlier finding, run make check yourself, add a '## Re-review' section with
a new verdict line, and commit only your review file."""


@dataclass
class QueueItem:
    id: str
    title: str
    prompt: str
    budget_usd: float = DEFAULT_TASK_BUDGET_USD
    minutes: float = DEFAULT_TASK_MINUTES


@dataclass
class Outcome:
    id: str
    title: str
    result: str = "skipped"  # ready | changes | check-failed | not-finished | error | skipped
    reason: str = ""
    verdict: str | None = None
    check_passed: bool | None = None
    cost_usd: float = 0.0
    minutes: float = 0.0
    runs: list[dict[str, Any]] = field(default_factory=list)


def parse_queue(text: str) -> list[QueueItem]:
    """`## <ID> — <title>` sections; optional `budget_usd:` / `minutes:` lines; the rest is the
    builder's prompt. Text before the first section is ignored (instructions for humans)."""
    items: list[QueueItem] = []
    for block in re.split(r"(?m)^## ", text)[1:]:
        head, _, body = block.partition("\n")
        match = re.match(r"([A-Z]\d+)\s*[—–-]\s*(.+)", head.strip())
        if not match:
            continue
        item = QueueItem(match.group(1), match.group(2).strip(), "")
        prompt_lines = []
        for line in body.splitlines():
            setting = re.match(r"\s*(budget_usd|minutes)\s*:\s*([\d.]+)\s*$", line)
            if setting:
                setattr(item, setting.group(1), float(setting.group(2)))
            else:
                prompt_lines.append(line)
        item.prompt = "\n".join(prompt_lines).strip()
        if item.prompt:
            items.append(item)
    return items


def next_time(hhmm: str, now: datetime) -> datetime:
    hour, minute = (int(x) for x in hhmm.split(":"))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return target if target > now else target + timedelta(days=1)


class Runner:
    def __init__(
        self,
        root: Path,
        items: list[QueueItem],
        deadline: datetime,
        budget_usd: float,
        *,
        run_agent: Callable[..., dict[str, Any]] = agentmod.run_agent,
        board_status: Callable[[str], str] | None = None,
        start_task: Callable[[str], None] | None = None,
        verdict: Callable[[str], str | None] | None = None,
        check: Callable[[str], bool] | None = None,
        blockers: Callable[[str], list[str]] | None = None,
        now: Callable[[], datetime] = datetime.now,
        log: Callable[[str], None] = print,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.root = root
        self.items = items
        self.deadline = deadline
        self.budget_usd = budget_usd
        self.run_agent = run_agent
        self.board_status = board_status or self._board_status
        self.start_task = start_task or self._start_task
        self.verdict = verdict or self._verdict
        self.check = check or self._check
        self.blockers = blockers or self._blockers
        self.now = now
        self.log = log
        self.sleep = sleep
        self.spent_usd = 0.0
        self.stopped: str | None = None  # why the night ended early (e.g. usage limit)

    # ---- real implementations (replaced by fakes in tests) ----

    def _board_status(self, task_id: str) -> str:
        return taskmod.find_row(self.root, task_id)[1][3] or "todo"

    def _start_task(self, task_id: str) -> None:
        script = self.root / "scripts" / "task.py"
        r = subprocess.run(
            [sys.executable, str(script), "start", task_id, "--owner", "builder"],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        if r.returncode != 0:
            raise taskmod.TaskError((r.stderr or r.stdout).strip())

    def _branch(self, task_id: str) -> str:
        return taskmod.find_row(self.root, task_id)[1][4]

    def _verdict(self, task_id: str) -> str | None:
        return taskmod.last_verdict(self.root, self._branch(task_id), task_id)

    def _blockers(self, task_id: str) -> list[str]:
        return taskmod.review_blockers(self.root, task_id, self._branch(task_id))

    def _check(self, task_id: str) -> bool:
        path = taskmod.wt_root(self.root) / task_id
        return taskmod.run_check(path)

    # ---- the night ----

    def minutes_left(self) -> float:
        return (self.deadline - self.now()).total_seconds() / 60

    def usd_left(self) -> float:
        return self.budget_usd - self.spent_usd

    def _agent(self, outcome: Outcome, item: QueueItem, role: str, prompt: str) -> dict | None:
        """Run one agent within the limits; None if it could not run (deadline, budget, limit)."""
        for _attempt in range(LIMIT_RETRIES + 1):
            minutes = min(item.minutes, self.minutes_left())
            usd = min(item.budget_usd, self.usd_left())
            if self.minutes_left() < min(MIN_MINUTES_TO_START, item.minutes):
                outcome.reason = "night deadline reached"
                return None
            if usd < MIN_USD_TO_START:
                outcome.reason = "night budget used up"
                return None
            self.log(f"   {role}: up to {minutes:.0f} min, ${usd:.2f}")
            result = self.run_agent(
                role,
                item.id,
                prompt,
                timeout_s=minutes * 60,
                budget_usd=usd,
                disallowed=DISALLOWED,
            )
            self.spent_usd += result.get("cost_usd", 0.0)
            outcome.cost_usd += result.get("cost_usd", 0.0)
            outcome.minutes += result.get("wall_s", 0.0) / 60
            outcome.runs.append({"role": role, **result})
            # The plan's usage limit stopped the run before it did anything (an error result):
            # wait for the reset if it comes before the deadline and retry, else end the night.
            if not (result.get("limited_until") and result.get("is_error", True)):
                if result.get("timed_out"):
                    outcome.reason = f"{role} hit the {minutes:.0f} min limit"
                return result
            resume = datetime.fromtimestamp(result["limited_until"] + LIMIT_SLACK_S)
            resume = max(resume, self.now() + timedelta(seconds=LIMIT_MIN_WAIT_S))
            if (self.deadline - resume).total_seconds() / 60 < MIN_MINUTES_TO_START:
                break
            self.log(f"   usage limit hit: waiting until {resume:%H:%M}, then retrying {role}")
            self.sleep(max(0.0, (resume - self.now()).total_seconds()))
        self.stopped = "the plan's usage limit (no reset before the deadline, or retries used up)"
        outcome.reason = self.stopped
        return None

    def run_item(self, item: QueueItem) -> Outcome:
        outcome = Outcome(item.id, item.title)
        status = self.board_status(item.id)
        if status == "done" or status.startswith("blocked"):
            outcome.reason = f"board says {status}"
            return outcome
        if status == "todo":
            self.start_task(item.id)
            status = "doing"
        if status == "doing":
            prompt = item.prompt + BUILDER_SUFFIX.format(id=item.id)
            if self._agent(outcome, item, "builder", prompt) is None:
                if self.stopped:
                    outcome.result = "not-finished"
                return outcome
            if self.board_status(item.id) != "review":
                outcome.result = "not-finished"
                outcome.reason = outcome.reason or "builder did not move the task to review"
                return outcome
        # status is review: reviewer, then at most one fix round
        if self._agent(outcome, item, "reviewer", REVIEW_PROMPT.format(id=item.id)) is None:
            outcome.result = "not-finished"
            return outcome
        outcome.verdict = self.verdict(item.id)
        if outcome.verdict == "CHANGES":
            fixed = self._agent(outcome, item, "builder", FIX_PROMPT.format(id=item.id))
            # Re-review only a fix that finished cleanly (review E6 #4).
            if fixed is not None and not fixed.get("is_error") and not fixed.get("timed_out"):
                self._agent(outcome, item, "reviewer", REREVIEW_PROMPT.format(id=item.id))
                outcome.verdict = self.verdict(item.id)
        outcome.check_passed = self.check(item.id)
        blockers = self.blockers(item.id) if outcome.verdict == "APPROVE" else []
        if outcome.verdict == "APPROVE" and outcome.check_passed and not blockers:
            outcome.result = "ready"  # the same rules as `task.py merge`, plus a green check
        elif outcome.verdict == "APPROVE" and blockers:
            outcome.result = "changes"
            outcome.reason = blockers[0]
        elif outcome.verdict == "APPROVE":
            outcome.result = "check-failed"
        else:
            outcome.result = "changes"
        return outcome

    def run(self) -> list[Outcome]:
        outcomes = []
        for item in self.items:
            self.log(
                f"▶ {item.id} — {item.title}  ({self.minutes_left():.0f} min, "
                f"${self.usd_left():.2f} left)"
            )
            if self.stopped:
                outcome = Outcome(item.id, item.title, reason=f"not started: {self.stopped}")
            elif self.minutes_left() < min(MIN_MINUTES_TO_START, item.minutes):
                outcome = Outcome(item.id, item.title, reason="night deadline reached")
            elif self.usd_left() < MIN_USD_TO_START:
                outcome = Outcome(item.id, item.title, reason="night budget used up")
            else:
                try:
                    outcome = self.run_item(item)
                except Exception as err:  # one broken task never stops the night
                    outcome = Outcome(
                        item.id,
                        item.title,
                        result="error",
                        reason=f"{type(err).__name__}: {err}"[:300],
                    )
            self.log(f"   → {outcome.result} {outcome.reason}")
            outcomes.append(outcome)
        return outcomes


def estimated(o: Outcome) -> bool:
    return any(r.get("cost_estimated") for r in o.runs)


NEXT_STEP = {
    "ready": "Read the review, then `scripts/task.py merge {id}`",
    "changes": "Read docs/reviews/{id}.md: fix, or send back to the builder",
    "check-failed": "Approved but `make check` fails on the branch: look at the worktree",
    "not-finished": "Look at the last agent record; continue or drop the task",
    "error": "The runner hit an error on this task: see the reason",
    "skipped": "Nothing was done",
}
ICON = {
    "ready": "✅",
    "changes": "🔁",
    "check-failed": "❌",
    "not-finished": "⏸",
    "error": "⚠️",
    "skipped": "➖",
}


def snapshot_refs(root: Path) -> dict[str, str]:
    """main and the remote-tracking refs, to verify afterwards that nothing merged or pushed."""
    refs = {"main": taskmod.git("rev-parse", taskmod.MAIN, cwd=root)}
    out = taskmod.git("for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes", cwd=root)
    for line in out.splitlines():
        name, _, sha = line.partition(" ")
        refs[name] = sha
    return refs


def verify_no_merge_or_push(root: Path, before: dict[str, str]) -> list[str]:
    """[] if main only gained bookkeeping commits and no remote ref moved; else what was found."""
    problems = []
    after = snapshot_refs(root)
    log = taskmod.git("log", "--format=%h %s", f"{before['main']}..{taskmod.MAIN}", cwd=root)
    for line in log.splitlines():
        _, _, subject = line.partition(" ")
        if not subject.startswith(BOOKKEEPING):
            problems.append(f"main gained a non-bookkeeping commit: {line}")
    for name, sha in after.items():
        if name != "main" and before.get(name) != sha:
            problems.append(f"remote ref {name} moved (a push?)")
    return problems


def render_report(
    outcomes: list[Outcome],
    started: datetime,
    finished: datetime,
    budget_usd: float,
    deadline: datetime,
    guard: list[str] | None = None,
) -> str:
    spent = sum(o.cost_usd for o in outcomes)
    ready = [o for o in outcomes if o.result == "ready"]
    lines = [
        f"# Overnight run — {started:%Y-%m-%d}",
        "",
        f"- **Ran:** {started:%H:%M} → {finished:%H:%M} (deadline {deadline:%H:%M})",
        f"- **Spent:** ${spent:.2f} of ${budget_usd:.2f}",
        f"- **Ready to merge:** {len(ready)} of {len(outcomes)}"
        + (f" ({', '.join(o.id for o in ready)})" if ready else ""),
        (
            "- **Merged or pushed:** nothing — verified: main gained only bookkeeping commits "
            "and no remote ref moved."
            if guard == []
            else "- **Merged or pushed:** ⚠️ CHECK: " + "; ".join(guard)
            if guard
            else "- **Merged or pushed:** the runner never merges or pushes (not verified)."
        ),
        "",
        "| | Task | Result | Review | make check | Agent runs | Time | Cost |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for o in outcomes:
        check = {True: "✅", False: "❌", None: "–"}[o.check_passed]
        runs = " → ".join(r["role"] for r in o.runs) or "–"
        lines.append(
            f"| {ICON.get(o.result, '')} | **{o.id}** {o.title} | {o.result}"
            f"{' — ' + o.reason if o.reason else ''} | {o.verdict or '–'} | {check} | {runs} "
            f"| {o.minutes:.0f} min | {'≤' if estimated(o) else ''}${o.cost_usd:.2f} |"
        )
    lines += ["", "## What to do this morning", ""]
    for o in outcomes:
        lines.append(f"- **{o.id}:** {NEXT_STEP.get(o.result, '').format(id=o.id)}")
    lines += ["", "## Agent records", ""]
    for o in outcomes:
        for r in o.runs:
            flag = " (time limit)" if r.get("timed_out") else ""
            lines.append(
                f"- {o.id} {r['role']}: [{r.get('record', '?')}](../{r.get('record', '')})"
                f" — exit {r.get('exit')}{flag}, {r.get('wall_s', 0) / 60:.0f} min, "
                f"${r.get('cost_usd', 0):.2f}"
            )
    return "\n".join(lines) + "\n"


def save_report(root: Path, markdown: str, started: datetime, commit: bool = True) -> Path:
    stamp = f"{started:%Y-%m-%d-%H%M}"
    reports = root / "reports"
    reports.mkdir(exist_ok=True)
    (reports / f"overnight-{stamp}.md").write_text(markdown, encoding="utf-8")
    (reports / "overnight-latest.md").write_text(markdown, encoding="utf-8")
    evidence = root / "docs" / "overnight" / f"{stamp}.md"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(markdown, encoding="utf-8")
    if commit:
        agentmod.commit_on_main(root, [evidence], f"overnight: morning report {stamp}")
    return evidence


def acquire_lock(root: Path) -> Path:
    lock = root / "reports" / "overnight.lock"
    lock.parent.mkdir(exist_ok=True)
    if lock.exists():
        try:
            os.kill(int(lock.read_text().strip()), 0)
            raise SystemExit(f"Another overnight run is active (pid in {lock}).")
        except (ProcessLookupError, ValueError):
            pass  # stale lock from a crashed run
    lock.write_text(str(os.getpid()))
    return lock


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--until", default="07:00", help="stop starting agents after HH:MM")
    parser.add_argument("--budget", type=float, default=DEFAULT_BUDGET_USD, help="total USD")
    parser.add_argument("--only", help="comma-separated task ids from the queue")
    parser.add_argument("--queue", default=str(QUEUE))
    parser.add_argument("--dry-run", action="store_true", help="print the plan, run nothing")
    args = parser.parse_args(argv)

    root = taskmod.main_root()
    items = parse_queue((root / args.queue).read_text(encoding="utf-8"))
    if args.only:
        wanted = {x.strip() for x in args.only.split(",")}
        items = [i for i in items if i.id in wanted]
    started = datetime.now()
    deadline = next_time(args.until, started)
    print(f"Overnight: {len(items)} tasks, until {deadline:%a %H:%M}, budget ${args.budget:.2f}")
    for item in items:
        print(
            f"  {item.id:4} {item.title}  (≤{item.minutes:.0f} min/agent, ≤${item.budget_usd:.2f})"
        )
    if args.dry_run:
        return 0

    lock = acquire_lock(root)
    before = snapshot_refs(root)
    try:
        runner = Runner(root, items, deadline, args.budget)
        outcomes = runner.run()
    finally:
        lock.unlink(missing_ok=True)
    finished = datetime.now()
    guard = verify_no_merge_or_push(root, before)
    markdown = render_report(outcomes, started, finished, args.budget, deadline, guard)
    evidence = save_report(root, markdown, started)
    print("\n" + markdown)
    print(f"Morning report: reports/overnight-latest.md (committed: {evidence.relative_to(root)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
