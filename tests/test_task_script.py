"""Tests for scripts/task.py, run against a throwaway git repo (task E3)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "task.py"

BOARD = """# Task board

| ID | Task | Owner | Status | Branch |
|---|---|---|---|---|
| E1 | Skeleton | lead | done | main |
| E3 | Worktree script: create/list | | todo | |
| E4 | Make check gate | | todo | |

| ID | Task | Owner | Status |
|---|---|---|---|
| D1 | Tools table | | todo |
"""


def sh(*args: str, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(list(args), cwd=cwd, env=env, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    root = tmp_path / "proj"
    (root / "docs" / "reviews").mkdir(parents=True)
    (root / "docs" / "tasks.md").write_text(BOARD)
    (root / "docs" / "worklog.md").write_text("| Date | Task |\n|---|---|\n")
    (root / ".gitattributes").write_text((REPO / ".gitattributes").read_text())
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "REDWATER_WT_ROOT": str(tmp_path / "wt"),
        "REDWATER_NO_SYNC": "1",
        "REDWATER_CHECK_CMD": "true",
    }
    sh("git", "init", "-q", "-b", "main", cwd=root, env=env)
    sh("git", "add", "-A", cwd=root, env=env)
    sh("git", "commit", "-q", "-m", "init", cwd=root, env=env)
    return root, env


def task(root: Path, env: dict[str, str], *args: str, cwd: Path | None = None):
    return sh(sys.executable, str(SCRIPT), *args, cwd=cwd or root, env=env)


def row(root: Path, task_id: str) -> list[str]:
    for line in (root / "docs" / "tasks.md").read_text().splitlines():
        if line.startswith(f"| {task_id} |"):
            return [c.strip() for c in line.strip().strip("|").split("|")]
    raise AssertionError(task_id)


def commit_review(wt: Path, env: dict[str, str], task_id: str, text: str) -> None:
    (wt / "docs" / "reviews").mkdir(exist_ok=True)  # git does not keep empty dirs
    (wt / "docs" / "reviews" / f"{task_id}.md").write_text(text)
    sh("git", "add", "-A", cwd=wt, env=env)
    sh("git", "commit", "-q", "-m", "review", cwd=wt, env=env)


def test_start_creates_branch_worktree_and_claims_row(repo) -> None:
    root, env = repo
    r = task(root, env, "start", "E3")
    assert r.returncode == 0, r.stderr

    wt = Path(env["REDWATER_WT_ROOT"]) / "E3"
    assert wt.is_dir()
    assert sh("git", "branch", "--show-current", cwd=wt).stdout.strip() == (
        "task/E3-worktree-script-create"
    )
    assert row(root, "E3")[2:] == ["builder", "doing", "task/E3-worktree-script-create"]
    # The claim commit on main touches only the board.
    changed = sh("git", "show", "--name-only", "--format=", "HEAD", cwd=root).stdout.split()
    assert changed == ["docs/tasks.md"]


@pytest.mark.parametrize("task_id, reason", [("E9", "not on the board"), ("E1", "'done'")])
def test_start_refuses_unknown_or_taken_tasks(repo, task_id: str, reason: str) -> None:
    root, env = repo
    r = task(root, env, "start", task_id)
    assert r.returncode == 1
    assert reason in r.stderr


def test_start_refuses_when_board_has_uncommitted_changes(repo) -> None:
    root, env = repo
    board = root / "docs" / "tasks.md"
    board.write_text(board.read_text() + "\nlocal edit\n")
    r = task(root, env, "start", "E3")
    assert r.returncode == 1
    assert "uncommitted" in r.stderr
    # Rolled back: no orphan worktree or branch, board row unchanged.
    assert not (Path(env["REDWATER_WT_ROOT"]) / "E3").exists()
    assert sh("git", "branch", "--list", "task/*", cwd=root).stdout.strip() == ""


def test_list_and_review_from_inside_worktree(repo) -> None:
    root, env = repo
    task(root, env, "start", "E3")
    wt = Path(env["REDWATER_WT_ROOT"]) / "E3"

    listed = task(root, env, "list").stdout
    assert "E3" in listed and "doing" in listed

    r = task(root, env, "review", "E3", cwd=wt)
    assert r.returncode == 0, r.stderr
    assert row(root, "E3")[3] == "review"


def test_merge_requires_approve_and_passing_check(repo) -> None:
    root, env = repo
    task(root, env, "start", "E3")
    wt = Path(env["REDWATER_WT_ROOT"]) / "E3"
    task(root, env, "review", "E3")

    r = task(root, env, "merge", "E3")
    assert r.returncode == 1 and "found: none" in r.stderr

    commit_review(wt, env, "E3", "- **Verdict:** CHANGES\n")
    r = task(root, env, "merge", "E3")
    assert r.returncode == 1 and "CHANGES" in r.stderr

    commit_review(wt, env, "E3", "- **Verdict:** CHANGES\n## Re-review\n- **Verdict:** APPROVE\n")
    failing = {**env, "REDWATER_CHECK_CMD": "false"}
    r = task(root, failing, "merge", "E3")
    assert r.returncode == 1 and "make check failed" in r.stderr

    r = task(root, env, "merge", "E3")
    assert r.returncode == 0, r.stderr
    assert row(root, "E3")[3] == "done"
    assert (root / "docs" / "reviews" / "E3.md").exists()
    assert not wt.exists()
    assert sh("git", "branch", "--list", "task/*", cwd=root).stdout.strip() == ""


def test_parallel_tasks_merge_without_conflicts(repo) -> None:
    root, env = repo
    wts = {}
    for task_id in ("E3", "E4"):
        assert task(root, env, "start", task_id).returncode == 0
        wts[task_id] = Path(env["REDWATER_WT_ROOT"]) / task_id

    # Both builders append to the worklog in parallel and get approved.
    for task_id, wt in wts.items():
        with (wt / "docs" / "worklog.md").open("a") as f:
            f.write(f"| today | {task_id} done |\n")
        sh("git", "commit", "-qam", "worklog", cwd=wt, env=env)
        commit_review(wt, env, task_id, "- **Verdict:** APPROVE\n")
        task(root, env, "review", task_id)

    for task_id in wts:
        r = task(root, env, "merge", task_id)
        assert r.returncode == 0, r.stderr

    worklog = (root / "docs" / "worklog.md").read_text()
    assert "E3 done" in worklog and "E4 done" in worklog
    assert row(root, "E3")[3] == row(root, "E4")[3] == "done"


@pytest.mark.parametrize("status", ["doing", "review"])
def test_start_refuses_tasks_in_progress(repo, status: str) -> None:
    root, env = repo
    board = root / "docs" / "tasks.md"
    board.write_text(
        board.read_text().replace(
            "| E3 | Worktree script: create/list | | todo |",
            f"| E3 | Worktree script: create/list | x | {status} |",
        )
    )
    sh("git", "commit", "-qam", "set status", cwd=root, env=env)
    r = task(root, env, "start", "E3")
    assert r.returncode == 1 and f"'{status}'" in r.stderr


def test_start_refuses_existing_worktree_or_branch(repo) -> None:
    root, env = repo
    (Path(env["REDWATER_WT_ROOT"]) / "E3").mkdir(parents=True)
    r = task(root, env, "start", "E3")
    assert r.returncode == 1 and "already exists" in r.stderr

    sh("git", "branch", "task/E4-make-check-gate", cwd=root, env=env)
    r = task(root, env, "start", "E4")
    assert r.returncode == 1 and "Branch already exists" in r.stderr
    assert row(root, "E4")[3] == "todo"


@pytest.mark.parametrize(
    "review",
    [
        "- **Verdict:** APPROVE | CHANGES\n",  # unfilled template
        "- **Verdict:** CHANGES\n\nI would approve after fixes. Verdict: APPROVE soon.\n",
    ],
)
def test_merge_ignores_anything_but_a_real_approve_header(repo, review: str) -> None:
    root, env = repo
    task(root, env, "start", "E3")
    wt = Path(env["REDWATER_WT_ROOT"]) / "E3"
    task(root, env, "review", "E3")
    commit_review(wt, env, "E3", review)
    r = task(root, env, "merge", "E3")
    assert r.returncode == 1 and "No APPROVE verdict" in r.stderr


def test_merge_refuses_commits_after_the_review(repo) -> None:
    root, env = repo
    task(root, env, "start", "E3")
    wt = Path(env["REDWATER_WT_ROOT"]) / "E3"
    task(root, env, "review", "E3")
    commit_review(wt, env, "E3", "- **Verdict:** APPROVE\n")
    (wt / "sneaky.py").write_text("x = 1\n")
    sh("git", "add", "-A", cwd=wt, env=env)
    sh("git", "commit", "-q", "-m", "after review", cwd=wt, env=env)
    r = task(root, env, "merge", "E3")
    assert r.returncode == 1 and "after the review" in r.stderr


def test_failed_check_leaves_main_unchanged_even_without_worktree(repo) -> None:
    root, env = repo
    task(root, env, "start", "E3")
    wt = Path(env["REDWATER_WT_ROOT"]) / "E3"
    task(root, env, "review", "E3")
    commit_review(wt, env, "E3", "- **Verdict:** APPROVE\n")
    sh(
        "git", "worktree", "remove", str(wt), cwd=root, env=env
    )  # worktree gone: check must still run

    head = sh("git", "rev-parse", "HEAD", cwd=root).stdout
    r = task(root, {**env, "REDWATER_CHECK_CMD": "false"}, "merge", "E3")
    assert r.returncode == 1 and "merged result" in r.stderr
    assert sh("git", "rev-parse", "HEAD", cwd=root).stdout == head
    assert not (root / ".git" / "MERGE_HEAD").exists()
    assert sh("git", "status", "--porcelain", cwd=root).stdout == ""


def test_merge_refuses_review_commit_with_other_files(repo) -> None:
    root, env = repo
    task(root, env, "start", "E3")
    wt = Path(env["REDWATER_WT_ROOT"]) / "E3"
    task(root, env, "review", "E3")
    (wt / "smuggled.py").write_text("x = 1\n")
    commit_review(wt, env, "E3", "- **Verdict:** APPROVE\n")  # commits both files
    r = task(root, env, "merge", "E3")
    assert r.returncode == 1 and "must contain only" in r.stderr
