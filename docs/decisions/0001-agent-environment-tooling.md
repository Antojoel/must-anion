# 0001 — Agent environment tooling

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human

## Context
One person must work like a team: shared context, parallel agents with roles, self-checking,
an unattended overnight run, and a fast handoff. Time budget is 16 hours total.

## Decision
- **Claude Code** as the primary agent runtime.
  - Role agents as files in `.claude/agents/` (planner, builder, tester, reviewer) — versioned with the repo.
  - Headless mode (`claude -p`) for the unattended overnight run, driven by a script in `scripts/`.
- **Context in the repo, not chat:** `CLAUDE.md` (rules), `docs/tasks.md` (board),
  `docs/decisions/` (ADRs), `docs/handoff.md` (state), `docs/worklog.md` (evidence).
  `AGENTS.md` points to `CLAUDE.md` so other agent tools share the same rules.
- **Parallelism via git worktrees:** one task = one branch = one worktree, so agents never
  edit the same checkout.
- **One self-check command:** `make check` = ruff + pytest + evals.
- **uv** for Python env/deps (fast, lockfile, one command setup).
- **GitHub + gh CLI** for the public repo and PRs.

## Alternatives considered
- A multi-agent framework (CrewAI, LangGraph, AutoGen) to orchestrate dev agents — more code
  to build and debug in 16h; Claude Code already provides roles, tools and headless runs.
- Shared context in Notion/Slack — invisible to agents and to someone cloning the repo.
- Separate clones per agent instead of worktrees — slower, more disk, harder to merge.
- pip/venv or Poetry — slower and more steps than uv for a fresh clone.

## Consequences
- Anyone with Claude Code can clone and run the same agent team.
- Rules drift is visible in git history.
- Depends on Claude Code / Anthropic API availability; the repo itself stays tool-agnostic
  enough (plain Markdown + Makefile) to switch agents.
