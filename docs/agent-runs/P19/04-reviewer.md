# P19 · run 04 · reviewer

- **When:** 2026-12-10 20:04 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P19-speaker-mode-no`
- **Duration:** 68s · **Turns:** 7 · **Cost:** $0.38
- **Outcome:** ok (exit 0)
- **Full trace:** [04-reviewer.jsonl](04-reviewer.jsonl)

## Prompt

> Re-review task P19. Since your CHANGES: findings 1-5 addressed (echo model: 90th-percentile coupling, ratio 1.5 chosen by replaying recorded echo); short utterances need an exact full repeat to count as own voice (live 'Wait!' was dropped); a Stop button (page, key S, /x) goes through the barge-in path; ADR 0016 records the measured limit on laptop speakers and P20 (OS echo cancellation) as next. Re-check each finding, run make check yourself, add a '## Re-review' section with a new verdict line, commit only your review file.

## What the agent did (6 tool calls)

1. `Bash` cat docs/reviews/P19.md && git log --oneline main..HEAD && git diff main...HEAD --stat && grep -n "P19\|P20" docs/tasks.md
2. `Bash` git show 056b1f0 --stat && git show 056b1f0 -- src tests && cat docs/decisions/0016-speaker-mode.md && cat src/redwater/echo.py && git diff main...HEAD -- src/r
3. `Bash` make check > /tmp/p19rr/check4.log 2>&1; echo "exit=$?"; tail -15 /tmp/p19rr/check4.log; ls /tmp/p19rr/ && (uv run python /tmp/p19rr/probe.py 2>&1 | tail -40)
4. `Bash` grep -n "SpeechStarted\|_start_times\|speech_seq\|def _on_speech_started" -A3 src/redwater/app.py src/redwater/core.py | head -90; grep -n "def test_calls_and_d
5. `Bash` grep -n "key\|/m \|Summary\|speaker" README.md | head -20; grep -n "P19" docs/worklog.md
6. `Bash` cat >> docs/reviews/P19.md <<'EOF' ⏎  ⏎ ## Re-review (round 4) ⏎  ⏎ - **Date:** 2026-12-10 ⏎ - **Commit reviewed:** 056b1f0 ("Stop button … ADR: measured limit,

## Final reply

**Verdict: CHANGES.** I added the round-4 section to `docs/reviews/P19.md` and committed it as 31f362b.

I ran `make check` myself and it passes: exit 0, 567 tests passed and 2 skipped, 33 evals passed.

- **Findings 1–5:** these were already fixed in round 2 and are still fixed. The 90th-percentile model, ratio 1.5 and the exact-repeat rule for short utterances ("Wait!" kept, "Done." dropped) are fine.
- **Stop button:** OK. The page button, key S and `/x` all go through the same path as a person talking over Red Water, and a test covers it. There is one minor, non-blocking edge case: pressing the button can make a person's utterance that was already under way look as if it started during playback.
- **Round-3 findings A–D:** 056b1f0 does not touch any of them. I re-ran my probe script from round 3 on this commit and got the same results:
  - **B (blocking, invariants 1 and 3):** utterances that call Red Water or approve, reject or undo are still never filtered, even when they started during playback. If Red Water's own "Go ahead." is picked up by the mic while it asks "Shall I go ahead?", it reaches the core as an approval. An echoed "Red Water, how can I help?" also gets through as a call. A test still asserts that the echoed "Go ahead." is kept. The new ADR note makes this more urgent: on laptop speakers loudness cannot tell a voice from the echo, so this filter is the only defence left.
  - **A:** the rounding is unchanged, so "No, book the hall." spoken during playback is still dropped.
  - **C (non-blocking):** someone talking just under the barge-in threshold still raises it. After a person at 1.4× the echo, a person at 2× gets 0 of 10 frames through.
  - **D:** ADR 0016 still describes ratio 3, "slowly upwards and fast downwards" learning, and the never-filter rule from B. The worklog line also still says ratio 3.

To approve, I need B fixed with tests (that test inverted, plus one showing an echoed "Go ahead." never approves), D corrected in the ADR and worklog, and A fixed. C can become a follow-up task if you prefer.
