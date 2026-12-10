# P19 · run 03 · reviewer

- **When:** 2026-12-10 19:43 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P19-speaker-mode-no`
- **Duration:** 63s · **Turns:** 7 · **Cost:** $0.31
- **Outcome:** ok (exit 0)
- **Full trace:** [03-reviewer.jsonl](03-reviewer.jsonl)

## Prompt

> Re-review task P19. The lead addressed findings 1-5 (echo model changed: 90th-percentile coupling, ratio 1.5 chosen by replaying recorded echo, see ADR 0016) and, after a live test, made short utterances need an exact full repeat to count as own voice ('Wait!' was dropped). Re-check each finding, run make check yourself, add a '## Re-review' section with a new verdict line, commit only your review file.

## What the agent did (6 tool calls)

1. `Bash` cat docs/reviews/P19.md && git log --oneline main..HEAD && git diff main...HEAD --stat && grep -n "P19" docs/tasks.md
2. `Bash` git show ea3af36 --stat && git show ea3af36 -- src docs/decisions docs/worklog.md tests | head -400
3. `Bash` cat src/redwater/echo.py && git diff main...HEAD -- src/redwater/app.py && cat docs/decisions/0016-speaker-mode.md && grep -n "never_dropped\|just_under" -A25 t
4. `Bash` ls /tmp/p19rr/ 2>&1; make check > /tmp/p19rr_check.log 2>&1; echo "exit=$?"; tail -15 /tmp/p19rr_check.log
5. `Bash` uv run python -I /tmp/p19rr/probe.py 2>&1 | tail -40
6. `Bash` cat >> docs/reviews/P19.md <<'EOF' ⏎  ⏎ ## Re-review (round 3) ⏎  ⏎ - **Date:** 2026-12-10 ⏎ - **Commit reviewed:** ea3af36 ("a short barge-in ('Wait!') is neve

## Final reply

My verdict on P19 is **CHANGES**. The re-review is in `docs/reviews/P19.md` and committed as `95714df`; I changed no other file.

I ran `make check` myself: it passed with exit 0 (566 tests passed, 2 skipped, 33 evals passed).

- **Findings 1–5:** still fixed. The echo model (90th percentile, ratio 1.5) is a reasonable choice.
- **The "Wait!" change:** fine. Utterances of one or two words now count as own voice only if every word is repeated exactly, in order. "Wait!", "Wait what?" and "Stop it." are kept, and Red Water's own "Done." is still dropped.
- **Round-2 findings A, B and C:** not touched by the latest commit, and my probe still reproduces all three:
  - **B (blocks approval):** if the speaker echo of "Go ahead." is heard while Red Water is still asking "Shall I go ahead?", it is kept and counts as approval, so Red Water can approve its own proposal. An echoed "Red Water, how can I help?" is also kept and treated as a call. This puts "asks before acting" and "speaks only when called" at risk, and a test still asserts this unsafe behaviour.
  - **A (should fix, small):** short corrections said while it is talking are dropped as its own voice, e.g. "No, book the hall." and "Book the hall instead."
  - **C (can be a follow-up):** after someone talks just below the barge-in threshold, a person at twice the echo level can no longer get through.
- **New finding D:** ADR 0016 doesn't match the code. You said it records ratio 1.5, but its Decision section still says ratio 3 and "roughly 3x its echo". It describes slow-up/fast-down learning the code doesn't have, and it doesn't mention the new short-utterance rule.

To approve, I need B fixed with tests and D corrected.
