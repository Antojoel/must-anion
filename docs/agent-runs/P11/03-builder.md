# P11 · run 03 · builder

- **When:** 2026-12-10 16:17 IST
- **Model:** claude-sonnet-5-5
- **Where:** `task/P11-speech-filter-polish`
- **Duration:** 185s · **Turns:** 11 · **Cost:** $0.40
- **Outcome:** ok (exit 0)
- **Full trace:** [03-builder.jsonl](03-builder.jsonl)

## Prompt

> Address the reviewer's findings in docs/reviews/P11.md (read it in your worktree). Blocking: 'I'll note/remind/mark/follow up/update' sentences that only introduce content ('I'll note one risk: ...', 'I'll remind everyone that ...', 'I'll mark this as high risk because ...') must be kept, not filtered; add them as must-keep tests. Also: when nothing is left and the request did not ask for a task, use a neutral reply instead of 'I can't create that right now'; recognise 'jot down that' and 'remember that' as note requests; if the model already ends with 'Shall I go ahead?' remove it from the model text (core adds it). Keep invariant 3. make check must pass; commit; then run scripts/task.py review P11.

## What the agent did (10 tool calls)

1. `Bash` git branch --show-current; git log --oneline | head -8; git status --short; cat docs/reviews/P11.md; cat docs/handoff.md; grep -n "P11" docs/tasks.md; git diff 
2. `Bash` cat src/redwater/speech_guard.py src/redwater/gemini_llm.py src/redwater/personas.py
3. `Bash` cat tests/test_speech_guard.py tests/test_gemini_llm.py; tail -5 docs/worklog.md
4. `Bash` python3 - <<'EOF' ⏎ from pathlib import Path ⏎  ⏎ def sub(path, old, new): ⏎     p = Path(path); s = p.read_text() ⏎     assert s.count(old) == 1, (path, old) ⏎
5. `Bash` python3 - <<'EOF' ⏎ from pathlib import Path ⏎ p = Path("src/redwater/speech_guard.py"); s = p.read_text() ⏎ old = 'r"(?!(?:in|on|for|as|to)\\b)' ⏎ assert s.cou
6. `Bash` cat >> docs/worklog.md <<'EOF' ⏎ | 2026-12-10 | P11 fixes after review (CHANGES) | builder | ~15m | 0.5 day | 'I'll note/remind/mark/follow up/update' introduct
7. `Bash` git show main:docs/tasks.md | grep -n "P11"; git log main --oneline | head -5; scripts/task.py list
8. `Bash` git diff --stat $(git merge-base main HEAD) main -- src tests evals docs/handoff.md; git merge-tree --write-tree main HEAD | head
9. `Bash` d=$(mktemp -d) && git archive a9b5f49c4aa0b84cf5c67b9e7397eb282bcc2ac6 | tar -x -C "$d" && cd "$d" && make check 2>&1 | tail -30; echo "$d"
10. `Bash` python3 - <<'EOF' ⏎ from pathlib import Path ⏎ p = Path("tests/test_gemini_llm.py"); s = p.read_text() ⏎ exact = '    assert tts.spoken == ["I can create a task

## Final reply

I've fixed all four review findings, and P11 is ready for re-review. `make check` passes on the branch (334 tests passed, 2 live tests skipped, 18 evals) and on a trial merge with current `main` (376 passed, 2 skipped, 22 evals).

**What changed**
- **Blocking finding:** your three example sentences, and "I'll follow up on that question: …", are now kept. They're must-keep tests, both for the filter alone and for the full reply.
- **Still filtered:** "I'll note that.", "I'll remind you tomorrow." and "I'll update the plan: …". A real claim or second promise later in a kept sentence is also still caught.
- **Neutral fallback:** if nothing is left and no task was asked for, it now says "Sorry, I don't have an answer to that."
- **Note requests:** "jot down that" and "remember that" are recognised.
- **Approval question:** the model's own "Shall I go ahead?" or "Should I proceed?" is removed when there's a proposal, so it's asked once.
- **Invariant 3:** tests confirm the tool still runs only after Approve.

**Files:** `speech_guard.py`, `gemini_llm.py`, their two test files and `docs/worklog.md`.

**Task status:** `scripts/task.py review P11` refused because the board on `main` already shows P11 as `review`, so I left it as is.

**For the reviewer**
- **New exemption:** `_INTRO_RE` in `speech_guard.py` is deliberately narrow, so some harmless phrasings will still be dropped. For a question, you'd then hear the neutral reply.
- **Note requests:** "I'll note that Bob owns the budget." is now spoken as written rather than replaced with "That's in the meeting transcript."
- **Changes on `main`:** its `core.py` no longer says "(action #1)" aloud, which would have failed six of this task's tests at merge. The second commit makes them accept both wordings.

**Follow-ups**
- "I'll remember that." is not filtered.
- A model's "Shall I go ahead?" with no proposal behind it is still spoken, though nothing can run from it.
- The earlier known gaps remain, such as "The room is booked." and "Let me add that."
- The ADR for the new filter rules and the live test (`REDWATER_LIVE=1`) are still to do before merging.
