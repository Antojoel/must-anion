# 0002 — Red Water product stack

- **Date:** 2026-12-10
- **Status:** partly superseded by [0006](0006-mac-target-gemini-mini-models.md) (LLM → Gemini mini; target → Mac, Pi-friendly)
- **Decided by:** human

## Context
Red Water must listen continuously, respond only when called, stop instantly when interrupted,
and propose actions that need approval. It should run on a laptop and, ideally, a Raspberry Pi.
Latency and reliability must be measurable.

## Decision
- **Language:** Python 3.11 — best audio/ML ecosystem, runs on the Pi.
- **Server + UI:** FastAPI + WebSocket, serving a small static web UI
  (live transcript, speaking state, approval cards with Approve / Reject / Undo, summary, metrics).
- **Voice activity detection:** Silero VAD — drives both turn detection and barge-in.
- **Speech-to-text:** faster-whisper (local, `base`/`small` models). Cloud STT as fallback if Pi is too slow.
- **Wake:** name match on the transcript ("Red Water") + push-to-talk button. openWakeWord later if time allows.
- **LLM:** Claude API. Router sends quick requests to the **Secretary** persona on a fast model
  (`claude-haiku-5-5`) and deep requests to the **PM/PO** persona on a stronger model (`claude-sonnet-5-5`).
- **Text-to-speech:** Piper (local, fast on Pi). Playback is cancellable for barge-in.
- **Actions:** in-process mock tools (e.g. task tracker) with an action log that supports undo.
- **Metrics:** timestamps at each pipeline stage → end-of-speech-to-first-audio latency,
  interruption stop time, wake false-trigger / miss rates, eval pass rate.

## Alternatives considered
- Fully cloud voice (realtime speech APIs) — lowest effort but hides barge-in/wake logic we need
  to demonstrate, and costs per minute.
- Local LLM on the Pi — too slow for conversational latency.
- Node/TypeScript backend — weaker local STT/VAD options.
- React SPA — more build tooling than the UI needs.

## Consequences
- Every component sits behind an interface with a fake, so evals run offline in seconds.
- Pi deployment risk: audio I/O over AnyDesk is unverified — laptop demo is the fallback.
