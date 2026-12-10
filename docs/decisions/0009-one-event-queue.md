# 0009 — The live app: one event queue, late replies dropped

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead)

## Context
Mic (VAD + STT), keyboard, the voice's "finished" callback and the model all produce events on
different threads. The core (`Assistant`) is pure and single-threaded, and the evals depend on that.

## Decision
- **One queue, one core thread.** Every input becomes an event on one queue; one thread calls
  `Assistant.handle`. The core stays single-threaded and testable with fakes.
- **Speech-to-text on its own thread** (`Segmenter(background_stt=True)`), so a new speech start
  (barge-in) is never delayed behind a transcription.
- **Barge-in on the input thread.** A human speech start stops the voice at once in `App.submit`
  (the mic's thread), not on the core thread, which may be waiting for the model (review P2 #1).
  A new request also stops whatever Red Water was still saying.
- **Late replies are dropped.** Human speech starts are counted with their time. Each spoken
  `Heard` carries the count at the moment the utterance *ended* (`speech_seq`), so anyone who
  starts talking during transcription, queueing or the model call makes the reply stale: it is not
  spoken and nothing is proposed (`dropped_replies` metric). Asking again works normally.
- **Gemini busy (503/429): one retry** after 0.4 s, within the same total time limit; other
  errors give a short spoken apology.
- **Typed commands** (`/a /r /u /b`) for approve / reject / undo / button until the web UI (P9).
  Action ids are shown on screen, not read aloud.

## Alternatives considered
- Async core (asyncio) — would rewrite the core and every eval for little gain at this size.
- Cancel the HTTP call on speech start — the SDK call cannot be cancelled cleanly; dropping the
  result gives the same behaviour for the meeting.

## Consequences
- While the model thinks, queued events wait (up to the 6 s / 15 s timeouts). Barge-in does not
  wait for them: it happens on the input thread.
- No echo cancellation: on laptop speakers Red Water can hear itself and stop. Use headphones.
