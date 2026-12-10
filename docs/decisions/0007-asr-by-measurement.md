# 0007 — Speech-to-text chosen by measurement, and kept under watch

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead), from measured data

## Context
The first live mic test with Whisper `base` was fast (~310 ms) but misheard the lead's voice
("Hello Hawaiio", "Redwater Eton Capill") and missed a call. Missing or inventing a call breaks
"speaks only when called", so ASR quality is a product risk, not a detail.

## Decision
- Record real utterances (`listen.py --save private/stt-clips`, never committed) with reference
  text, and rank candidates with `make asr`: **calls detected correctly first, then WER, then latency.**
- Measured on 4 of the lead's utterances (2026-12-10):

  | Candidate | Calls right | WER | Avg latency |
  |---|---|---|---|
  | `small.en`, Apple GPU (mps) | 4/4 | 19% | 315 ms |
  | `small.en`, Apple GPU (mps) + "Red Water" hotword | 4/4 | 19% | 380 ms |
  | `small.en`, CPU | 4/4 | 19% | 1155 ms |
  | Gemini `gemini-3.5-flash-lite` transcription (API) | 4/4 | 26% | 1466 ms |
  | `base.en`, CPU | 3/4 | 35% | 323 ms |
  | `base`, CPU (previous default) | 3/4 | 44% | 329 ms |
  | `base`, CPU + "Red Water" hotword (earlier run) | 2/4 | 54% | 325 ms |

  Source: `make asr` run 2026-12-10 13:44 IST (`reports/asr-latest.md`, not committed: it embeds
  transcripts of the lead's voice clips).

- **Default: `small.en`**, on `mps` for Apple Silicon Macs and `cpu` elsewhere (Pi), with automatic
  CPU fallback. Hotword bias **off** by default: no accuracy gain for `small.en` (+65 ms) and a
  clear loss for `base` models. Opt in with `REDWATER_STT_HOTWORDS="Red Water"` and re-check with `make asr`.
- **Keep watching:** live runs append every utterance to `reports/asr-live.jsonl` (model, STT ms,
  called?). The overnight run re-runs `make asr`; Gemini transcription is a standing candidate.

## Alternatives considered
- Keep `base` for speed — misses calls on real voice; speed gain is lost on the Mac's GPU anyway.
- Gemini transcription as default — network round trip on every utterance and audio leaves the
  device; kept as a measured candidate.
- `large-v3-turbo` — better again but far beyond "mini" and too slow for a Pi.

## Consequences
- 4 clips from one speaker is a small sample: more clips (other voices, room noise) should be
  added before trusting small differences. On a Pi 5, `small.en` on CPU will be slower than on the
  Mac's GPU — measure there before P10.
