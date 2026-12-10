# 0015 — Overnight run: queue, limits, morning report; never merges or pushes

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead)

## Context
The brief asks for an overnight run: the agent team keeps working while the lead sleeps, and the
lead starts the next day from a report, not from a guess. Unattended agents can hang, overspend,
or merge broken work, so the run needs hard limits and must leave every decision to the lead.

## Decision
- **`make overnight`** (`scripts/overnight.py`, under `caffeinate -i` so the Mac stays awake)
  works through **`docs/overnight-queue.md`**: one section per task with the builder's prompt.
  The lead edits the queue on `main` before the night.
- **Same flow as the day**, through the same scripts: `task.py start` → builder (ends with
  `task.py review`) → reviewer → **at most one fix round** (builder fixes, reviewer re-reviews) →
  `make check` in the task's worktree. Every agent run is recorded by `agent.py` as usual.
- **Limits:** each agent run has a time limit (killed after `minutes:`, default 45) and a cost cap
  (`claude --max-budget-usd`, at most `budget_usd:` and never more than what is left of the
  night's budget, default $15). No agent starts after the deadline (`--until`, default 07:00).
  `make check` steps time out too (E11), so nothing can hang the night.
- **Never merges, never pushes.** The runner only claims, builds, reviews and checks. A test
  scans the script for merge/push. Agents get `--disallowedTools` for push/merge/reset (best
  effort; E9 is the real path guard), and at the end the runner **verifies** that main gained only
  bookkeeping commits and no remote ref moved; the report says "verified" or shows a ⚠️.
- A run killed by its time limit has no cost report: it is charged its whole cap (`≤$X` in the
  report), so the night's budget holds. `--max-budget-usd` is checked between turns, so one run
  can go slightly over its cap.
- "Ready" uses the same review rules as `task.py merge` (shared `review_blockers`) plus a green
  `make check`; a fix that timed out or failed is not re-reviewed. The lead merges in the morning with `task.py merge`, which
  still requires APPROVE and a green `make check`.
- **A failing task never stops the queue**; it is reported with the reason.
- **Plan usage limit** (found on the day: a reviewer stopped with "hit your 5-hour limit"): the
  agent trace's `rate_limit_event` says when it resets. The runner waits until then (at least
  5 min) and retries the same agent, at most 3 times, if that is before the deadline; otherwise
  it ends the night and says why.
- **Morning report:** `reports/overnight-latest.md`, with a copy committed to `docs/overnight/` as
  evidence: per task the result (ready / changes / check-failed / not-finished / error /
  skipped), verdict, check, agent runs, time and cost, then "what to do this morning".
- One run at a time (lock file in `reports/`).

## Consequences
- The night can produce at most "ready to merge" branches; nothing reaches `main` without the
  lead. Bad work costs at most the night's budget.
- Tasks that need product decisions come back as questions instead of guesses (the builder prompt
  says so).
- Checked end to end on a throwaway clone with a fake `claude` (claim → build → review → check →
  report, nothing merged); unit tests cover limits, fix round, skips and crashes.
