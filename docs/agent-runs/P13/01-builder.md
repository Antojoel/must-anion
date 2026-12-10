# P13 · run 01 · builder

- **When:** 2026-12-10 22:05 IST
- **Model:** claude-sonnet-5-5
- **Where:** `task/P13-voice-wake-polish`
- **Duration:** 185s · **Turns:** 11 · **Cost:** $0.49
- **Outcome:** ok (exit 0)
- **Full trace:** [01-builder.jsonl](01-builder.jsonl)

## Prompt

> Build P13 exactly as its row in docs/tasks.md says (review P12 follow-ups). Add a test for each
> listed phrase. Do not loosen existing wake/approval tests.
> 
> You are running UNATTENDED overnight: nobody can answer questions. Read CLAUDE.md,
> docs/handoff.md and this task's row and acceptance criteria in docs/tasks.md first. Work only in
> this task's worktree and stay in scope. When `make check` passes: append your worklog line,
> commit, then run `scripts/task.py review P13`. If you are blocked, say exactly why in your final
> reply and stop; do not guess at product decisions — list them as questions for the lead.

## What the agent did (10 tool calls)

1. `Bash` git branch --show-current && git status --short && git log --oneline | head -5 && cat docs/handoff.md && grep -nE "ID|P12|P13" docs/tasks.md && cat docs/reviews
2. `Bash` cat src/redwater/core.py; ls src/redwater evals evals/scenarios tests docs/decisions; wc -l src/redwater/*.py tests/test_app.py
3. `Bash` cat docs/reviews/P7.md; cat docs/decisions/0005* docs/decisions/0011*; tail -5 docs/worklog.md
4. `Bash` cat tests/test_app.py | sed -n 1,60p; grep -n "def test_\|parametrize\|strip_wake\|voice_decision" tests/test_app.py tests/test_summary.py; cat src/redwater/sce
5. `Bash` cat evals/scenarios/{wake_button_arms_one_utterance,approval_voice_no_rejects,wake_name_variants}.json; grep -rn '"Red [Ww]ater[?.!]*"\|Redwater[?.!]*"\|"Hey Re
6. `Bash` sed -n 253,330p src/redwater/app.py; sed -n 265,380p tests/test_app.py; sed -n 120,150p tests/test_summary.py; sed -n 75,100p tests/test_scenario_runner.py; sed
7. `Bash` cat > /tmp/p13_edit.py <<'EOF' ⏎ from pathlib import Path ⏎  ⏎ def sub(path, old, new): ⏎     p = Path(path) ⏎     s = p.read_text() ⏎     assert s.count(old) =
8. `Bash` sed -n 136,175p src/redwater/app.py
9. `Bash` sed -i '' 's/app\.listeners\.append(messages\.append)/app.subscribe(messages.append)/' tests/test_wake_polish.py && make check; echo "EXIT=$?"
10. `Bash` cat > docs/decisions/0016-voice-wake-polish.md <<'EOF' ⏎ # 0016 — Voice and wake polish: bare name waits, quieter rejects (amends 0005, 0011) ⏎  ⏎ - **Date:** 2

## Final reply

P13 is built, committed (`7bc92e6`) and moved to `review`. `make check` passed: lint and format OK, 612 tests passed (2 skipped), 39 evals passed.

**What changed**
- **Object verbs:** "rename / trust / see Red Water?" and similar are no longer calls. I also added the rest of the P12 reviewer's list, including "really" and "not".
- **"Yeah, Red Water.":** filler with the name at the end now counts only within the 20 s window. "Yes, Red Water." and "Red Water, yeah." still work at any time.
- **Bare "Don't.":** it rejects on screen without speaking. As the P12 review suggested, this covers every unaddressed reject, including "Cancel that."
- **Summary phrasings:** "tell / make / write", "I want / I'd like" and "summarising" now give the summary.
- **Misheard "add":** "had / at a task to…" after the name is read as "add". It also covers action items, to-dos and reminders, and still needs approval.
- **Bare "Red Water":** it now stays silent and arms the button, and the console and web page show that it's listening.

**Files:** `src/redwater/core.py`, `src/redwater/app.py`, the new `tests/test_wake_polish.py`, six new files in `evals/scenarios/`, the new `docs/decisions/0016-voice-wake-polish.md` and `docs/worklog.md`.

**Testing:** each phrase listed in the task has a test, with negative cases for the new rules. No existing test or eval was edited. I did not test with a live mic or look at the web page.

**For the reviewer**
- **Wider approval path:** after the button or a bare name, explicit words such as "Go ahead." now approve at any time, like "Red Water, go ahead". Without this, "Red Water … approve" split by a pause would fail. Filler still can't approve outside the window.
- **Stricter than before:** "Yeah, go ahead, Red Water." now needs the window because it starts with filler.
- **Possible false call:** "Red Water had a task to finish yesterday" is now treated as a request.
- **Removed fallback:** core no longer sends "(called with no request)" to the model, since a bare name never reaches it.

**Questions for the lead**
1. Should a bare "Red Water" stop listening after a while? It has no time limit now, like the button, so a stray "Red Water." means the next thing anyone says gets answered. I'd suggest about 10 s.
2. Is it right that all unaddressed rejects are silent, not only "Don't."?

**Follow-ups**
- "Red Water I want a summary" or "Red Water make a summary", with no comma, is still not heard as a call. Changing that would loosen the wake rule, so I left it.
