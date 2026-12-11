# 0018 — Speaker mode: the browser's echo canceller does the mic and playback

- **Date:** 2026-12-10
- **Status:** accepted (built in P20, live-tested 2026-12-11)
- **Decided by:** human (lead), after measurement

## Context
On laptop speakers Red Water's own voice reaches the mic about as loud as a person (ADR 0016).
The P19 echo guard stops self-interruption but misses a normal-voice "Wait". Invariant 2
("stops when interrupted") must hold without headphones. Tried on the lead's recordings, 2026-12-10:

| Approach | Result |
|---|---|
| Energy gate (P19, ratio 1.5, p90 coupling) | no false stops, but a normal "Wait" (0.15–0.17) is as loud as the echo (0.13–0.16): 0/3 caught |
| SpeexDSP echo canceller (ctypes, playback as reference, delay aligned ~150 ms) | removed ~25% of the echo |
| Band-energy double-talk detector | 1/3 caught, with false starts |
| macOS voice processing (AVAudioEngine, Swift helper) | would not start (-10875) or captured silence: in 48 kHz vs out 44.1 kHz, 7–9 mic channels |
| **Chrome `getUserMedia({echoCancellation: true})`, playback in the same tab** | **echo median 0.20 → 0.0000, max 0.84 → 0.13 (two 32–64 ms blips); "Wait" peaks 0.57 / 0.78 (5–6× the residual); first "Wait" weak (0.08), likely the canceller still converging in the first 2–3 s** |

Measured with `scripts/echo_test/` (3 passes: off / on quiet / on + three "Wait"s), MacBook Pro
speakers + built-in mic. The idea (browser as the audio device) is the standard WebRTC approach;
no code was copied from other projects.

## Decision
In speaker mode, the **web page is Red Water's mic and speaker**:
1. Page opens the mic with `echoCancellation: true, noiseSuppression: true` and streams 16 kHz PCM
   frames to the server (WebSocket or chunked POST) → the same VAD / Segmenter / STT path as today.
2. Server sends each TTS block to the page, which plays it **in the same tab** (so Chrome has the
   reference to cancel); the page reports played/finished.
3. Barge-in: the server's `stop` → page cuts playback at once (same `SpeechStarted` path); the
   Stop button and key S keep working.
4. With headphones (speaker mode off), the Mac's own audio path is unchanged.
5. The P19 own-voice transcript filter stays as a second layer. The P19 **loudness gate is off**
   in this mode: it compared the cleaned mic with the raw playback and blocked real voices
   (first live test: no speech detected at all while Red Water talked).

## Live test (2026-12-11, MacBook Pro speakers, Chrome, the lead's normal voice)
- "Wait" during long PM answers: **2 of 2 stopped it** (8 s and 8 s into the answer).
- Answers left alone: **0 self-interruptions** (3 answers played to the end).
- Found and fixed on the way: STT drops the comma in "Redwater as a PM analyse …", which was not
  a call; name + analyse / compare / propose / suggest / recap / "as a PM" now is.
- **Acceptance run** (session `20261211-112041`, same setup, after the review fixes):
  - **"Wait" stopped it 10 / 10** valid tries (target ≥ 9/10). Two more tries did not count:
    the lead spoke before any audio played, so the reply was dropped unspoken (the existing
    "don't talk over a human who is talking" rule), not a barge-in.
  - **0 self-interruptions in 5** untouched answers (up to ~20 s each; target ≤ 1 in 10 — 5 run).
  - Seen on the way: STT often drops commas and garbles "analyse" ("analyzes", "unless"), so some
    "Redwater as a PM …" requests were not calls. "Redwater, explain …" was always understood.
    Follow-up: accept verb forms ("analyzes") after the name.
- How "finished" and stop latency work (review P20 #5): the page does not report back. The server
  paces the audio itself (`BrowserSink`, at most `LEAD_S` = 250 ms ahead) and treats the reply as
  finished when its own clock says the last block has played. The recorded `stop_ms` is the time
  to mute plus a fixed `STOP_S` (30 ms) for the page to drop its queue, not a measurement in the page.
- Until someone clicks 🎙 (or after the page's mic is idle 2 s), replies fall back to the Mac
  speaker with no mic listening: then only the Stop button / key S interrupt. The terminal's mode
  line says so (review P20 #6).
- Wake-word change found in this test (review P20 #8, belongs with ADR 0016's wake rules): name
  + "analyse" or + "as a PM/PO/secretary" followed by a comma or a request word is a call; verb-like
  nouns ("recap feature", "compare view") and "as a PM tool" are not (eval
  `wake_persona_and_verb_nouns_about_red_water_are_not_calls`).

## Alternatives considered
- macOS voice processing — macOS-only, and failed on this Mac's device setup (see table).
- SpeexDSP / WebRTC APM Python bindings — new native deps (one needs SWIG), and SpeexDSP measured weak.
- USB speakerphone with hardware AEC — works, but needs hardware the reviewers may not have.
- Headphones only — fine for a demo, but the product is a meeting *speaker*.

## Consequences
- Works on Mac and on a Raspberry Pi (Chromium has the same canceller); no new Python packages.
- Speaker mode needs the page open in a Chromium browser, with mic permission.
- Adds a browser↔server audio path: latency (a few tens of ms) and a reconnect case to test.
- Acceptance (P20): on laptop speakers, a normal-voice "Wait" stops Red Water in ≥ 9/10 tries;
  ≤ 1 self-interruption in 10 long answers; stop latency measured; headphone mode unchanged.
