# Handoff

_Update at the end of every work session (human or agent). Newest state on top._

## Current state — 2026-12-10, after hour 1

- Repo skeleton in place: rules (`CLAUDE.md`), task board, decision log, worklog.
- Stack decisions: [0001 agent tooling](decisions/0001-agent-environment-tooling.md) (accepted),
  [0002 product stack](decisions/0002-product-stack.md) (proposed — confirm after first audio spike).
- Python package `redwater` stub with a smoke test; `make check` runs lint + tests.

## Next up

1. E2 — agent role definitions.
2. E3/E4 — worktree script and full `make check` gate.
3. P1 — audio spike to confirm the product stack on laptop (and Pi if reachable).

## Open questions (for the Red Water team)

- Does audio in/out work on the Pi through AnyDesk, or is a laptop demo preferred?
- Repo public or private-with-access?
- Live pitch or Loom; deadline?
- Preferred meeting input: live mic, recorded audio, or text simulator?
