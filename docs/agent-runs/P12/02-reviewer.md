# P12 · run 02 · reviewer

- **When:** 2026-12-10 16:30 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P12-from-the-lead`
- **Duration:** 78s · **Turns:** 9 · **Cost:** $0.38
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Re-review task P12. The lead addressed your findings in the latest commit on the branch. Re-run your probes (false calls, filler approvals, window after other replies, addressed name-at-end), run make check yourself, add a '## Re-review' section with a new verdict line, commit only your review file.

## What the agent did (8 tool calls)

1. `Bash` git log --oneline main..HEAD && cat docs/reviews/P12.md && grep -n "P12" docs/tasks.md && git show --stat HEAD
2. `Bash` git diff fa38886 HEAD -- src docs
3. `Bash` grep -n "_asked_at_ms\|_done_at_ms\|def _on_heard\|_voice_decision(" src/redwater/core.py && sed -n 225,265p src/redwater/core.py
4. `Bash` (make check 2>&1 | tail -15) 
5. `Bash` cat > /tmp/p12probe.py <<'EOF' ⏎ from redwater.core import strip_wake, voice_decision ⏎ neg = ["What do you think of Red Water?","Should we demo Red Water?","Ar
6. `Bash` grep -n "_STARTS_WITH_REQUEST = \|_STARTS_WITH_REQUEST=" -A6 src/redwater/core.py; sed -n 328,350p src/redwater/core.py; git diff fa38886 HEAD -- tests | head -
7. `Bash` sed -n 278,290p src/redwater/core.py; grep -n "REQUEST_WORDS =" -A4 src/redwater/core.py; cat > /tmp/p12app.py <<'EOF' ⏎ import sys; sys.path.insert(0,"tests") 
8. `Bash` cat >> docs/reviews/P12.md <<'EOF' ⏎  ⏎ ## Re-review ⏎  ⏎ - **Branch:** task/P12-from-the-lead @ d5f3398 ⏎ - **make check:** passed (I ran it myself): lint ✅, f

## Final reply

**Verdict: APPROVE.** The re-review is in `docs/reviews/P12.md`, committed as `a65ecd3` (only that file).

I ran `make check` myself and it passed: lint and format clean, 415 tests passed with 2 skipped, and 30 evals passed.

**Your four probes:**
- **False calls:** fixed. All 12 phrases I flagged last round, like "think of / demo / using / Who built Red Water?", no longer count as calls. Your own cases still work: "Should we ship on Friday Redwater?" and "Do we have an agenda Red Water?".
- **Filler approvals:** fixed. "Okay.", "Yeah.", "Sure.", "Okay thanks.", "No." and "Nope." said within the 20-second window no longer approve or reject. I checked the "Okay thanks." case through the app.
- **Window after other replies:** fixed. Once Red Water says anything else, the window closes. Proposal, then "Red Water, what time is it?", then "Go ahead." leaves the action pending.
- **Name at the end:** fixed. "Go ahead, Red Water.", "Yes, Red Water." and "Okay Red Water." approve, and "No, Red Water." rejects.

**Four smaller issues, none blocking:**
1. **Some questions about Red Water still make it speak.** Examples: "Did you see Red Water?", "Should we rename Red Water?", "Can we trust Red Water?", "Why not Red Water?". The fix works from a list of words that rule out a call, so verbs not on the list get through. ADR 0011 now admits this risk and the reply is speech only, so I accepted it. Adding those verbs to the list would close these cases.
2. **"Yeah, Red Water." approves a pending action at any time.** Having the name anywhere in the sentence means the 20-second window doesn't apply. So that phrase said as an answer to a colleague would approve it.
3. **A bare "Don't." inside the window rejects the action and Red Water says "Okay, I won't."** Rejecting by accident is safe, but nobody asked it to speak.
4. **The new negative cases are tests, not evals.** That's allowed by the rules, but they won't show up in the eval reports.

The human lead merges.
