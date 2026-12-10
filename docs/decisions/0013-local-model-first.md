# 0013 — A local model first, Gemini as fallback

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead), task P14. Supersedes the "Gemini for everything" LLM choice in
  [0006](0006-mac-target-gemini-mini-models.md); the rest of 0006 stands.

## Context
The lead wants a small local model to be Red Water's brain, on the Mac and later on a Raspberry Pi.
Gemini was seen to be busy (503) live, and sends the meeting transcript off the machine.

## Decision
- **Primary: Ollama** (`/api/chat` with the standard library, no new dependency). Same personas,
  prompt, JSON schema, parsing and speech guard as Gemini (`llm_common`), so invariant 3 does not
  depend on which model answers.
- **Fallback: Gemini**, only when the local call fails (error, timeout, unusable output) and
  `GEMINI_API_KEY` is set. It is decided per request: the next one tries local again.
- **No local model** (no server, or not pulled): Gemini alone, else the scripted offline model.
- **Which model:** by measurement (`make llm`, cases in `evals/llm_cases.json`). The default
  `qwen3.5:2b` is provisional until the candidates have been measured.

## Alternatives considered
- Ollama's Python package — one more dependency for three HTTP calls.
- Asking both at once and taking the first answer — sends every request to the cloud and costs
  money even when local works.

## Consequences
- A failed local call adds its time before Gemini starts: worst case 6 s (fast) or 15 s (deep)
  on top of Gemini's own limit.
- With a Gemini key set, the transcript still leaves the machine whenever local fails. Remove the
  key to stay fully local.
- Some Ollama builds reject structured output (seen: MLX `gemma4:12b`, HTTP 501). Such a model
  fails every request; `make llm` shows it, so do not pick it.
