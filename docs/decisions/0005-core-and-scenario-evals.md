# 0005 — Pure core state machine + JSON scenario evals

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human

## Context
The three product invariants (speaks only when called, stops when interrupted, asks before acting)
must be provable by agents in seconds, offline, before any audio or model is wired in. Evals need
a real system under test, and testers should add cases without writing code.

## Decision
- **`redwater.core.Assistant`** is pure logic: events in (`Heard`, `SpeechStarted`, `ButtonPressed`,
  `PlaybackFinished`, `Approve`, `Reject`, `Undo`), behaviour out through interfaces (`LLM`, `TTS`,
  `Tool`, `Clock`). Audio (VAD/STT/TTS) and the real model are adapters added in P1–P5.
- **Wake rule:** the name must open the utterance and be either preceded by a greeting
  (hey/hi/ok), followed by punctuation or the end of the utterance ("Red Water, …", "Red Water?"),
  or followed by a request word ("Red Water what's next"). Request words are question words,
  clear imperatives (tell, create, add, summarise, remind, explain, draft, send, give, please) and
  modals only with "you" ("Red Water can you …"). Possessives ("Red Water's notes"), statements
  ("Red Water pricing page needs work", "Red Water can be slow") and mid-sentence mentions are
  not calls.
  The button addresses exactly the next utterance.
- **Approval:** a proposed action is `pending` until `Approve`; `Reject` is final; `Undo` reverses an
  executed action via the tool's undo token. Approve with nothing pending does nothing.
- **Evals as data:** `evals/scenarios/*.json` (events + expectations) run by `redwater.scenario`.
  Unknown keys/types/expectations are errors. Response delay is recorded per reply.

## Alternatives considered
- Evals written as Python tests only — testers must write code; harder to review at a glance.
- Testing through real audio — slow, flaky, needs hardware; kept for later end-to-end checks.
- Name anywhere in the utterance — more false triggers ("Red Water pricing page…").

## Consequences
- P2/P4/P6 shrink to wiring: STT → `Heard`, VAD → `SpeechStarted`, UI buttons → `Approve/Reject/Undo`.
- The fake measures logic latency only; real end-to-end latency comes from P8 metrics.
- Known limits: mid-sentence or trailing calls ("…, Red Water, what do you think?") are missed by
  design; a name followed by an unlisted verb without punctuation ("Red Water calculate…") is
  missed; and a statement that happens to start with a listed word ("Red Water, what a demo!",
  "Red Water when tested was slow") still triggers. The button is the fallback. Revisit with
  real STT output in P2; every false trigger found becomes a scenario.
