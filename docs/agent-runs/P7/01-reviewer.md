# P7 · run 01 · reviewer

- **When:** 2026-12-10 19:00 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P7-meeting-summary-decisions`
- **Duration:** 85s · **Turns:** 9 · **Cost:** $0.42
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task P7 (meeting summary) on branch task/P7-meeting-summary-decisions against main. Check the three invariants with the summary: it speaks only when called (voice with the name, Summary button, /m, key M; talking about a summary is not a call); barge-in stops it and talking while it thinks drops it; it never proposes or runs an action. Check action items come only from the approval log (never invented), the page renders the summary as text not HTML, and the summary file path. Run make check yourself. Write docs/reviews/P7.md, commit only that file.

## What the agent did (8 tool calls)

1. `Bash` git log --oneline main..HEAD && git diff main...HEAD --stat && grep -n "P7" docs/tasks.md && cat docs/reviews/README.md
2. `Bash` git diff main...HEAD -- src docs evals tests/test_app.py
3. `Bash` make check 2>&1 | tail -25
4. `Bash` cat tests/test_summary.py && sed -n 295,340p src/redwater/core.py && grep -n "def el\b\|function el\|const el" -A4 src/redwater/web/index.html | head; grep -n "
5. `Bash` grep -n "owner\|assignee" -r src/redwater/tools.py src/redwater/llm*.py src/redwater/*.py | head -20; git check-ignore -v reports/sessions/x-summary.md; uv run 
6. `Bash` grep -n "args\|title" src/redwater/tools.py | head -20; grep -rn '"args"\|create_task' src/redwater/llm*.py src/redwater/personas.py 2>/dev/null | head
7. `Write` docs/reviews/P7.md
8. `Bash` git add docs/reviews/P7.md && git commit -q -m "review P7: CHANGES" -- docs/reviews/P7.md && git log --oneline -1 && git status --short

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/P7.md`, committed on `task/P7-meeting-summary-decisions` as `3f317f6 review P7: CHANGES`.

I ran `make check` myself and it passed: lint and format pass, 532 tests passed (2 skipped), 32 evals passed.

**What holds:**
- **Speaks only when called:** the summary words count only after the name ("Red Water, …") or the button. Saying "I'll send the summary after the meeting" gets no reply. The Summary button, `/m`, the web command and key M all trigger the same summary.
- **Stops when interrupted:** someone talking stops the spoken summary, and talking while it thinks drops it.
- **Asks before acting:** the summary never proposes or runs an action. The test model tries to slip in a task and nothing gets created.
- **Action items** come only from the approval log. The model's text is used only for the decisions and open questions. If nothing has been said yet, the model isn't called and nothing is made up.
- **The page** shows the summary as plain text, not HTML.
- **The file** is `reports/sessions/<id>-summary.md`, next to the session log, and `reports/` is gitignored.

**Findings:**
1. **Bug (the reason for CHANGES):** any request to Red Water that contains a summary word is treated as a summary request. "summary", "recap", "wrap up" or "minutes" anywhere in it is enough. I checked that "Red Water, add a task for Bob to send the meeting summary." gives a summary and no task to approve. No invariant breaks, since nothing runs, but the real request is silently lost. Suggested fix: only treat it as a summary when the request starts with the summary wording, or let "add/create a task" win first. Add a test for it.
2. **Owners never appear in the action items in real use.** The code reads an "owner" or "assignee" field, but the task tool only ever gets a title. The only test sets the owner by hand. Not blocking; it needs a note or a follow-up task.
3. **Missing test:** nothing covers pressing the button and then saying "summarise please". The builder changed the old button test to use a different phrase. Not blocking.

One thing I didn't check: whether pressing M while typing in the text box starts a summary. I assumed the existing key handling ignores typing, as it should for A/R/U.
