# Handoff

_Update at the end of every work session (human or agent). Newest state on top._

## Current state — 2026-12-10, after E3 (merged)

- `scripts/task.py start|list|review|merge` runs the task flow. Board edits happen only on `main`;
  the worklog union-merges. `merge` needs an exact APPROVE verdict committed by the reviewer, no
  commits after it, and `make check` passing on the merged result.
- E3 reviewed: CHANGES (3 blocking) → fixed → APPROVE, and merged with its own `merge` gate.
- Headless reviewer permissions that work: `Edit(docs/reviews/**)`, read-only git, `make check`,
  `git add docs/reviews/<ID>.md`, `git commit:*`.

## Earlier — after E2 (merged)

- E2 reviewed by the reviewer agent: CHANGES (6 findings) → fixed → APPROVE. See `docs/reviews/E2.md`.
- Headless agent runs: `claude -p --agent <role> --allowedTools "..." -- "<prompt>"`; use `Edit(path)` rules to limit file writes.
- Agent team defined in `.claude/agents/`: planner (Opus), builder (Sonnet), tester (Sonnet),
  reviewer (Opus). Roles table in `CLAUDE.md`; reasons in ADR 0003. Reviews go to `docs/reviews/`.
- `tests/test_agent_roles.py` keeps the role files valid and their tool limits in place.
- Known gap: path limits are instruction-level → E9 (path-guard hook).

## Earlier — 2026-12-10, after hour 1

- Repo skeleton in place: rules (`CLAUDE.md`), task board, decision log, worklog.
- Stack decisions: [0001 agent tooling](decisions/0001-agent-environment-tooling.md) (accepted),
  [0002 product stack](decisions/0002-product-stack.md) (proposed — confirm after first audio spike).
- Python package `redwater` stub with a smoke test; `make check` runs lint + tests.

## Next up

1. E4/E5 — full `make check` gate and eval harness with fakes.
2. E6 — overnight run script (must be running before end of day).
3. P1 — audio spike to confirm the product stack on laptop (and Pi if reachable).

## Open questions (for the Red Water team)

- Does audio in/out work on the Pi through AnyDesk, or is a laptop demo preferred?
- Repo public or private-with-access?
- Live pitch or Loom; deadline?
- Preferred meeting input: live mic, recorded audio, or text simulator?
