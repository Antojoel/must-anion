"""Tests for scripts/agent.py with a fake `claude` command — no API calls (task E12)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import task  # noqa: E402

FAKE_CLAUDE = r"""
import json, os, sys
open(os.environ["FAKE_ARGV"], "w").write(json.dumps(sys.argv[1:]))
events = [
    {"type": "system", "subtype": "init", "model": "claude-opus-test"},
    {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "make check"}}]}},
    {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t1", "content": "ok", "is_error": False}]}},
    {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "rm -rf src"}}]}},
    {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t2", "content": "denied", "is_error": True}]}},
    {"type": "result", "subtype": "success", "is_error": False, "duration_ms": 4200,
     "num_turns": 3, "total_cost_usd": 0.12, "result": "Verdict: APPROVE. Looks good."},
]
for e in events:
    print(json.dumps(e))
"""

BOARD = """| ID | Task | Owner | Status | Branch |
|---|---|---|---|---|
| E3 | Worktree script | | todo | |
"""


def sh(*args, cwd, env=None):
    return subprocess.run(list(args), cwd=cwd, env=env, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path):
    root = tmp_path / "proj"
    (root / "docs" / "reviews").mkdir(parents=True)
    (root / "docs" / "tasks.md").write_text(BOARD)
    (root / "docs" / "reviews" / "README.md").write_text("# Reviews\n")
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE_CLAUDE)
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "REDWATER_WT_ROOT": str(tmp_path / "wt"),
        "REDWATER_NO_SYNC": "1",
        "REDWATER_CLAUDE_CMD": f"{sys.executable} {fake}",
        "FAKE_ARGV": str(tmp_path / "argv.json"),
    }
    sh("git", "init", "-q", "-b", "main", cwd=root, env=env)
    sh("git", "add", "-A", cwd=root, env=env)
    sh("git", "commit", "-q", "-m", "init", cwd=root, env=env)
    return root, env, tmp_path


def run_agent(root, env, *args):
    return sh(sys.executable, str(REPO / "scripts" / "agent.py"), *args, cwd=root, env=env)


def test_run_records_trace_and_transcript_on_main(repo) -> None:
    root, env, tmp = repo
    sh(sys.executable, str(REPO / "scripts" / "task.py"), "start", "E3", cwd=root, env=env)

    r = run_agent(root, env, "run", "reviewer", "E3", "Review E3 please")
    assert r.returncode == 0, r.stderr

    # The agent ran in the task worktree, as the reviewer, with E3-scoped permissions.
    argv = json.loads((tmp / "argv.json").read_text())
    assert argv[argv.index("--agent") + 1] == "reviewer"
    assert "Bash(git add docs/reviews/E3.md)" in argv[argv.index("--allowedTools") + 1]
    assert argv[-1] == "Review E3 please"

    md = (root / "docs" / "agent-runs" / "E3" / "01-reviewer.md").read_text()
    assert "# E3 · run 01 · reviewer" in md
    assert "claude-opus-test" in md and "$0.12" in md and "task/E3-" in md
    assert "1. `Bash` make check" in md
    assert "2. `Bash` rm -rf src — ❌ refused/error" in md
    assert "Verdict: APPROVE. Looks good." in md
    assert (root / "docs" / "agent-runs" / "E3" / "01-reviewer.jsonl").exists()

    # Committed on main as bookkeeping; the task branch is untouched.
    committed = sh("git", "show", "--name-only", "--format=", "HEAD", cwd=root).stdout.split()
    assert sorted(committed) == [
        "docs/agent-runs/E3/01-reviewer.jsonl",
        "docs/agent-runs/E3/01-reviewer.md",
        "docs/reviews/INDEX.md",
    ]
    wt = Path(env["REDWATER_WT_ROOT"]) / "E3"
    assert sh("git", "status", "--porcelain", cwd=wt).stdout == ""


def test_runs_are_numbered(repo) -> None:
    root, env, _ = repo
    run_agent(root, env, "run", "reviewer", "E3", "first")
    run_agent(root, env, "run", "tester", "E3", "second")
    names = sorted(p.name for p in (root / "docs" / "agent-runs" / "E3").glob("*.md"))
    assert names == ["01-reviewer.md", "02-tester.md"]


def test_unknown_role_is_refused(repo) -> None:
    root, env, _ = repo
    r = run_agent(root, env, "run", "hacker", "E3", "x")
    assert r.returncode == 1 and "Unknown role" in r.stderr


def test_index_shows_verdict_history(repo) -> None:
    root, env, _ = repo
    (root / "docs" / "reviews" / "E2.md").write_text(
        "- **Verdict:** CHANGES\n## Re-review\n- **Verdict:** CHANGES\n## Re-review 2\n"
        "- **Verdict:** APPROVE\n"
    )
    (root / "docs" / "reviews" / "E10.md").write_text("- **Verdict:** APPROVE\n")
    assert run_agent(root, env, "index").returncode == 0
    index = (root / "docs" / "reviews" / "INDEX.md").read_text()
    assert "| E2 | 3 | CHANGES → CHANGES → APPROVE |" in index
    assert "**4 review rounds, 2 sent back with CHANGES**" in index
    assert index.index("| E2 |") < index.index("| E10 |")  # natural sort
    assert "README" not in index.split("|---|")[1]


def test_worktrees_are_named_after_the_repo(monkeypatch) -> None:
    monkeypatch.delenv("REDWATER_WT_ROOT", raising=False)
    assert task.wt_root(Path("/x/must-anion")) == Path("/x/must-anion-wt")


# ---- E6 review #2: the per-run time limit and cost cap on the real agent.py ----

SLOW_CLAUDE = r"""
import json, os, subprocess, sys, time
open(os.environ["FAKE_ARGV"], "w").write(json.dumps(sys.argv[1:]))
# A child that would outlive a plain kill, and holds stdout open.
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
open(os.environ["FAKE_CHILD"], "w").write(str(child.pid))
print(json.dumps({"type": "system", "subtype": "init", "model": "slow"}), flush=True)
time.sleep(60)
"""


def test_time_limit_kills_the_agent_and_its_children_and_charges_the_cap(repo) -> None:
    import time

    root, env, tmp = repo
    slow = tmp / "slow_claude.py"
    slow.write_text(SLOW_CLAUDE)
    env = {
        **env,
        "REDWATER_CLAUDE_CMD": f"{sys.executable} {slow}",
        "FAKE_CHILD": str(tmp / "child.pid"),
    }
    t0 = time.monotonic()
    r = run_agent(
        root, env, "run", "reviewer", "E3", "--timeout-min", "0.05", "--budget-usd", "2", "Review"
    )
    assert time.monotonic() - t0 < 30
    assert r.returncode == 124, r.stderr
    record = next((root / "docs" / "agent-runs" / "E3").glob("01-reviewer.md")).read_text()
    assert "killed after" in record
    argv = json.loads((tmp / "argv.json").read_text())
    assert argv[argv.index("--max-budget-usd") + 1] == "2"
    child = int((tmp / "child.pid").read_text())
    for _ in range(100):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        pytest.fail("the agent's child process survived the time limit")


def test_no_budget_flag_unless_asked(repo) -> None:
    root, env, tmp = repo
    r = run_agent(root, env, "run", "reviewer", "E3", "Review")
    assert r.returncode == 0, r.stderr
    argv = json.loads((tmp / "argv.json").read_text())
    assert "--max-budget-usd" not in argv and "--disallowedTools" not in argv


def test_run_agent_charges_the_cap_when_no_result(repo, monkeypatch) -> None:
    root, env, tmp = repo
    slow = tmp / "slow_claude.py"
    slow.write_text(SLOW_CLAUDE)
    monkeypatch.chdir(root)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("REDWATER_CLAUDE_CMD", f"{sys.executable} {slow}")
    monkeypatch.setenv("FAKE_CHILD", str(tmp / "child.pid"))
    import agent

    result = agent.run_agent(
        "reviewer", "E3", "Review", timeout_s=2, budget_usd=1.5, disallowed="Bash(git push:*)"
    )
    assert result["timed_out"] and result["exit"] == 124
    assert result["cost_usd"] == 1.5 and result["cost_estimated"] and result["is_error"]
    argv = json.loads((tmp / "argv.json").read_text())
    assert argv[argv.index("--disallowedTools") + 1] == "Bash(git push:*)"
