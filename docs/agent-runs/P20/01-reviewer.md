# P20 · run 01 · reviewer

- **When:** 2026-12-11 10:18 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P20-speaker-mode-with`
- **Duration:** 152s · **Turns:** 11 · **Cost:** $0.56
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task P20 (speaker mode through the browser's echo canceller, ADR 0018). Check against the P20 acceptance criteria in docs/tasks.md on main, the three invariants (especially 'stops when interrupted' and that the page mic cannot be driven by another site: /api/mic Origin/content-type checks), the pacing/stop logic in src/redwater/browser_audio.py, the wiring in __main__.py (loudness gate off only in page mode), and the wake-word additions in core.py (false calls). Live-test results are in the ADR. Run make check yourself. Be concise: blocking findings first. Write docs/reviews/P20.md with a verdict line and commit only that file.

## What the agent did (10 tool calls)

1. `Bash` git log --oneline main..HEAD && git diff main...HEAD --stat && git show main:docs/tasks.md | grep -n -A25 "P20" | head -80 && cat docs/reviews/README.md
2. `Bash` (make check > /tmp/p20check.log 2>&1; echo "EXIT=$?" >> /tmp/p20check.log) & cd /Users/user/personal/must-anion-wt/P20 && git diff main...HEAD -- src/ docs/
3. `Bash` sed -n 90,200p src/redwater/core.py; grep -n "allowed_origins" -A12 src/redwater/web.py | head -30; grep -n "_host_ok" -A10 src/redwater/web.py | head -15; grep
4. `Bash` grep -n "sink\|mute\|abort\|latency_s\|close()\|PlaybackFinished\|stop_ms" src/redwater/tts_piper.py | head -60
5. `Bash` sed -n 225,290p src/redwater/tts_piper.py; grep -n "def test_" tests/test_browser_audio.py; grep -rn "analy\|as a PM\|as a pm\|recap\|suggest" tests/ evals/ | g
6. `Bash` sed -n 170,327p tests/test_browser_audio.py
7. `Bash` uv run python -c " ⏎ from redwater.core import strip_wake ⏎ for t in ['Red Water as a PM tool would save us time.','Red Water recap feature is late.','Red Water
8. `Bash` sed -n 140,160p src/redwater/tts_piper.py; grep -rn "last_stop_latency_ms\|stop_ms" src/redwater/*.py | head
9. `Write` docs/reviews/P20.md
10. `Bash` git add docs/reviews/P20.md && git commit -q -m "review P20: CHANGES" -- docs/reviews/P20.md && git log --oneline -1

## Final reply

My verdict on P20 is **CHANGES**: three things block the merge. The review is in `docs/reviews/P20.md`, committed on the task branch as e60c852 (only that file).

I ran `make check` myself and it passed: 689 tests passed, 2 skipped, 41 evals passed.

**Blocking:**
1. **Live-test criteria not met.** The criteria ask for "Wait" to stop it in at least 9 of 10 tries, no more than 1 self-interruption in 10 long answers, and stop latency in the session log. The ADR has 2 of 2 stops and 3 answers, and says itself that the rest is "not yet measured". Also, the stop latency logged in page mode is the time to mute plus a fixed 30 ms guess, not a measurement from the page.
2. **Another website can take over the page's speaker.** The page's mic upload (`/api/mic`) is properly protected. But its audio stream (`/audio`) has no Origin check, and each new connection replaces the current one. Any website open in the same browser can open that stream, kick the real page off and swallow Red Water's replies and stop messages. Fix: refuse a request whose Origin is another site, and add a test like the one for the mic.
3. **New false calls ("speaks only when called").** I ran the wake check on these four sentences and each one counts as a call:
   - "Red Water as a PM tool would save us time."
   - "Red Water recap feature is late."
   - "Red Water compare view needs work."
   - "Red Water propose flow is confusing."

   Fix: accept "as a PM" only when a comma or a request word comes after it, and add these four as negative cases (ideally as an eval too).

**Non-blocking:**
- Mic chunks can reach the server out of order, because the page sends them without waiting and the server handles them in parallel.
- The page never reports that playback finished; the server works it out from its own timing. That's fine, but the ADR should say so since the criteria say otherwise.
- Before you click 🎙 on the page, or once its mic goes quiet for 2 s, replies play on the Mac speaker with no mic listening. Only the Stop button and key S can stop them then.
- The 🎙 button stays green after the audio stream drops.
- The wake-word change should have been its own task, and the worklog line is missing its estimate column.

Loudness gate wiring and the headphone path are fine: the gate is off only when the page is the mic, and the headphone setup is unchanged.
