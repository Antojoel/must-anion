# P13 · run 02 · reviewer

- **When:** 2026-12-10 22:08 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P13-voice-wake-polish`
- **Duration:** 94s · **Turns:** 8 · **Cost:** $0.36
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Review task P13 on its branch against main, against its row and acceptance
> criteria in docs/tasks.md and the hand-off in docs/agent-runs/P13/ on main. This is an
> unattended overnight run: the lead will read your verdict in the morning. Follow your checklist,
> run make check yourself, write docs/reviews/P13.md and commit only that file.

## What the agent did (7 tool calls)

1. `Bash` cd /Users/user/personal/must-anion-wt/P13; grep -n "P13" docs/tasks.md; git show main:docs/tasks.md | grep -n -A30 "### P13" | head -60; git log --oneline main.
2. `Bash` cd /Users/user/personal/must-anion-wt/P13; git show main:docs/agent-runs/P13/01-builder.md | tail -60; git diff main...HEAD -- src docs
3. `Bash` cd /Users/user/personal/must-anion-wt/P13; git status --short; make check > /tmp/p13-check.txt 2>&1; echo EXIT=$?; tail -15 /tmp/p13-check.txt
4. `Bash` cd /Users/user/personal/must-anion-wt/P13; cat tests/test_wake_polish.py; grep -n "def voice_decision" -A40 src/redwater/core.py | head -60; cat docs/reviews/RE
5. `Bash` cd /Users/user/personal/must-anion-wt/P13; uv run python -I -c " ⏎ import sys; sys.path.insert(0,'src') ⏎ from redwater.app import App ⏎ from redwater.core impo
6. `Write` docs/reviews/P13.md
7. `Bash` cd /Users/user/personal/must-anion-wt/P13; git add docs/reviews/P13.md && git commit -q -m "review P13: CHANGES" -- docs/reviews/P13.md && git log --oneline -1 

## Final reply

I'm sending P13 back for changes. The review is in `docs/reviews/P13.md`, committed on `task/P13-voice-wake-polish` as `31b5c97`.

I ran `make check` myself and it passed: lint and format OK, 612 tests passed (2 skipped), 39 evals passed. Every item in the task row is built and tested, it stays in scope, and ADR 0016 and the worklog line are there.

**What blocks the merge:** after someone says just "Red Water.", the next utterance goes to Red Water however much later it comes. I checked this: after "Red Water." and 10 minutes of silence, "We ship on Friday." was sent to the model and answered aloud. The button works the same way, but pressing it is deliberate, and saying the name often isn't, for example when answering "What's the product called?". That weakens "speaks only when called", and no test covers it. The builder raised this as open question 1.

**Fix I asked for:** let the bare name arm Red Water only for a short time, about 10 seconds as the builder suggested. The button stays as it is. It also needs a test and an eval showing nothing happens after the time runs out, the web page to stop showing "listening" then, and ADR 0016 to match.

**Accepted, but you should confirm:**
- **Silent rejects:** every reject not addressed to Red Water is now silent, not only "Don't." (builder question 2). It still shows on screen and never acts, so I think it's safe.
- **Misheard "add":** "Red Water had a task for Bob yesterday" now counts as a request. The ADR records this, and nothing runs without approval.

After the fix, it needs a re-review before you can merge.
