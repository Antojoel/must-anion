# 0014 — Kokoro-82M as the default voice, switchable live; Piper kept

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead)

## Context
Piper `en_US-lessac-low` (~15.7 M parameters, 16 kHz) was picked in P3 for speed and size, but it
sounds robotic: the weakest part of the demo. The lead chose Kokoro and asked for a switch in the UI.

## Decision
- **Kokoro-82M via `kokoro-onnx`** (onnxruntime + espeak-ng phonemizer; no PyTorch, so it stays
  Pi-installable). Model files from the kokoro-onnx release `model-files-v1.0`, downloaded to
  `models/kokoro/` (gitignored) on first use. Default model **int8**, voice `af_heart`.
- **Piper stays** as the fast, smallest engine (Pi, or if Kokoro files are missing — startup falls
  back to Piper automatically).
- **Switch live** from the web page (engine + voice + ▶ Preview) or `--voice kokoro|piper`,
  `REDWATER_TTS_ENGINE`, `REDWATER_KOKORO_VOICE`, `REDWATER_KOKORO_MODEL`. A switch applies from
  the next utterance: each utterance keeps its synthesiser (and sample rate), so a reply is never
  garbled mid-sentence. Stop-on-interrupt is unchanged (same playback path). Only the newest of
  several quick switches takes effect. The dropdowns switch silently; only ▶ Preview speaks, and
  not while a reply is playing, so a switch never cuts a reply off.
- The preview speaks only when a person presses the button: that is a call (invariant 1).

## Measured (M2 Pro, 2026-12-10)
| Engine | Params | Per sentence (first audio) | Real-time factor |
|---|---|---|---|
| Kokoro int8 (97 MB) | 82 M | 240–500 ms | 0.14 |
| Kokoro fp32 (320 MB) | 82 M | 440–850 ms | 0.25 |
| Piper lessac-low (63 MB) | 15.7 M | fastest | — |

## Consequences
- ~100–400 ms more before Red Water starts speaking than with Piper; sentence streaming hides
  the rest. On a Pi 5, Kokoro will be several times slower: use Piper there (P10).
- New dependency `kokoro-onnx` (+ phonemizer, espeakng-loader, onnxruntime).
