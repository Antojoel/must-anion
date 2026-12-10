# 0003 — Four agent roles: planner, builder, tester, reviewer

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human

## Context
One person must run several agents in parallel with clear roles, without them overwriting each
other, and with work checked by someone other than its author.

## Decision
Four roles, defined as Claude Code subagent files in `.claude/agents/`:

| Role | Job | Model | Why this model |
|---|---|---|---|
| planner | Goal → small tasks with acceptance criteria, parallel lanes | Opus | Planning errors are the most expensive; needs best reasoning |
| builder | One task, in its own worktree, with tests, `make check` green | Sonnet | Fast and cheaper; several run in parallel |
| tester | Adversarial tests/evals, esp. for the three invariants | Sonnet | High volume, well-specified work |
| reviewer | Independent verdict before merge, saved to `docs/reviews/` | Opus | Must catch subtle issues; runs once per task |

The human is the lead: sets goals, resolves conflicts, merges to `main`.
Reviews are files in `docs/reviews/<task-id>.md` so the reasoning is visible in the repo.

**How separation is enforced:**
- **Tool lists:** the planner has no `Bash` (cannot run or build anything); the reviewer has
  no `Edit`. The reviewer keeps `Write` so it can create its review file, but `Write` is not
  limited to a path.
- **Instructions:** each role lists the only paths it may change.
- **Worktrees:** each task runs in its own branch and folder (see E3).
- **Tests:** `tests/test_agent_roles.py` checks every role file exists and keeps its limits.

Known gap: path limits (e.g. "tester must not edit `src/`", "reviewer writes only its review
file") are instruction-level. Any role with `Write` or `Bash` could still write to any path.
A hook-based path guard is tracked as task E9. For headless runs, CLI permission rules narrow
this: `--allowedTools "Edit(docs/reviews/**)"` (Edit rules cover all file-writing tools).

## Alternatives considered
- One general agent doing everything — no independent check; context gets polluted.
- More roles (architect, docs writer, security) — more coordination overhead than 16h justifies.
- Same model for all roles — simpler, but either slower/costlier (all Opus) or weaker
  planning/review (all Sonnet).
- Reviews only in commit messages — lighter, but harder to show and audit.

## Consequences
- Every task follows plan → build → test → review → merge, which is the story for the pitch.
- Roles are versioned with the repo: anyone who clones gets the same team.
- Model choices can be revisited after seeing real cost and quality in the worklog.
