# P5 · run 05 · builder

- **When:** 2026-12-10 13:32 IST
- **Model:** claude-sonnet-5-5
- **Where:** `task/P5-gemini-personas`
- **Duration:** 98s · **Turns:** 7 · **Cost:** $0.29
- **Outcome:** ok (exit 0)
- **Full trace:** [05-builder.jsonl](05-builder.jsonl)

## Prompt

> You are the builder for task P5. The reviewer's Re-review in docs/reviews/P5.md is CHANGES. Fix it: (1) keep the model's answer but remove only sentences that claim an action is done (applied to EVERY reply, with or without a proposal -- this also closes your follow-up 4), then append the code-written proposal sentence when there is a proposal; (2) only accept a create_task proposal when the request asks for one (task / action item / follow up / remind / to-do), otherwise drop the proposal and keep the answer. Add offline tests: PM keeps its recommendation, false completion claims are removed with and without a proposal, unrequested proposals are dropped. Make the live PM test assert the reply is more than the proposal sentence. Run make check, commit, and reply with your hand-off. Do not run scripts/task.py review again.

## What the agent did (6 tool calls)

1. `Bash` git branch --show-current && git status --short && git log --oneline -6 && cat docs/reviews/P5.md docs/handoff.md && grep -n "P5" docs/tasks.md docs/worklog.md 
2. `Bash` cat src/redwater/gemini_llm.py src/redwater/personas.py src/redwater/interfaces.py src/redwater/core.py; cat tests/test_gemini_llm.py tests/test_gemini_live.py;
3. `Bash` cat > src/redwater/speech_guard.py <<'EOF' ⏎ """Code-level checks on what Red Water says and proposes, so invariant 3 does not rest on a prompt. ⏎  ⏎ The model 
4. `Bash` uv run python -c ' ⏎ from redwater.speech_guard import claims_completion as c ⏎ for s in ["I have successfully created the task.","I\x27ve also gone and added i
5. `Bash` python3 - <<'EOF' ⏎ def sub(path, old, new): ⏎     s = open(path).read() ⏎     assert s.count(old) == 1, (path, old) ⏎     open(path, "w").write(s.replace(old, 
6. `Bash` git commit -q -m "P5: filter completion claims per sentence; propose tasks only when asked for ⏎  ⏎ Keeps the model's answer, drops sentences claiming an action

## Final reply

Both P5 re-review fixes are in and committed as `25c75bb`. `make check` passes: lint and format clean, 169 tests passed with 2 live tests skipped, 18 evals passed. I didn't run the live test, and I didn't run `scripts/task.py review`.

**What changed**
- **Answers are kept:** on every reply, with or without a proposal, only the sentences claiming an action is done are removed. The code-written "I can create a task: …" sentence is then added if there's a proposal.
- **Nothing left to say:** if every sentence was a false claim and there's no proposal, Red Water says "I can't create that right now."
- **Unrequested proposals:** `create_task` is accepted only if the request mentions a task, action item, follow up, remind or to-do. Plain "what are we going to do?" doesn't count.

**Files**
- `src/redwater/speech_guard.py` (new) and `src/redwater/gemini_llm.py`
- `tests/test_speech_guard.py` (new), `tests/test_gemini_llm.py` and `tests/test_gemini_live.py`
- `docs/worklog.md`: I extended the existing P5 line rather than adding a second one.

**Tests:** the offline tests cover all three cases you listed. The live PM test now requires an answer besides any proposal sentence, and no action. Please run it with `REDWATER_LIVE=1 uv run pytest tests/test_gemini_live.py`.

**For the reviewer**
- **The filter is pattern matching, so it can miss claims.** These still get through:
  - promises ("I'll add that now", "I will remind you")
  - "We've added it to the board"
  - statements of state ("Your task is in the list", "The room is booked")

  I left the last two kinds partly because they can be honest recall of the meeting. Decide whether promises should count too.
- **It can also remove too much.** A sentence that mixes advice with a claim ("I recommend Monday, and I've added a task") is dropped whole.
- **Possible repetition:** the model's own "I can add that." is now kept, so it can be followed by "I can create a task: …".
- **Dropped proposals:** if the model's answer offers a task that was then dropped, nothing is pending to approve.
- **Narrow request wording:** "track this" or a follow-on "yes, do that" won't produce a proposal. "Track" is in the system prompt and the reviewer's suggested list, but not in yours.

**Follow-ups**
1. Enforce each persona's sentence limit in code (reviewer finding 3, round 1).
2. Add an ADR for these two code-level guards. That's for the lead or planner.
3. Align the system prompt's task wording ("create, add or track") with the new request check.
4. `core.py` reads "(action #N)" aloud, and its synchronous model call can speak over people. The reviewer noted both for P6/P8.

My earlier follow-up about claims with no proposal is now fixed, apart from the misses listed above.
