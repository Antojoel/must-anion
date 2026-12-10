# P19 · run 05 · reviewer

- **When:** 2026-12-10 20:09 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P19-speaker-mode-no`
- **Duration:** 66s · **Turns:** 8 · **Cost:** $0.36
- **Outcome:** ok (exit 0)
- **Full trace:** [05-reviewer.jsonl](05-reviewer.jsonl)

## Prompt

> Re-review task P19 (round 4). Since your round-3 CHANGES: B fixed — the call/decision exemptions are gone; anything that started during playback and repeats what Red Water said is dropped, with tests that an echoed 'Go ahead.' never approves and echoed calls are dropped (the inverted test). A: all words but one must match; 'No, book the hall.' and 'Book the hall instead.' are kept tests. C: suspect band is 1.1x..ratio x, test uses ~1.4x. D: ADR Decision/Consequences and worklog rewritten. Re-check each finding, run make check yourself, add a '## Re-review (round 4)' section with a new verdict line, commit only your review file.

## What the agent did (7 tool calls)

1. `Bash` cat docs/reviews/P19.md && git log --oneline main..HEAD && grep -n "P19" docs/tasks.md
2. `Bash` git show --stat 24578c7 && git diff 31f362b..24578c7 -- src tests docs/worklog.md docs/decisions
3. `Bash` sed -n 85,175p src/redwater/echo.py && grep -n "_speaker_app" -A25 tests/test_echo.py | head -40 && ls /tmp/p19rr/
4. `Bash` (make check > /tmp/p19rr/check5.log 2>&1; echo "exit=$?") ; tail -15 /tmp/p19rr/check5.log
5. `Bash` cat > /tmp/p19rr/mut.py <<'EOF' ⏎ import sys, time ⏎ sys.path.insert(0, "tests") ⏎ import redwater.echo as E ⏎ import test_echo as T ⏎ from redwater.core import
6. `Bash` sed -n 1,20p src/redwater/echo.py; grep -n -i "never filter\|ratio 3\|3x\|slowly" docs/decisions/0016-speaker-mode.md README.md src/redwater/*.py | head; git st
7. `Bash` cat >> docs/reviews/P19.md <<'EOF' ⏎  ⏎ ## Re-review (round 4) ⏎  ⏎ - **Date:** 2026-12-10 ⏎ - **Commit reviewed:** 24578c7 ("an echo that looks like a call or 

## Final reply

**Verdict: APPROVE.** The review is in `docs/reviews/P19.md`, committed on the task branch as `51f8a69` ("review P19: APPROVE"). I committed only that file.

I ran `make check` myself and it passed with exit code 0: lint, format, 570 tests (2 skipped) and 33 evals, in 19.4 s.

All four open findings are fixed. I checked each one by running the real `App` and `EchoGuard`, not just by reading the code:
- **B (blocking):** an echoed "Go ahead." or "Red Water, how can I help?" that starts during playback is now dropped. I also forced the own-voice filter off: in that case the "never approves" test's scenario ends with the action `executed`. With the real filter it stays `pending`, so the test really protects the approval invariant.
- **A:** "No, book the hall." and "Book the hall instead." spoken during playback are kept. Real echoes like "Done." and "Book the room." are still dropped.
- **C:** a person at 1.4× the echo no longer raises the threshold (coupling stays at 0.100), and a person at 2× afterwards gets through on 10 of 10 frames, against 0 of 10 before.
- **D:** ADR 0016 and the worklog line now match the code.

There are two small items that don't block the merge:
1. In `echo.py`, the last sentence of the `is_own_voice` docstring is now false. It says callers never pass calls or approvals, which could lead someone to put the unsafe exemption back. It should be deleted.
2. A Stop-button press in speaker mode is recorded as if speech started during playback. This is rare and fails safe.

The file now has two sections titled "Re-review (round 4)": the earlier one reviews commit `056b1f0`, and the new one at the end reviews `24578c7`. In the new section I called the earlier one "round 3b", which is confusing. The final verdict line is the new APPROVE, and that is the one `scripts/task.py merge` reads.
