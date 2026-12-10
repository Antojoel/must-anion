# P5 · run 02 · reviewer

- **When:** 2026-12-10 13:28 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P5-gemini-personas`
- **Duration:** 58s · **Turns:** 8 · **Cost:** $0.33
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Review task P5 (Gemini adapter + persona router) on branch task/P5-gemini-personas against main. Acceptance criteria: git show main:docs/tasks.md (section P5). The lead ran the live test against real Gemini (gemini-3.5-flash-lite) and it passed with these outputs: Secretary 1890 ms: text='I have noted that down and set up a task to book the room.', action=create_task('Book the room'). PM 2879 ms: a 4-sentence recommendation to hold a Friday release. Judge these outputs against the three invariants and the personas' spoken-length rules too. Follow your checklist, run make check yourself, write docs/reviews/P5.md and commit only that file.

## What the agent did (7 tool calls)

1. `Bash` git log --oneline main..HEAD && git diff --stat main...HEAD && git show main:docs/tasks.md | sed -n '/P5/,/^## /p' | head -80
2. `Bash` git diff main...HEAD -- src docs && cat docs/reviews/README.md && ls docs/reviews
3. `Bash` make check 2>&1 | tail -25
4. `Bash` cat tests/test_gemini_live.py && sed -n 1,214p tests/test_gemini_llm.py && cat tests/test_personas.py && grep -n "action\|reply\.\|Reply" src/redwater/core.py |
5. `Bash` sed -n 140,170p src/redwater/core.py && git status --short
6. `Write` docs/reviews/P5.md
7. `Bash` git add docs/reviews/P5.md && git commit -q -m "review P5: CHANGES" -- docs/reviews/P5.md && git log --oneline -1 && git status --short

## Final reply

My verdict on P5 is **CHANGES**. The review is in `docs/reviews/P5.md`, committed on `task/P5-gemini-personas` as `9cf7a45` (only that file).

I ran `make check` myself and it passed: lint, format, tests (112 passed, 2 skipped because they are live tests) and evals (18 passed).

The code meets every acceptance criterion as written. The router always picks the same persona for the same request and is well tested, structured output works, errors and timeouts become a spoken fallback, latency is recorded per call, and models come from `.env`. The problem is in your live run:

1. **Blocking — the spoken reply says the action is already done.** The Secretary's reply was *"I have noted that down and set up a task to book the room."* The app then adds "Shall I go ahead?", so the meeting hears a task described as created before anyone approved it. The tool doesn't run without approval, but people may skip approving or reject it and still think the task exists. That breaks "asks before acting" in practice. The system prompt says "never say it is done", and the model ignored it on the first live try. Suggested fix: when the model proposes a task, the code writes the sentence itself (e.g. "I can create a task: Book the room.") instead of using the model's words.
2. **Blocking — the test meant to protect this passes on the bad behaviour.** In `test_invariant_proposed_action_runs_only_after_approval`, the fake model says "Done, task created." and the test still passes, because it only checks that the tool didn't run. It should also check what is spoken before approval. The live test should check the same for the Secretary case.
3. **Minor — spoken length depends only on the prompt.** Both live outputs kept to the rules: Secretary used 1 sentence (limit 1–2), and PM used 4 (limit 6) and ended with a clear recommendation. Nothing in the code enforces the limits, though. Cutting the reply to a persona's sentence limit is optional and could be a follow-up task.
4. **Minor — the worklog line says the live test was not run.** It should now say it was run and passed.

Against the other two invariants:
- **Speaks only when called:** a test shows the model isn't even called unless Red Water is addressed.
- **Stops when interrupted:** not affected by this change.

Two things in the existing core code are outside P5 but worth separate tasks:
- It reads "(action #N)" aloud.
- It waits for the model before doing anything else (up to 15 s), so it can start talking over people who began speaking during that wait.

After the fixes, a re-review is needed before you merge.
