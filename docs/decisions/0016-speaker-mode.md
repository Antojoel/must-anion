# 0016 — Speaker mode: an echo guard instead of echo cancellation (for now)

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead)

## Context
Without headphones Red Water heard itself: it stopped its own replies ("someone is talking") and
transcribed its own "Done." as a person (lead's live test). Measured on a MacBook Pro: the echo
reaches the mic at ~0.2x the playback level on average but swings widely, peaking about as loud
as a person talking (echo median 0.04, max 0.16; quiet room 0.005; playback median 0.06).

## Decision
- **Speaker mode** (`--speaker-mode auto|on|off`, auto = on for built-in/laptop speakers, off for
  headphones/headsets) adds two cross-platform layers, no macOS-only code:
  1. **Echo guard:** while playing, a mic frame may start an utterance only if it is louder than
     `ratio x coupling x recent playback + floor`. The coupling is the 90th percentile of the
     echo/playback ratio over the last ~150 echo frames (~5 s); an average failed (it follows
     the quiet gaps between words and lets echo peaks through). It does not learn from runs that
     look like a person just under the threshold (1.1x..ratio x). `ratio` = 1.5
     (`REDWATER_ECHO_RATIO`): replaying a recording of pure echo, 1.2 gave a run of 4 echo frames
     (a false barge-in; 4 start one), 1.5 at most 1, 2.0 none.
  2. **Own-voice filter:** an utterance that STARTED while Red Water was playing (+ tail) and
     repeats, in order, a stretch of what it just said is its echo and is dropped ("ignored my
     own voice"), **even if it looks like a call or a "go ahead"**: an echoed "Shall I go
     ahead?" must never approve its own proposal (invariant 3). All words but one must match;
     1-2 word utterances must repeat exactly ("Done." yes, "Wait!" vs "what" no); close words
     ("fried" for "Friday") count from 3 words up. Utterances that start after playback (a
     person's answer) and typed lines are never filtered.
- Startup prints `Speaker · Mic · speaker mode`; `--mic` / `--speaker` choose devices by name.
- **Raspberry Pi:** auto only recognises laptop/built-in speakers. The Pi's jack is called
  "bcm2835 Headphones" and USB speakers "USB Audio Device", so on a Pi with a loudspeaker pass
  `--speaker-mode on` (or `REDWATER_SPEAKER_MODE=on`).

- **Stop button** (page, key S, `/x`): stops Red Water at once through the same path as a
  person talking over it. On laptop speakers this is the reliable way to interrupt.

## Consequences
- Live (lead, laptop speakers): replies finish without self-interruption, the own "Done." is not
  heard, and "Wait what?" at normal voice stopped it.
- A person must talk clearly over Red Water (about 1.5x its loudest recent echo). With headphones nothing
  changes.
- **Measured limit (lead's calibration recording):** on MacBook speakers a normal "Wait" is as
  loud in the mic as Red Water's echo at that moment (0.15-0.17 vs 0.13-0.16). Loudness cannot
  separate them; SpeexDSP echo cancellation (via ctypes) removed only ~25% of the echo, and a
  band-energy double-talk detector caught 1 of 3 "Wait"s with false starts. Next: P20, the OS
  echo canceller (macOS voice processing, as FaceTime uses), as an optional backend.
