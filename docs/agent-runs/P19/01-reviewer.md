# P19 · run 01 · reviewer

- **When:** 2026-12-10 19:34 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P19-speaker-mode-no`
- **Duration:** 118s · **Turns:** 11 · **Cost:** $0.48
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task P19 (speaker mode) on branch task/P19-speaker-mode-no-headphones against main. See ADR 0016 on the branch. Above all check invariant 2 (stops when interrupted): with speaker mode off (headphones) behaviour must be exactly unchanged; with it on, a person clearly louder than the echo must still start speech and stop playback; typed lines are never filtered; the own-voice filter cannot drop a real request that merely shares words (e.g. 'Red Water, stop'). Also thread-safety (TTS thread notes playback, mic thread asks), device selection errors, Pi-friendliness. Run make check yourself. Write docs/reviews/P19.md, commit only that file.

## What the agent did (10 tool calls)

1. `Bash` git log --oneline main..HEAD && git diff main...HEAD --stat && grep -n "P19" docs/tasks.md && cat docs/reviews/README.md
2. `Bash` git diff main...HEAD -- src docs
3. `Bash` cat tests/test_echo.py
4. `Bash` (make check > /tmp/p19-check.log 2>&1; echo "EXIT=$?" >> /tmp/p19-check.log) ; tail -30 /tmp/p19-check.log
5. `Bash` sed -n 95,150p src/redwater/__main__.py; grep -rn "on_block\|class .*TTS\|PiperTTS(" src/redwater/*.py | head -30; grep -rn -i "go ahead\|say yes\|yes or no\|ap
6. `Bash` grep -n "_say(" src/redwater/core.py | head -30; grep -n -i "stop" src/redwater/core.py | head -20; cat > /tmp/p19probe.py <<'EOF' ⏎ import numpy as np ⏎ from r
7. `Bash` sed -n 40,52p src/redwater/core.py; sed -n 420,435p src/redwater/core.py; cat > /tmp/p19probe2.py <<'EOF' ⏎ import numpy as np ⏎ from redwater.echo import EchoG
8. `Bash` grep -n -A8 "^class Heard" src/redwater/core.py; grep -n "Heard(" src/redwater/audio_in.py
9. `Write` docs/reviews/P19.md
10. `Bash` git add docs/reviews/P19.md && git commit -m "review P19: CHANGES" -- docs/reviews/P19.md && git status --short

## Final reply

My verdict on P19 is **CHANGES**. The review is in `docs/reviews/P19.md`, committed on the branch as 353774e.

I ran `make check` myself and it passed: 552 tests passed (2 skipped) and 33 evals passed.

**What holds:**
- **Headphones:** with speaker mode off, behaviour is exactly as before. All the new hooks are switched off, and when a person starts talking, playback still stops at once.
- **Typed lines** are never filtered, and a test covers it.
- **Thread safety:** the TTS, core, mic and speech-to-text threads all go through one lock, so this is fine.
- **Pi-friendliness:** no new dependencies and nothing macOS-only.

**Findings that need fixing:**
1. **The own-voice filter drops real requests.** I tested it with a script: after Red Water says "…Shall I go ahead?", a spoken "Go ahead.", "Yes, go ahead.", "Book the room." and even "Red Water, book the room" are all dropped. "Red Water, stop" is also dropped if the last reply contained "Red Water" and "stopped". This breaks the main spoken-approval exchange in speaker mode, and it is exactly the case you asked me to check. Suggested fix:
   - never filter lines that start with the wake word, or that are an approve / reject / undo;
   - only filter utterances that *started* while Red Water was playing;
   - match the words in order, not as a loose set.
2. **Barge-in gets harder the more a person talks over Red Water.** The guard learns the echo level from every frame it rejects, including a real person's voice. In my script, someone at 2.8× the echo got 0 frames through in about a second. Meanwhile the bar they have to clear rose 2.4×, and it never comes back down for later replies. This is a risk to "stops when interrupted" in speaker mode.
3. **No end-to-end test of the interrupt in speaker mode.** Playback → a loud voice → speech detected → TTS stops, and the opposite case where echo-level sound must not stop it. The project rules require a test or eval for anything that could break this invariant.
4. **Minor:** `pick_devices` now also runs in headphone mode. If there is no default output device, startup crashes with a traceback instead of a clear message.
5. **Minor, docs:** on a Pi, "auto" leaves speaker mode off even with a loudspeaker attached, because the audio jack is named "bcm2835 Headphones". That is safe, but ADR 0016 or the README should say to pass `--speaker-mode on`.

The branch is actually named `task/P19-speaker-mode-no`, not `…-no-headphones`. The review file uses the longer name you gave; it only affects that header line, not the merge.
