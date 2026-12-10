# 0006 — Mac target (Pi-friendly), private repo, Gemini mini models

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead)
- **Supersedes:** the LLM and target choices in [0002](0002-product-stack.md)

## Context
Time is limited (16h). The Raspberry Pi bonus adds hardware/audio risk over AnyDesk. Cost and
latency matter more than model depth for a meeting speaker prototype.

## Decision
- **Target: Mac only for now.** The Raspberry Pi (P10) is deferred, not dropped.
- **Stay Pi-friendly:** Python 3.11, no macOS-only APIs or packages in product code; audio through
  cross-platform libraries (e.g. `sounddevice`/PortAudio); models small enough for a Pi 5;
  config via `.env`, not hard-coded paths.
- **Repo stays private** on GitHub (Antojoel/must-anion); access shared on request.
- **Product LLM: Gemini API, smallest tier for everything.** Both personas use
  `gemini-3.5-flash-lite` (Google's current high-volume, low-cost model, checked 2026-12-10):
  - Secretary (fast): minimal thinking, short answers.
  - PM/PO (deep): same model, more thinking and a structured proposal prompt.
  Model IDs live in `.env` (`REDWATER_FAST_MODEL`, `REDWATER_DEEP_MODEL`) so they can change
  without code changes.
- **Speech stays local and small:** faster-whisper `tiny`/`base` for STT, a small Piper voice for TTS
  (free, offline, Pi-capable). Gemini Flash-Lite TTS is an optional later swap.
- **Dev agents unchanged:** Claude Code roles (planner/builder/tester/reviewer) build the product;
  Gemini is only what the product calls at runtime.

## Alternatives considered
- Claude models for the product (0002) — fine quality, but the lead chose Gemini for the product API.
- Larger Gemini models for the PM persona — deeper answers, higher latency/cost; revisit if the
  Flash-Lite PM output is too shallow in the demo.
- Gemini Live (speech-to-speech) — hides the wake/interrupt/approval logic we must demonstrate.

## Consequences
- Need `GEMINI_API_KEY` in `.env` (never committed).
- The `LLM` interface gets a Gemini adapter; fakes keep tests and evals offline.
- Pi port later = install deps on the Pi + pick audio devices; no code rewrite expected.
