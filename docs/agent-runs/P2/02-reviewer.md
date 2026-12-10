# P2 · run 02 · reviewer

- **When:** 2026-12-10 16:17 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P2-wake-logic-name`
- **Duration:** 70s · **Turns:** 9 · **Cost:** $0.40
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Re-review task P2 on branch task/P2-wake-logic-name. The lead addressed your findings in commit ff5d4b1. Check each finding in docs/reviews/P2.md (especially re-run your barge-in repro and the stale-reply case), run make check yourself, add a '## Re-review' section with a new verdict line, and commit only your review file.

## What the agent did (8 tool calls)

1. `Bash` cat docs/reviews/P2.md && git log --oneline main..HEAD && git status --short && cat docs/reviews/README.md
2. `Bash` git show ff5d4b1 --stat && git show ff5d4b1 -- src/ docs/decisions
3. `Bash` sed -n 140,260p src/redwater/core.py && grep -n "class ShowingTTS" -A40 src/redwater/app.py && grep -n "speech_seq\|_loop\|def run\|interruptions" src/redwater/
4. `Bash` git show ff5d4b1 -- tests/ && grep -n "_REQUEST_WORDS\s*=" -A8 src/redwater/core.py && grep -rn "hey Red Water\|hey red water" tests evals | head
5. `Bash` sed -n 1,60p tests/test_app.py && grep -n "during_next_call\|class FakeLLM" -A3 src/redwater/fakes.py | head -30 && grep -n "def drain\|def start\|def stop" -A1
6. `Bash` cat > /tmp/p2_repro.py <<'EOF' ⏎ import time ⏎ from redwater.app import App ⏎ from redwater.core import Heard, SpeechStarted, strip_wake ⏎ from redwater.fakes i
7. `Bash` make check 2>&1 | tail -15; git status --short
8. `Bash` cat >> docs/reviews/P2.md <<'EOF' ⏎  ⏎ ## Re-review ⏎  ⏎ - **Verdict:** APPROVE ⏎ - **Reviewer:** reviewer agent (Opus) ⏎ - **Date:** 2026-12-10 ⏎ - **Branch:**

## Final reply

**Verdict: APPROVE.** I added a `## Re-review` section to `docs/reviews/P2.md` and committed only that file on `task/P2-wake-logic-name` (a47d4f3).

I ran `make check` myself: it passed, with 252 tests passing and 2 skipped, and all 22 evals passing.

All six findings are fixed in ff5d4b1:
1. **Barge-in waiting on the model call:** I re-ran my original repro and another with the core running on its own thread and stuck in a model call. In both, the voice was already off right after the interruption was received, and the late reply was dropped. The interruption is counted once, not twice.
2. **Stale reply:** each utterance now records when it ended, and the app compares that time with when people started talking. In my tests, someone who starts after the caller finished causes the reply to be dropped, including when two calls are queued. The caller's own speech does not cause a drop.
3. **Retry deadline:** the retry now only gets the time left, and is skipped if less than 1 s remains. There is a test for the skip.
4. **Trailing name on statements:** statements like "I said, hey Red Water." and "Thanks, Red Water." no longer count as calls. Questions and requests still do.
5. **Unused `last_proposed`:** removed.
6. **ADR 0009:** corrected to say barge-in no longer waits for the model.

Two small non-blocking points:
- The fix stopped accepting "hey" before a trailing name, so "What's next, hey Red Water?" is no longer a call. It just stays silent, so "speaks only when called" still holds. Either allow it again for questions or record it in a test as an accepted miss.
- No test checks that a retry that does run gets only the remaining time.
