#!/usr/bin/env python3
"""One task = one branch = one worktree (CLAUDE.md rule 3).

Usage:
  scripts/task.py start <ID> [--owner ROLE] [--slug SLUG] [--no-sync]
  scripts/task.py list
  scripts/task.py review <ID>
  scripts/task.py merge <ID>          # lead only

Board edits (docs/tasks.md) are committed on `main` only, so parallel task branches
never conflict on the board. Works from the main checkout or from any task worktree.

Env overrides (used by tests): REDWATER_WT_ROOT, REDWATER_NO_SYNC, REDWATER_CHECK_CMD.
"""

from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

BOARD = "docs/tasks.md"
MAIN = "main"
VERDICT_RE = re.compile(r"^- \*\*Verdict:\*\* (APPROVE|CHANGES)[ \t]*$", re.MULTILINE)


class TaskError(Exception):
    pass


# ---------- git helpers ----------


def git(*args: str, cwd: Path) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise TaskError(f"git {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout.strip()


def main_root() -> Path:
    """Path of the main checkout (first entry of `git worktree list`)."""
    out = git("worktree", "list", "--porcelain", cwd=Path.cwd())
    first = out.splitlines()[0]
    return Path(first.split(" ", 1)[1])


def worktrees(root: Path) -> list[tuple[Path, str]]:
    """(path, branch) for every worktree that has a branch checked out."""
    items: list[tuple[Path, str]] = []
    path: Path | None = None
    for line in git("worktree", "list", "--porcelain", cwd=root).splitlines():
        if line.startswith("worktree "):
            path = Path(line.split(" ", 1)[1])
        elif line.startswith("branch ") and path is not None:
            items.append((path, line.split(" ", 1)[1].removeprefix("refs/heads/")))
    return items


def wt_root(root: Path) -> Path:
    override = os.environ.get("REDWATER_WT_ROOT")
    return Path(override) if override else root.parent / f"{root.name}-wt"


def env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes")


def run_check(cwd: Path) -> bool:
    check = shlex.split(os.environ.get("REDWATER_CHECK_CMD", "make check"))
    print(f"Running {' '.join(check)} in {cwd} ...")
    return subprocess.run(check, cwd=cwd).returncode == 0


def branch_exists(root: Path, branch: str) -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
        cwd=root,
        capture_output=True,
    )
    return result.returncode == 0


# ---------- board helpers ----------


def cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def find_row(root: Path, task_id: str) -> tuple[int, list[str]]:
    lines = (root / BOARD).read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if line.startswith(f"| {task_id} |"):
            return i, cells(line)
    raise TaskError(f"Task {task_id} is not on the board ({BOARD}).")


def update_row(
    root: Path,
    task_id: str,
    message: str,
    *,
    owner: str | None = None,
    status: str | None = None,
    branch: str | None = None,
) -> None:
    """Edit one board row and commit only docs/tasks.md on main."""
    if git("branch", "--show-current", cwd=root) != MAIN:
        raise TaskError(f"The main checkout ({root}) must be on '{MAIN}' to edit the board.")
    if git("status", "--porcelain", "--", BOARD, cwd=root):
        raise TaskError(f"{BOARD} has uncommitted changes in {root}. Commit or discard them first.")

    path = root / BOARD
    lines = path.read_text(encoding="utf-8").splitlines()
    i, row = find_row(root, task_id)
    if owner is not None:
        row[2] = owner
    if status is not None:
        row[3] = status
    if branch is not None and len(row) > 4:
        row[4] = branch
    lines[i] = "| " + " | ".join(row) + " |"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    git("commit", "-q", "-m", message, "--", BOARD, cwd=root)


def slugify(title: str, words: int = 3) -> str:
    parts = re.findall(r"[a-z0-9]+", title.lower())
    return "-".join(parts[:words]) or "task"


# ---------- commands ----------


def cmd_start(args: argparse.Namespace) -> None:
    root = main_root()
    task_id = args.id
    _, row = find_row(root, task_id)
    status = row[3]
    if status != "todo":
        raise TaskError(f"{task_id} is '{status}', not 'todo'. Pick another task.")

    branch = f"task/{task_id}-{args.slug or slugify(row[1])}"
    path = wt_root(root) / task_id
    if path.exists():
        raise TaskError(f"Worktree folder already exists: {path}")
    if branch_exists(root, branch):
        raise TaskError(f"Branch already exists: {branch}")

    path.parent.mkdir(parents=True, exist_ok=True)
    git("worktree", "add", "-q", str(path), "-b", branch, MAIN, cwd=root)
    try:
        update_row(
            root,
            task_id,
            f"board: claim {task_id}",
            owner=args.owner,
            status="doing",
            branch=branch,
        )
    except TaskError:
        # Roll back so a failed claim never leaves an orphan worktree or branch.
        subprocess.run(["git", "worktree", "remove", "--force", str(path)], cwd=root)
        subprocess.run(["git", "branch", "-D", "-q", branch], cwd=root)
        raise

    if not (args.no_sync or env_flag("REDWATER_NO_SYNC")):
        if subprocess.run(["uv", "sync", "-q"], cwd=path).returncode != 0:
            print(f"⚠️  uv sync failed in {path}; run it there before building.", file=sys.stderr)

    print(f"✅ {task_id} started on {branch}")
    print(f"   worktree: {path}")
    print(f"   next:     cd {path} && claude --agent {args.owner}")


def cmd_list(_: argparse.Namespace) -> None:
    root = main_root()
    rows = []
    for path, branch in worktrees(root):
        if not branch.startswith("task/"):
            continue
        task_id = branch.split("/", 1)[1].split("-", 1)[0]
        try:
            _, row = find_row(root, task_id)
            owner, status = row[2] or "-", row[3]
        except TaskError:
            owner, status = "-", "not on board"
        rows.append((task_id, status, owner, branch, str(path)))
    if not rows:
        print("No task worktrees. Start one with: scripts/task.py start <ID>")
        return
    print(f"{'ID':<5} {'STATUS':<8} {'OWNER':<10} {'BRANCH':<34} PATH")
    for r in rows:
        print(f"{r[0]:<5} {r[1]:<8} {r[2]:<10} {r[3]:<34} {r[4]}")


def cmd_review(args: argparse.Namespace) -> None:
    root = main_root()
    _, row = find_row(root, args.id)
    if row[3] != "doing":
        raise TaskError(f"{args.id} is '{row[3]}'; only 'doing' tasks can move to review.")
    update_row(root, args.id, f"board: {args.id} -> review", status="review")
    branch = row[4] if len(row) > 4 else ""
    print(f"✅ {args.id} is ready for review. Next: reviewer agent on {branch}")


def last_verdict(root: Path, branch: str, task_id: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{branch}:docs/reviews/{task_id}.md"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    found = VERDICT_RE.findall(result.stdout)
    return found[-1].upper() if found else None


def review_blockers(root: Path, task_id: str, branch: str) -> list[str]:
    """Why `merge` would refuse this branch on review grounds ([] = it would accept them).
    Shared with the overnight report, so 'ready' means what merge means (review E6 #4)."""
    verdict = last_verdict(root, branch, task_id)
    if verdict != "APPROVE":
        return [
            f"No APPROVE verdict for {task_id} (found: {verdict or 'none'}). "
            f"The reviewer must commit docs/reviews/{task_id}.md on {branch}."
        ]
    review_path = f"docs/reviews/{task_id}.md"
    reviewed_at = git("log", "-1", "--format=%H", branch, "--", review_path, cwd=root)
    if git("show", "--name-only", "--format=", reviewed_at, cwd=root).split() != [review_path]:
        return [f"The review commit for {task_id} must contain only {review_path}."]
    if git("diff", "--name-only", reviewed_at, branch, cwd=root):
        return [f"{branch} has commits after the review of {task_id}. Re-review them first."]
    path = next((p for p, b in worktrees(root) if b == branch), None)
    if path is not None and git("status", "--porcelain", cwd=path):
        return [f"Worktree {path} has uncommitted changes. Commit them first."]
    return []


def cmd_merge(args: argparse.Namespace) -> None:
    root = main_root()
    task_id = args.id
    _, row = find_row(root, task_id)
    if row[3] != "review":
        raise TaskError(f"{task_id} is '{row[3]}'; only tasks in 'review' can be merged.")
    branch = row[4] if len(row) > 4 else ""
    if not branch_exists(root, branch):
        raise TaskError(f"Branch '{branch}' from the board does not exist.")
    path = next((p for p, b in worktrees(root) if b == branch), None)
    blockers = review_blockers(root, task_id, branch)
    if blockers:
        raise TaskError(blockers[0])

    if git("status", "--porcelain", "--untracked-files=no", cwd=root):
        raise TaskError(f"The main checkout ({root}) has uncommitted changes. Commit them first.")
    if git("branch", "--show-current", cwd=root) != MAIN:
        raise TaskError(f"The main checkout must be on '{MAIN}'.")

    # Merge without committing, check the merged result, then commit or abort.
    merged = subprocess.run(
        ["git", "merge", "--no-ff", "--no-commit", "-q", branch],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if merged.returncode != 0:
        subprocess.run(["git", "merge", "--abort"], cwd=root, capture_output=True)
        raise TaskError(f"Merge conflict; merge aborted. Rebase {branch} on main and retry.")
    if not env_flag("REDWATER_NO_SYNC"):
        subprocess.run(["uv", "sync", "-q"], cwd=root)
    if not run_check(root):
        subprocess.run(["git", "merge", "--abort"], cwd=root, capture_output=True)
        raise TaskError("make check failed on the merged result. Merge aborted; main unchanged.")
    git("commit", "-q", "-m", f"merge {task_id}: {row[1]}", cwd=root)

    update_row(root, task_id, f"board: {task_id} done", status="done", branch=f"{branch} (merged)")
    if path is not None:
        git("worktree", "remove", str(path), cwd=root)
    git("branch", "-d", "-q", branch, cwd=root)
    print(f"✅ {task_id} merged into {MAIN}, worktree and branch removed.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="task.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("start", help="claim a task and create its branch + worktree")
    p.add_argument("id")
    p.add_argument("--owner", default="builder")
    p.add_argument("--slug")
    p.add_argument("--no-sync", action="store_true", help="skip uv sync in the new worktree")
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("list", help="show task worktrees and their board status")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("review", help="move a task from doing to review")
    p.add_argument("id")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("merge", help="lead only: merge an approved task and clean up")
    p.add_argument("id")
    p.set_defaults(func=cmd_merge)

    args = parser.parse_args(argv)
    try:
        args.func(args)
    except TaskError as err:
        print(f"❌ {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
