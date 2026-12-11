# Decisions (ADRs)

One file per decision, never rewritten — superseded instead. Next number: one above the highest below.

Two numbers were used twice by tasks running in parallel. The files are kept as they are, because
reviews and run records link to them; refer to them by file name:

- 0007: `0007-asr-by-measurement.md` (speech-to-text chosen by measurement) and
  `0007-tts-playback-and-stop.md` (TTS playback and instant stop)
- 0016: `0016-speaker-mode.md` (P19 echo guard) and `0016-voice-wake-polish.md` (P13 wake rules)

To avoid it: a builder takes the next number when it **creates** the file and checks `main` first;
the reviewer flags a clash (as on P3).
