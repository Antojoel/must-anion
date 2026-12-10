"""Tests for scripts/overnight.py with fake agents and a fake board — no API calls (task E6)."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import overnight  # noqa: E402

QUEUE = """# Overnight queue
Text for humans, ignored.

## P7 — Meeting summary
minutes: 30
budget_usd: 2.5
Build the summary.

## E8 — README (draft)
Write the README.

## bad heading without id
ignored
"""


def test_queue_parsing() -> None:
    items = overnight.parse_queue(QUEUE)
    assert [i.id for i in items] == ["P7", "E8"]
    assert items[0].minutes == 30 and items[0].budget_usd == 2.5
    assert items[0].prompt == "Build the summary."
    assert items[1].minutes == overnight.DEFAULT_TASK_MINUTES


def test_the_real_queue_parses_and_only_names_tasks_on_the_board() -> None:
    items = overnight.parse_queue((REPO / overnight.QUEUE).read_text())
    board = (REPO / "docs" / "tasks.md").read_text()
    assert items
    for item in items:
        assert f"| {item.id} |" in board, item.id


def test_deadline_is_the_next_occurrence() -> None:
    now = datetime(2026, 12, 10, 22, 0)
    assert overnight.next_time("07:00", now) == datetime(2026, 12, 11, 7, 0)
    assert overnight.next_time("23:30", now) == datetime(2026, 12, 10, 23, 30)


class World:
    """Fake board, agents and clock. Agent behaviour per (task, role, n) is scripted."""

    def __init__(self, statuses: dict[str, str], verdicts: dict[str, list[str]]) -> None:
        self.status = dict(statuses)
        self.verdicts = {k: list(v) for k, v in verdicts.items()}
        self.verdict_now: dict[str, str | None] = {}
        self.calls: list[tuple[str, str, float, float]] = []
        self.now = datetime(2026, 12, 10, 22, 0)
        self.started: list[str] = []
        self.check_ok = True
        self.agent_minutes = 20
        self.builder_finishes = True
        self.cost = 1.0
        self.blockers: list[str] = []
        self.disallowed = None

    def run_agent(self, role, task_id, prompt, *, timeout_s, budget_usd, disallowed=None):
        self.disallowed = disallowed
        self.calls.append((task_id, role, timeout_s, budget_usd))
        self.now += timedelta(minutes=self.agent_minutes)
        if role == "builder" and self.status[task_id] == "doing" and self.builder_finishes:
            self.status[task_id] = "review"
        if role == "reviewer":
            self.verdict_now[task_id] = self.verdicts[task_id].pop(0)
        return {
            "exit": 0,
            "cost_usd": self.cost,
            "wall_s": self.agent_minutes * 60,
            "timed_out": False,
            "record": f"docs/agent-runs/{task_id}/x.md",
            "reply": "ok",
        }

    def runner(self, items, hours=9.0, budget=15.0) -> overnight.Runner:
        def start(task_id):
            self.started.append(task_id)
            self.status[task_id] = "doing"

        return overnight.Runner(
            Path("."),
            items,
            self.now + timedelta(hours=hours),
            budget,
            run_agent=self.run_agent,
            board_status=lambda t: self.status[t],
            start_task=start,
            verdict=lambda t: self.verdict_now.get(t),
            check=lambda t: self.check_ok,
            blockers=lambda t: list(self.blockers),
            now=lambda: self.now,
            log=lambda line: None,
        )


def items(*ids: str) -> list[overnight.QueueItem]:
    return [overnight.QueueItem(i, f"task {i}", "do it") for i in ids]


def test_happy_path_builder_then_reviewer_then_ready() -> None:
    w = World({"P7": "todo"}, {"P7": ["APPROVE"]})
    [out] = w.runner(items("P7")).run()
    assert w.started == ["P7"]
    assert [c[1] for c in w.calls] == ["builder", "reviewer"]
    assert (out.result, out.verdict, out.check_passed) == ("ready", "APPROVE", True)
    assert out.cost_usd == 2.0


def test_changes_get_one_fix_round_then_stop() -> None:
    w = World({"P7": "todo"}, {"P7": ["CHANGES", "CHANGES"]})
    [out] = w.runner(items("P7")).run()
    assert [c[1] for c in w.calls] == ["builder", "reviewer", "builder", "reviewer"]
    assert out.result == "changes"


def test_fix_round_can_end_in_approve() -> None:
    w = World({"P7": "todo"}, {"P7": ["CHANGES", "APPROVE"]})
    [out] = w.runner(items("P7")).run()
    assert out.result == "ready"


def test_approved_but_failing_check_is_not_ready() -> None:
    w = World({"P7": "todo"}, {"P7": ["APPROVE"]})
    w.check_ok = False
    [out] = w.runner(items("P7")).run()
    assert out.result == "check-failed"


def test_builder_that_does_not_finish_skips_review() -> None:
    w = World({"P7": "todo"}, {})
    w.builder_finishes = False
    [out] = w.runner(items("P7")).run()
    assert [c[1] for c in w.calls] == ["builder"]
    assert out.result == "not-finished"


def test_done_and_blocked_tasks_are_skipped_and_review_tasks_go_straight_to_review() -> None:
    w = World({"P7": "done", "P10": "blocked (deferred)", "E8": "review"}, {"E8": ["APPROVE"]})
    outs = w.runner(items("P7", "P10", "E8")).run()
    assert [o.result for o in outs] == ["skipped", "skipped", "ready"]
    assert [c[:2] for c in w.calls] == [("E8", "reviewer")]
    assert w.started == []


def test_deadline_stops_starting_new_agents_and_caps_each_run() -> None:
    w = World({"P7": "todo", "P8": "todo"}, {"P7": ["APPROVE"], "P8": ["APPROVE"]})
    w.agent_minutes = 30
    outs = w.runner(items("P7", "P8"), hours=1.0).run()
    # P7 builder (≤45 min, here ≤60) + reviewer (≤30 min left); then no time for P8
    assert w.calls[0][2] == 45 * 60 and w.calls[1][2] == 30 * 60
    assert outs[1].result == "skipped" and "deadline" in outs[1].reason


def test_total_budget_is_never_exceeded_by_the_caps_given_to_agents() -> None:
    w = World({"P7": "todo", "P8": "todo"}, {"P7": ["APPROVE"], "P8": ["APPROVE"]})
    w.cost = 2.0
    outs = w.runner(items("P7", "P8"), budget=5.0).run()
    caps = [c[3] for c in w.calls]
    assert caps[0] == 3.0 and caps[1] == 3.0  # min(per-run cap, left)
    assert caps[2] == 1.0  # only $1 left for P8's builder
    assert outs[1].result in ("not-finished", "skipped")


def test_one_crashing_task_does_not_stop_the_night() -> None:
    w = World({"P7": "todo", "P8": "todo"}, {"P8": ["APPROVE"]})

    def boom(task_id):
        if task_id == "P7":
            raise RuntimeError("worktree exists")
        w.status[task_id] = "doing"

    r = w.runner(items("P7", "P8"))
    r.start_task = boom
    outs = r.run()
    assert outs[0].result == "error" and "worktree exists" in outs[0].reason
    assert outs[1].result == "ready"


def test_report_says_what_to_do_and_never_claims_a_merge(tmp_path: Path) -> None:
    w = World({"P7": "todo", "P8": "todo"}, {"P7": ["APPROVE"], "P8": ["CHANGES", "CHANGES"]})
    outs = w.runner(items("P7", "P8")).run()
    start = datetime(2026, 12, 10, 22, 0)
    md = overnight.render_report(outs, start, w.now, 15.0, start + timedelta(hours=9))
    assert "Ready to merge:** 1 of 2 (P7)" in md
    assert "scripts/task.py merge P7" in md and "docs/reviews/P8.md" in md
    assert "never merges or pushes" in md
    path = overnight.save_report(tmp_path, md, start, commit=False)
    assert path.read_text() == md
    assert (tmp_path / "reports" / "overnight-latest.md").read_text() == md


def test_the_runner_never_merges_or_pushes() -> None:
    import re

    source = (REPO / "scripts" / "overnight.py").read_text()
    # No git/task.py call with a "push" or "merge" argument anywhere in the runner.
    assert not re.search(r"""["']push["']""", source)
    assert not re.search(r"""["']merge["']""", source)
    # The only process it starts itself is `task.py start`.
    assert source.count("subprocess.") == 1
    call = source.split("subprocess.run(")[1].split("cwd=")[0]
    assert '"start"' in call


def test_dry_run_runs_nothing(capsys) -> None:
    assert (
        overnight.main(["--dry-run", "--only", "P8,E8", "--queue", str(REPO / overnight.QUEUE)])
        == 0
    )
    out = capsys.readouterr().out
    assert "2 tasks" in out and "P8" in out and "E8" in out


def test_a_short_per_run_limit_is_not_mistaken_for_the_deadline() -> None:
    # Found by the end-to-end smoke test: minutes: 5 was skipped as "deadline reached".
    w = World({"P8": "todo"}, {"P8": ["APPROVE"]})
    w.agent_minutes = 3
    item = overnight.QueueItem("P8", "short", "do it", minutes=5)
    [out] = w.runner([item]).run()
    assert out.result == "ready" and w.calls[0][2] == 5 * 60


def limited_world(reset_in_min: float) -> tuple[World, list[float]]:
    """The first agent call hits the plan's usage limit; it resets `reset_in_min` later."""
    w = World({"P7": "todo", "P8": "todo"}, {"P7": ["APPROVE"], "P8": ["APPROVE"]})
    slept: list[float] = []
    real = w.run_agent
    state = {"first": True}

    def run_agent(role, task_id, prompt, *, timeout_s, budget_usd, disallowed=None):
        if state["first"]:
            state["first"] = False
            w.calls.append((task_id, role + "-limited", timeout_s, budget_usd))
            reset = w.now + timedelta(minutes=reset_in_min)
            return {
                "exit": 1,
                "cost_usd": 0.0,
                "wall_s": 1,
                "timed_out": False,
                "record": "r",
                "reply": "You've hit your limit",
                "limited_until": reset.timestamp(),
            }
        return real(role, task_id, prompt, timeout_s=timeout_s, budget_usd=budget_usd)

    w.run_agent = run_agent  # type: ignore[method-assign]
    return w, slept


def test_usage_limit_waits_for_the_reset_then_retries() -> None:
    w, slept = limited_world(reset_in_min=60)

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        w.now += timedelta(seconds=seconds)

    r = w.runner(items("P7", "P8"))
    r.sleep = sleep
    outs = r.run()
    assert slept and 60 * 60 <= slept[0] <= 60 * 60 + overnight.LIMIT_SLACK_S + 1
    assert [c[1] for c in w.calls[:3]] == ["builder-limited", "builder", "reviewer"]
    assert [o.result for o in outs] == ["ready", "ready"]


def test_usage_limit_resetting_after_the_deadline_ends_the_night_honestly() -> None:
    w, slept = limited_world(reset_in_min=600)
    r = w.runner(items("P7", "P8"), hours=3)
    r.sleep = slept.append
    outs = r.run()
    assert slept == []  # no point waiting
    assert outs[0].result == "not-finished" and "usage limit" in outs[0].reason
    assert outs[1].result == "skipped" and "usage limit" in outs[1].reason
    assert [c[1] for c in w.calls] == ["builder-limited"]  # nothing else was started


def test_agent_trace_reports_the_usage_limit() -> None:
    import agent

    lines = [
        '{"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", '
        '"resetsAt": 1796908800}}\n',
        '{"type": "result", "result": "You have hit your limit", "total_cost_usd": 0}\n',
    ]
    assert agent.parse_events(lines)["limited_until"] == 1796908800.0
    ok = ['{"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}}\n']
    assert agent.parse_events(ok)["limited_until"] is None


def test_ready_requires_what_merge_requires() -> None:
    w = World({"P7": "todo"}, {"P7": ["APPROVE"]})
    w.blockers = ["task/P7 has commits after the review of P7. Re-review them first."]
    [out] = w.runner(items("P7")).run()
    assert out.result == "changes" and "commits after the review" in out.reason


def test_agents_get_the_no_merge_no_push_guard() -> None:
    w = World({"P7": "todo"}, {"P7": ["APPROVE"]})
    w.runner(items("P7")).run()
    assert "git push" in w.disallowed and "task.py merge" in w.disallowed


def test_a_fix_that_timed_out_is_not_re_reviewed() -> None:
    w = World({"P7": "todo"}, {"P7": ["CHANGES", "APPROVE"]})
    real = w.run_agent

    def run_agent(role, task_id, prompt, **kw):
        result = real(role, task_id, prompt, **kw)
        if role == "builder" and "reviewer asked for changes" in prompt:
            result = {**result, "timed_out": True}
        return result

    w.run_agent = run_agent  # type: ignore[method-assign]
    [out] = w.runner(items("P7")).run()
    assert [c[1] for c in w.calls] == ["builder", "reviewer", "builder"]
    assert out.result == "changes"


def test_a_killed_run_is_charged_its_cap_so_the_budget_holds() -> None:
    w = World({"P7": "todo", "P8": "todo"}, {"P7": ["APPROVE"], "P8": ["APPROVE"]})
    real = w.run_agent

    def run_agent(role, task_id, prompt, *, timeout_s, budget_usd, disallowed=None):
        real(role, task_id, prompt, timeout_s=timeout_s, budget_usd=budget_usd)
        return {
            "exit": 124,
            "timed_out": True,
            "cost_usd": budget_usd,
            "cost_estimated": True,
            "is_error": True,
            "wall_s": 60,
            "record": "r",
            "reply": "",
        }

    w.run_agent = run_agent  # type: ignore[method-assign]
    outs = w.runner(items("P7", "P8"), budget=5.0).run()
    assert sum(o.cost_usd for o in outs) <= 5.0
    assert outs[1].result in ("skipped", "not-finished") and "budget" in outs[1].reason
    start = datetime(2026, 12, 10, 22, 0)
    md = overnight.render_report(outs, start, start, 5.0, start)
    assert "| ≤$" in md  # the table marks an estimated (capped) cost


def test_stale_usage_limit_does_not_spin() -> None:
    w, slept = limited_world(reset_in_min=-30)  # resetsAt already in the past
    calls = {"n": 0}

    def always_limited(role, task_id, prompt, **kw):
        calls["n"] += 1
        w.calls.append((task_id, role + "-limited", 0, 0))
        return {
            "exit": 1,
            "cost_usd": 0.0,
            "wall_s": 1,
            "timed_out": False,
            "record": "r",
            "reply": "limit",
            "is_error": True,
            "limited_until": (w.now - timedelta(minutes=30)).timestamp(),
        }

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        w.now += timedelta(seconds=seconds)

    w.run_agent = always_limited  # type: ignore[method-assign]
    r = w.runner(items("P7", "P8"))
    r.sleep = sleep
    outs = r.run()
    assert calls["n"] == overnight.LIMIT_RETRIES + 1
    assert all(s >= overnight.LIMIT_MIN_WAIT_S for s in slept)
    assert "usage limit" in outs[0].reason and "usage limit" in outs[1].reason


def test_a_finished_run_that_saw_a_limit_event_is_not_rerun() -> None:
    w = World({"P7": "todo"}, {"P7": ["APPROVE"]})
    real = w.run_agent

    def run_agent(role, task_id, prompt, **kw):
        result = real(role, task_id, prompt, **kw)
        return {**result, "limited_until": w.now.timestamp(), "is_error": False}

    w.run_agent = run_agent  # type: ignore[method-assign]
    [out] = w.runner(items("P7")).run()
    assert [c[1] for c in w.calls] == ["builder", "reviewer"] and out.result == "ready"


def _git(root: Path, *args: str) -> str:
    import subprocess

    env = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    return subprocess.run(
        ["git", *env, *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()


def test_guard_verifies_no_merge_and_no_push(tmp_path: Path) -> None:
    root = tmp_path / "r"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    (root / "a").write_text("a")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "start")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    before = overnight.snapshot_refs(root)
    _git(root, "commit", "-q", "--allow-empty", "-m", "board: claim P8")
    _git(root, "commit", "-q", "--allow-empty", "-m", "agent-run: P8 #01 builder (exit 0)")
    assert overnight.verify_no_merge_or_push(root, before) == []
    _git(root, "commit", "-q", "--allow-empty", "-m", "merge P8: sneaky")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    problems = overnight.verify_no_merge_or_push(root, before)
    assert any("merge P8" in p for p in problems) and any("moved" in p for p in problems)
    start = datetime(2026, 12, 10, 22, 0)
    assert "⚠️ CHECK" in overnight.render_report([], start, start, 1, start, problems)
    assert "verified" in overnight.render_report([], start, start, 1, start, [])
