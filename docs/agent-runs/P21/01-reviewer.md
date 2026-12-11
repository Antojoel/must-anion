# P21 · run 01 · reviewer

- **When:** 2026-12-11 11:47 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P21-wake-verb-forms`
- **Duration:** 71s · **Turns:** 7 · **Cost:** $0.19
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review P21 (wake: analyse verb forms after the name, src/redwater/core.py) against its criteria in docs/tasks.md. Probe for new false calls (talk ABOUT Red Water with analyse-like words). Run make check. Be brief. Write docs/reviews/P21.md with a verdict line; commit only that file.

## What the agent did (6 tool calls)

1. `Bash` cd /Users/user/personal/must-anion-wt/P21; grep -n "P21" docs/tasks.md; git log --oneline main..HEAD; git diff main...HEAD --stat; git diff main...HEAD -- src t
2. `Bash` cd /Users/user/personal/must-anion-wt/P21; sed -n 95,150p src/redwater/core.py; sed -n 105,125p docs/tasks.md
3. `Bash` cd /Users/user/personal/must-anion-wt/P21; make check > /tmp/p21check.log 2>&1; echo EXIT=$?; tail -15 /tmp/p21check.log
4. `Bash` cd /Users/user/personal/must-anion-wt/P21; uv run python -c " ⏎ from redwater.core import strip_wake ⏎ for t in ['Red Water analyses are due Friday.','Red Water
5. `Write` docs/reviews/P21.md
6. `Bash` cd /Users/user/personal/must-anion-wt/P21; ls tests | grep -i -E "wake|core"; git add docs/reviews/P21.md && git commit -q -m "review P21: CHANGES" -- docs/revi

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/P21.md`, committed as `518a39d` on `task/P21-wake-verb-forms`.

- **`make check`:** I ran it myself and it passed (exit 0). Lint and format passed, 704 tests passed with 2 skipped, and all 42 evals passed.
- **What works:** the change is small and stays in scope. All the examples in the acceptance criteria behave correctly. "analysis", "analyst", "analyzed" and "analyzer" after the name stay silent.
- **Why CHANGES:** the task says there must be no new false calls, and my probe found some. These sentences now wake Red Water:
  1. **Plural noun "analyses":** "Red Water analyses are due Friday." and "Red Water analyses show churn is up." are talk about Red Water, but they now count as calls. This breaks "speaks only when called". The suggested fix is to block a plural verb right after "analyses" (are, show, look, …), and add both sentences to the unit test and the eval.
  2. **"analysing" used as an adjective:** "Red Water analysing tool is slow." also wakes it. The suggested fix is a short list of words that can't follow it, plus one eval line.
- **Notes, no fix required:**
  - "Red Water analyzes meetings for us" also wakes it. The task's own criteria cause this, so I accepted it, but it should be written down as a known limit.
  - The new tests sit in `tests/test_browser_audio.py`. They belong in `tests/test_wake_polish.py`.

After the builder fixes these, I need to re-review before you can merge.
