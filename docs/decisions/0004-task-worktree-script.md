# 0004 — Task worktrees and board changes go through one script

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human

## Context
Several builders work in parallel, each in its own worktree. If every branch edits
`docs/tasks.md` and appends to `docs/worklog.md`, merges conflict (git treats adjacent changed
lines as a conflict). Merging also needs a consistent gate: reviewer approval plus `make check`.

## Decision
- `scripts/task.py` (stdlib Python, runs on 3.9+) with four commands: `start`, `list`, `review`, `merge`.
- **The board lives on `main` only.** The script edits a row and commits just `docs/tasks.md` on
  `main`; task branches never touch it. Works from any worktree (it finds the main checkout).
- **Worklog uses git's built-in `union` merge** (`.gitattributes`), so parallel appends keep all lines.
- **`merge` is the gate:** requires the last verdict in `docs/reviews/<ID>.md` on the branch to be
  APPROVE, a clean worktree and a passing `make check`; uses `--no-ff` so each task is one merge
  commit; then marks `done` and removes the worktree and branch.

## Alternatives considered
- Bash script — harder to test and to edit Markdown tables safely.
- Each branch edits its own board row — conflicts as soon as two adjacent rows change in parallel.
- GitHub PRs + Actions as the gate — slower loop, needs network; can be added on top later.
- Board in a JSON/YAML file — easier to parse, but less readable for humans and in the pitch.

## Consequences
- Parallel tasks merge cleanly (covered by `tests/test_task_script.py::test_parallel_tasks_merge_without_conflicts`).
- `main` gets small "board:" commits; history shows exactly when each task moved.
- Builders need permission to run `scripts/task.py review` in headless runs.
