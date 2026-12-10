# 0007 — TTS playback: callback stream, stop by muting

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** builder (P3), pending review

## Context
`stop()` must silence audio within ~100 ms, even while Piper is still synthesising. It is called
from a different thread than the one playing. Measured on a MacBook (built-in speakers),
aborting a PortAudio stream takes 105–130 ms to return, in blocking and callback mode alike.

## Decision
- One thread synthesises sentence by sentence, one feeds the audio device.
- The device uses a callback stream (10 ms callbacks). `stop()` sets a mute flag that the next
  callback obeys, then returns. No PortAudio call is made from the caller's thread.
- The playback thread releases the stream afterwards; the next utterance waits for that.
- The recorded stop latency is an estimate: time in `stop()` + one callback + the output delay
  PortAudio reports (about 20 ms on the MacBook). It is not measured with a microphone.
- Manual check: `uv run python scripts/say.py "text" [--stop-after SECONDS]`.

## Alternatives considered
- Blocking writes and `abort()` to stop — over the 100 ms budget when measured to the return of
  `abort()`.
- `sounddevice.play()` + `sd.stop()` — one global stream, no sentence streaming.

## Consequences
- One output stream is opened per utterance.
- Speech that directly follows a stop starts after the old stream is released (~100 ms).
- P8 can check the real stop time with a microphone; Bluetooth speakers add their own delay.
