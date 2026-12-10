# P19 · run 02 · reviewer

- **When:** 2026-12-10 19:39 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P19-speaker-mode-no`
- **Duration:** 131s · **Turns:** 15 · **Cost:** $0.59
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Re-review task P19. The lead addressed findings 1-5 in the latest commit; note the echo model changed (90th-percentile coupling, ratio 1.5, chosen by replaying recorded echo, see ADR 0016). Re-check each finding, run make check yourself, add a '## Re-review' section with a new verdict line, commit only your review file.

## What the agent did (14 tool calls)

1. `Bash` cat docs/reviews/P19.md && git log --oneline main..HEAD && git status --short && grep -n "P19" docs/tasks.md
2. `Bash` git show --stat HEAD && git diff 353774e..HEAD -- src docs/decisions README.md docs/worklog.md
3. `Bash` make check; echo EXIT=$?
4. `Bash` grep -n "def voice_decision" -A40 src/redwater/core.py; grep -n "def strip_wake" -A25 src/redwater/core.py; grep -n "def playing" -A15 src/redwater/echo.py
5. `Bash` grep -n "gate\|SpeechStarted\|ended_at\|started_at" src/redwater/audio.py src/redwater/stt.py src/redwater/__main__.py src/redwater/core.py | head -60
6. `Bash` grep -rn "class Segmenter" src/ ; f=$(grep -rln "class Segmenter" src/); grep -n "gate\|SpeechStarted\|ended_at\|def " $f
7. `Bash` sed -n 185,300p src/redwater/audio_in.py
8. `Bash` grep -n "_RE = \|_STRICT = \|_YES\|_NO\b\|_UNDO" src/redwater/core.py | head -20; grep -n "say(\|speak(\|\.say\b" src/redwater/core.py | head -30; grep -n "Shal
9. `Bash` sed -n 286,300p src/redwater/core.py; sed -n 390,415p src/redwater/core.py
10. `Bash` git diff 353774e..HEAD -- tests/ | grep -n "^+def \|^+    def \|^+class " ; grep -rn "Red Water" src/redwater/*.py | grep -v "^\s*#" | grep -i "say\|prompt\|spo
11. `Bash` git diff 353774e..HEAD -- tests/
12. `Bash` mkdir -p /tmp/p19rr && cat > /tmp/p19rr/probe.py <<'EOF' ⏎ import time, numpy as np ⏎ from redwater.echo import EchoGuard ⏎ from redwater.app import App ⏎ from 
13. `Bash` sed -n 80,93p src/redwater/echo.py && grep -n "_recent_playback" -A12 src/redwater/echo.py | head -16 && grep -n "APPROVAL_WINDOW_MS =" src/redwater/core.py
14. `Bash` cat >> docs/reviews/P19.md <<'EOF' ⏎  ⏎ ## Re-review ⏎  ⏎ - **Date:** 2026-12-10 ⏎ - **Commit reviewed:** 748d30c ("address review"), on top of 353774e ⏎ - **ma

## Final reply

**Verdict: CHANGES.** I added a `## Re-review` section to `docs/reviews/P19.md` and committed only that file (commit `0a722be`). I ran `make check` myself and it passed: 563 tests passed (2 skipped) and all 33 evals passed.

The five earlier findings:
1. **Answers after playback being dropped:** fixed. The filter now only drops speech that started while Red Water was playing, and the words must match in order. "Go ahead.", "Book the room." and "Stop." spoken after playback are all kept now, with tests. But the fix caused problems A and B below.
2. **Echo level ratcheting up:** mostly fixed. The 90th-percentile model has a ceiling and no longer keeps climbing; what's left is problem C.
3. **No end-to-end barge-in test:** fixed. The new test runs playback → echo guard → segmenter → app → TTS. It checks that 2 s of echo doesn't stop Red Water and that a louder person does.
4. **Device picking:** fixed. A missing default device now exits with a clear message and the device list, and several name matches are all listed.
5. **Pi docs:** fixed. ADR 0016 now says to pass `--speaker-mode on` on a Pi with a loudspeaker.

The new problems, from a probe script using the real `App` and `EchoGuard`:
- **A. A person correcting Red Water mid-reply is silently dropped.** The matching threshold rounds down, so for four words a 50% match is enough to count as echo. While "Book the room… Shall I go ahead?" was playing, both "No, book the hall." and "Book the hall instead." were dropped. Red Water still stops talking, but the correction is lost.
- **B. Red Water can approve its own proposal (blocking).** Calls ("Red Water, …") and approve/reject/undo phrases are now never filtered, even when they started during playback. So an echoed "Go ahead." from its own "Shall I go ahead?" is kept, and the core accepts a bare "go ahead" for 20 s after asking. An echoed "Red Water, how can I help?" is also kept as a call to itself. That breaks "asks before acting" and "speaks only when called". Before this commit, both were filtered. One new test checks for exactly this unsafe behaviour and needs to be reversed.
- **C. Barge-in can still get harder (not blocking on its own).** The check meant to stop the guard learning from a person talking just under the threshold almost never applies. In the probe, a person at 1.4× the echo for 1 s raised the echo level by 1.4×. After that, a person at 2× the original echo got 0 of 10 frames through. The new test uses 2.8×, which now passes the gate outright, so it never tests the "just under" case. ADR 0016 also claims behaviour the code doesn't have.

The review file has a suggested fix for each.
