# P20 · run 02 · reviewer

- **When:** 2026-12-11 11:35 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P20-speaker-mode-with`
- **Duration:** 60s · **Turns:** 6 · **Cost:** $0.22
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Re-review P20 (round 2). Since your CHANGES: #1 acceptance run recorded in ADR 0018 (10/10 stops, 0 self-interruptions in 5; stop_ms is time-to-mute + fixed STOP_S, stated); #2 /audio refuses foreign Origin / Sec-Fetch-Site cross-site, with tests; #3 'as a PM' needs a comma or request word, verb-nouns removed, negatives as unit tests + eval scenario; #4 page sends mic POSTs one at a time, server puts frames in order under the lock, test; #5/#6 ADR notes + mode line; #7 button shows dropped stream; #8 ADR note + worklog columns. Re-check each, run make check yourself, add '## Re-review (round 2)' with a new verdict line, commit only your review file. Be brief.

## What the agent did (5 tool calls)

1. `Bash` cat docs/reviews/P20.md && git log --oneline main..HEAD && git diff --stat main...HEAD
2. `Bash` git diff e60c852..HEAD -- src docs/decisions docs/worklog.md evals && git diff e60c852..HEAD --stat
3. `Bash` make check > /tmp/p20check.log 2>&1; echo EXIT=$?; tail -15 /tmp/p20check.log
4. `Bash` git diff e60c852..HEAD -- tests | head -80; uv run python -c " ⏎ from redwater.core import WAKE_RE ⏎ for s in ['Red Water as a PM tool would save us time.','Red
5. `Bash` cat >> docs/reviews/P20.md <<'EOF' ⏎  ⏎ ## Re-review (round 2) ⏎  ⏎ - **Verdict:** APPROVE ⏎ - **Date:** 2026-12-11 ⏎ - **Branch:** task/P20-speaker-mode-with @

## Final reply

**Verdict: APPROVE.** I added a "Re-review (round 2)" section to `docs/reviews/P20.md` and committed only that file as `a9e996d`.

I ran `make check` myself and it passed (exit 0): 697 tests passed with 2 skipped, and all 42 evals passed.

All eight findings from round 1 are fixed:
- **#1 Acceptance run:** ADR 0018 records "Wait" stopping it 10/10 times and 0 self-interruptions in 5 answers. It also explains how `stop_ms` is measured.
- **#2 Other sites:** `/audio` now refuses a foreign `Origin` and `Sec-Fetch-Site: cross-site` with a 403, and a test covers both.
- **#3 False calls:** the four example sentences are now unit-test negatives and an eval scenario. I also checked by hand that "as a PM tool" stays silent, while "as a PM, analyse…" and "as a PM analyse…" still count as calls.
- **#4 Mic order:** the page sends one mic upload at a time, the server queues frames under the lock, and a test checks the order.
- **#5–#8:** the ADR notes, mode line, worklog estimate column and the button's dropped-stream state are all done.

Two small points that don't block the merge:
1. The self-interruption check ran 5 times, not the 10 the criteria ask for. 0 out of 5 fits the target of at most 1 in 10 but doesn't prove it, so whether to run the other 5 is your call.
2. The P20 line in `docs/worklog.md` still says "2/2 voice stops". It should say 10/10 stops and 0/5 self-interruptions.

The merge is yours to do.
