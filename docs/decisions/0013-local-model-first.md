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

## Measured (2026-12-10 16:55 IST, `make llm`, M2 Pro, 12 Red Water requests)

| Model | Correct | p50 | Max |
|---|---|---|---|
| **`qwen3.5:2b` (local, default)** | 10/12 | **628 ms** | 939 ms |
| `qwen2.5:7b` (local) | 10/12 | 1142 ms | 3179 ms |
| Gemini `gemini-3.5-flash-lite` (earlier run) | 10/12 | 1009 ms | 5177 ms, plus 503 "high demand" errors |

`qwen3.5:2b` refuses schema-constrained output on Ollama 0.40 (HTTP 501). The adapter then asks
for JSON in the prompt and parses leniently (code fences, surrounding text), remembering the
model. The speech guard and parser are the same either way, so invariant 3 does not depend on it.

## Note (2026-12-10, after review P14 re-review 2)
Earlier bullets say a model that returns HTTP 501 "fails every request"; that was before the
prompted-JSON fallback above. Now such a model works via prompted JSON; only if that also fails
does the call fall back to Gemini.

## Default changed to `qwen3.5:4b` (2026-12-10 17:00 IST, task P16)

All three Qwen 3.5 sizes measured in one `make llm` run (M2 Pro):

| Model | Correct | p50 | Max |
|---|---|---|---|
| **`qwen3.5:4b` (new default)** | **11/12** | 865 ms | 2905 ms |
| `qwen3.5:2b` | 9/12 | 472 ms | 1487 ms |
| `qwen3.5:0.8b` | 8/12 | 287 ms | 2363 ms |

Correctness first (the ranking rule), still under a second typical. In the end-to-end run the 2B
also dropped "Friday" from a task title and missed an agenda that had been said. `qwen3.5:2b`
stays the documented choice for slower machines (Raspberry Pi): `REDWATER_LOCAL_MODEL=qwen3.5:2b`.
