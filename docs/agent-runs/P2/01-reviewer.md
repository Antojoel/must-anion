# P2 · run 01 · reviewer

- **When:** 2026-12-10 16:13 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P2-wake-logic-name`
- **Duration:** 109s · **Turns:** 11 · **Cost:** $0.63
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task P2 on branch task/P2-wake-logic-name against main. It delivers P2 + P4 + P6 together (the live app), see the three rows on main's docs/tasks.md, ADR 0009 on the branch, and the commit message. Check hardest: the three invariants end to end through src/redwater/app.py (threading: one core thread; speech_seq late-reply drop; background STT; approve/undo), the wake-rule changes (trailing name, hyphen), and that nothing real is connected (mock tool only). Run make check yourself. A live mic run is not possible for you; judge with the fakes. Write docs/reviews/P2.md and commit only that file.

## What the agent did (10 tool calls)

1. `Bash` git status --short && git log --oneline main..HEAD && git diff --stat main...HEAD && cat docs/reviews/README.md && git show main:docs/tasks.md | grep -nE "P2|P4
2. `Bash` git log -1 --format=%B && cat docs/decisions/0009-one-event-queue.md && cat src/redwater/app.py && git diff main...HEAD -- src/redwater/core.py src/redwater/aud
3. `Bash` git diff main...HEAD -- src/redwater/__main__.py CLAUDE.md README.md docs/worklog.md evals/ && cat tests/test_app.py && git diff main...HEAD -- tests/test_audio
4. `Bash` make check 2>&1 | tail -25
5. `Bash` sed -n 130,260p src/redwater/core.py && grep -n "on_finished\|def stop\|speaking\|last_stop" src/redwater/tts_piper.py | head -30
6. `Bash` grep -n "_REQUEST_WORDS =" -A6 src/redwater/core.py; grep -rn "last_proposed" src tests; cat .gitignore; sed -n 95,170p src/redwater/gemini_llm.py; uv run pytho
7. `Bash` uv run python -c " ⏎ from redwater.app import App ⏎ from redwater.core import Heard, SpeechStarted ⏎ from redwater.fakes import FakeClock, FakeLLM, FakeTTS ⏎ c=
8. `Bash` sed -n 175,215p src/redwater/tts_piper.py
9. `Write` docs/reviews/P2.md
10. `Bash` git add docs/reviews/P2.md && git commit -q -m "review P2: CHANGES" -- docs/reviews/P2.md && git log --oneline -1 && git status --short

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/P2.md`, committed on `task/P2-wake-logic-name` as `fb31252`. Only that file was changed.

`make check` passes: lint and format clean, 244 tests passed (2 skipped), 22 evals passed.

**Blocking:**
1. **Barge-in waits for the model call.** The voice only stops when the core thread handles `SpeechStarted`. While that thread is waiting on `llm.respond` (6 s, or 15 s for deep answers), an earlier reply that is still playing keeps talking over the human. I reproduced it with the fakes: during the call, `tts.speaking` was still `True` after a human started talking. It can happen in the default `make run` mode if someone types a call while Red Water is speaking. It can also happen with the mic alone when two calls come back to back. ADR 0009 says this cannot happen. Suggested fix: in `App.submit`, stop the voice right away on the input thread (`PiperTTS.stop` is already locked, so this is safe), and/or stop current speech before each model call. Add a test like my repro.

**Also asked to fix:**
2. **Late replies can still talk over someone.** The `speech_seq` count is read when the core handles the `Heard`, not when it was heard. So if someone starts talking while speech-to-text is running or the event is still queued, the reply is not dropped. Fix: record the count on the `Heard` when it is submitted.
3. **The Gemini busy retry breaks the total time limit.** The retry gets the full timeout again, so a call can take about twice the limit. Fix: give the retry only the time that is left.

**Minor:**
4. The trailing-name rule treats statements as calls, e.g. "…the new one, Red Water." and "I said, hey Red Water." Add tests that either accept or reject these.
5. `Assistant.last_proposed` is set but never read.
6. Correct the Consequences section of ADR 0009 once #1 is fixed.

**What holds:** the hyphen fix works and "Red Water what's…" is still a call. Speech-to-text runs on its own thread and is tested. Approve, reject and undo are covered by tests, and a dropped reply proposes nothing. Only the mock task tool is connected. Session logs go to `reports/`, which git ignores.
