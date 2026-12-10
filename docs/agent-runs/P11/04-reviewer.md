# P11 · run 04 · reviewer

- **When:** 2026-12-10 16:20 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P11-speech-filter-polish`
- **Duration:** 78s · **Turns:** 11 · **Cost:** $0.36
- **Outcome:** ok (exit 0)
- **Full trace:** [04-reviewer.jsonl](04-reviewer.jsonl)

## Prompt

> Re-review task P11 on branch task/P11-speech-filter-polish. The builder addressed your findings in docs/reviews/P11.md (hand-off: docs/agent-runs/P11/03-builder.md on main). Re-run your blocking repro ('I'll note one risk: ...' etc. must be kept), check the rest, run make check yourself, add a '## Re-review' section with a new verdict line, commit only your review file. Note: main has moved on (P2 merged, touching gemini_llm.py retry); flag any merge conflict risk.

## What the agent did (10 tool calls)

1. `Bash` cd /Users/user/personal/must-anion-wt/P11; cat docs/reviews/P11.md; git log --oneline main..HEAD; git diff main...HEAD --stat; grep -n "P11" docs/tasks.md
2. `Bash` cd /Users/user/personal/must-anion-wt/P11; git show 42ff19b 7644007 --stat; git diff 8bc1879 HEAD -- src/ ; git show main:docs/agent-runs/P11/03-builder.md | ta
3. `Bash` cd /Users/user/personal/must-anion-wt/P11; cat > /tmp/p11rr.py <<'EOF' ⏎ from redwater.gemini_llm import _parse ⏎ from redwater.personas import PERSONAS ⏎ impor
4. `Bash` cd /Users/user/personal/must-anion-wt/P11; make check 2>&1 | tail -15; git status --short
5. `Bash` cd /Users/user/personal/must-anion-wt/P11; grep -n "json\|\"say\"\|properties" src/redwater/gemini_llm.py | head -20; sed -i '' 's/^pm = .*/from redwater.person
6. `Bash` cd /Users/user/personal/must-anion-wt/P11; sed -n 50,70p src/redwater/gemini_llm.py; sed -n 172,200p src/redwater/gemini_llm.py
7. `Bash` cd /Users/user/personal/must-anion-wt/P11; sed -i '' 's/{"say": said/{"spoken": said/' /tmp/p11rr.py; uv run python /tmp/p11rr.py
8. `Bash` cd /Users/user/personal/must-anion-wt/P11; grep -n "note one risk\|remind everyone that\|high risk because\|follow up on that question\|NO_ANSWER\|jot down\|go 
9. `Bash` cd /Users/user/personal/must-anion-wt/P11; d=$(mktemp -d); git archive 8e0b5b241abbf988f9b7e06723d5e1429e302ae8 | tar -x -C "$d"; cd "$d" && make check 2>&1 | g
10. `Bash` cd /Users/user/personal/must-anion-wt/P11; cat >> docs/reviews/P11.md <<'EOF' ⏎  ⏎ ## Re-review ⏎  ⏎ - **Reviewer:** reviewer agent (claude-opus-5-5) ⏎ - **Date

## Final reply

**Verdict: APPROVE.** I added a `## Re-review` section to `docs/reviews/P11.md` and committed only that file (`f156b9c`).

- **Blocking issue fixed:** I re-ran my four sentences (PM, question not asking for a task), and all four are now spoken as the model said them:
  - "I'll note one risk: there is no test buffer."
  - "I'll remind everyone that Friday is tight."
  - "I'll mark this as high risk because testing is not done."
  - "I'll follow up on that question: the answer is no."
- **Real claims are still filtered:**
  - "I'll note that." gets the neutral fallback.
  - "I'll note one risk: I've created a task for it." and "… and I'll send the invite." are dropped.
  - "I've updated the board." is dropped.

  All four sentences now have must-keep tests, both in the filter tests and end to end.
- **Other three findings fixed:**
  - If nothing is left and no task was asked for, it now says "Sorry, I don't have an answer to that."
  - "jot down that" and "remember that" count as note requests.
  - The model's own "Shall I go ahead?" / "Should I proceed?" is removed when there's a proposal, so the question is asked once.
- **`make check`:** I ran it myself and it passed: 334 tests passed, 2 live tests skipped, 18 evals passed.
- **Merge risk with `main` is low:** `git merge-tree` reports no conflicts. On the merged code, `make check` also passed (376 passed, 2 skipped, 22 evals). P2 changed the retry code in `gemini_llm.py`, and P11 only changed the reply filtering that runs after it, so they don't overlap.
- **Invariants:** the change can't break any of the three. The new rule only decides what text is spoken and never creates an action, and nothing runs without Approve. The invariant tests pass on the branch and on the merged code.
- **Non-blocking notes:**
  - The new exception pattern in `speech_guard.py` (`_INTRO_RE`) is hard to read and risky to change. Its purpose should go in the follow-up ADR.
  - The approval tests accept the spoken proposal with or without "(action #1)". After merging, they should require `main`'s shorter form only.
  - Before you merge, please run the live test (`REDWATER_LIVE=1`) with the new prompt wording, and write the ADR for the new filter rules.
