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
- **Wake rule:** the name must open the utterance (optionally after hey/hi/ok); mentioning
  "Red Water" mid-sentence is not a call. The button addresses exactly the next utterance.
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
- Mid-sentence calls ("…, Red Water, what do you think?") are missed by design; revisit if demos show it.
