# Handoff

_Update at the end of every work session (human or agent). Newest state on top._

## Current state — 2026-12-11, midday (day 2)

- **Merged today:** P20 speaker mode via the browser's echo canceller (live: "Wait" stopped it
  10/10 on laptop speakers, 0 self-interruptions in 5 answers; ADR 0018), E8 README (clone →
  running in 3 commands), E7 one-page diagram (`docs/diagram.md`), D1 "What you used"
  (`docs/what-you-used.md`), board acceptance criteria for every open task.
- **In review:** D2 pitch script (`docs/pitch.md`), P21 wake verb forms ("Redwater analyzes …").
- **Gate:** `make check` green on main (~700 tests, 42 evals). Everything pushed.
- **How to demo:** `make run`, Chrome on http://127.0.0.1:8765, click 🎙 (laptop speakers) or use
  earphones. Say "Redwater, explain …" (always understood); the PM persona answers long enough to
  interrupt. Script and demo table: `docs/pitch.md`.

## Next up
1. Lead: rehearse with `docs/pitch.md`, then record the pitch (Loom) or give it live (D2).
2. Done: repo made public on request (D3); pitch as a 5-minute Loom via Slack (D2).
3. Optional: P15 LLM hardening (claimed, not started; worktree exists), P18 voice follow-ups,
   E9 path guard, E10 task.py hardening, P10 Raspberry Pi (needs AnyDesk access to Must's device).

## Current state — 2026-12-10, 23:00 (end of day 1)

- **Merged and pushed today (evening):** P7 summary, P19 speaker mode (echo guard + Stop button,
  key S), P8 measurements, P13 voice/wake polish. `make check` green on main.
- **Overnight run (E6):** started 22:00, made P8 + P13 ready, then hit the Claude plan's 5-hour
  usage limit on P15 and was stopped by the lead. P15 is claimed but has no code (worktree exists).
- **Interruption on laptop speakers:** measured that only an echo canceller fixes it; Chrome's
  works (ADR 0018). P20 builds it tomorrow. Today: earphones, or the Stop button on speakers.

## Next up (planned on day 1)
1. P20 — speaker mode via the browser's echo canceller (ADR 0018), live test with the lead.
2. Board fixes: acceptance criteria for open tasks; P19 row wording; P18 += share `models/` across
   worktrees; E3 path `../must-anion-wt/`; D1–D3 owners; duplicate ADR numbers 0007 and 0016.
3. P15 (restart or reset to todo); Raspberry Pi bonus (P10) if AnyDesk access to Must's Pi.
4. E7 diagram, E8 README, D1 table (draft in `private/d1-what-you-used.md`), D2 pitch.

## Earlier — 2026-12-10, after P2+P4+P6 — the live app (merged)

- **Run it:** `make run` (mic + voice + Gemini, headphones) or `uv run python -m redwater --text --mute`.
  Typed commands `/a /r /u /b /s /q`; session logs in `reports/sessions/`. ADR 0009.
- Barge-in stops the voice on the input thread; replies are dropped if someone talks over the
  thinking model; Gemini busy -> one retry. Reviewed: CHANGES (real barge-in bug) -> APPROVE.
- Next: P11 (speech filter polish) in review loop; P9 web UI; E11 then E6 overnight.

## Earlier — after P1, P3, P5 (merged)

- **P1 ears:** mic → Silero VAD → faster-whisper `small.en` (Apple GPU on Mac, CPU on Pi) → core events.
  `make asr` ranks STT engines on private voice clips; live log in `reports/asr-live.jsonl` (ADR 0007).
- **P3 voice:** Piper TTS, sentence streaming, stop within ~100 ms.
- **P5 brain:** Gemini `gemini-3.5-flash-lite`, Secretary / PM-PO router; code writes pre-approval
  speech (ADR 0008). Follow-ups in P11.
- Built in parallel: P3/P5 by builder agents in the background, P1 by the lead.

## Earlier — after E12 (merged)

- Every agent run goes through `scripts/agent.py run <role> <ID> "<prompt>"`: full trace +
  transcript in `docs/agent-runs/<ID>/`, committed on `main`. `docs/reviews/INDEX.md` shows every
  review round. E2–E5 reviewer replies imported. Task worktrees now in `../must-anion-wt/<ID>`.

## Earlier — after E5 (merged)

- Core logic in `src/redwater/core.py` (wake / interrupt / approval) behind interfaces with fakes;
  mock task tool with undo. 17 JSON scenarios in `evals/scenarios/` (add a file = add an eval).
- Mutation-checked: breaking each invariant fails evals. Reviewer: CHANGES ×2 → APPROVE.
- P2/P4/P6 are now mostly wiring (see board). Wake-rule limits documented in ADR 0005.

## Earlier — after E4 (merged)

- `make check` → `scripts/check.py`: all steps always run; summary table; failing test names;
  `reports/check-latest.json` (for agents / overnight run) and `.md`. Reviewed: APPROVE first pass.
- Follow-ups in E11; per-step timeout + no stale report should land before the overnight run (E6).

## Earlier — after E3 (merged)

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

## Next up (old, day 1 morning)

1. E6 — overnight run script (+ E11 #1–2: step timeout, no stale report) (must be running before end of day).
2. P1 — audio spike to confirm the product stack on laptop (and Pi if reachable).

## Decided by the lead (2026-12-10, ADR 0006)

- Mac only for now; Raspberry Pi deferred, code stays Pi-friendly.
- Repo stays private. (Changed 2026-12-11: public, at the Red Water team's request.)
- Product LLM: Gemini API, `gemini-3.5-flash-lite` for both personas; local small STT/TTS.

## Open questions (for the Red Water team)

- Live pitch or Loom; deadline on Dec 11?
- Preferred meeting input: live mic, recorded audio, or text simulator?
