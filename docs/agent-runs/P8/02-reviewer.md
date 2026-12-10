# P8 · run 02 · reviewer

- **When:** 2026-12-10 22:03 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P8-metrics-latency-interrupt`
- **Duration:** 90s · **Turns:** 12 · **Cost:** $0.45
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Review task P8 on its branch against main, against its row and acceptance
> criteria in docs/tasks.md and the hand-off in docs/agent-runs/P8/ on main. This is an
> unattended overnight run: the lead will read your verdict in the morning. Follow your checklist,
> run make check yourself, write docs/reviews/P8.md and commit only that file.

## What the agent did (11 tool calls)

1. `Bash` git log --oneline main..HEAD && git diff main...HEAD --stat && grep -n "P8" docs/tasks.md | head; ls docs/reviews/; git show main:docs/tasks.md | grep -n -A15 "
2. `Bash` git diff main...HEAD; git show main:docs/tasks.md | grep -n -i -B2 -A12 "acceptance" | grep -n -i -A10 "P8" | head -40; git ls-tree --name-only main docs/agent-
3. `Bash` cat Makefile | head -30; grep -n "evals\|pytest" scripts/check.py | head -20; cat .gitignore; grep -n "_round\|^import dataclasses\|self.tts.inner\|def inner\|i — ❌ refused/error
4. `Bash` ls src/redwater/; grep -n "class \|stop\b\|def stop\|Player\|import" src/redwater/tts_kokoro.py 2>/dev/null | head -30; git show main:docs/agent-runs/P8/01-buil
5. `Bash` sed -n 55,140p src/redwater/tts_kokoro.py | grep -n "Piper\|Player\|class\|stop" ; grep -n "class .*TTS\|class .*Player\|def stop" src/redwater/tts_piper.py src
6. `Bash` sed -n 150,215p src/redwater/tts_piper.py; grep -n "KokoroSynthesiser\|PiperTTS(" src/redwater/*.py | head
7. `Bash` make check; echo EXIT=$?
8. `Bash` uv run python -c " ⏎ import json;from pathlib import Path ⏎ from redwater.metrics import render,combine ⏎ run=json.loads(Path('reports/evals-latest.json').read_ — ❌ refused/error
9. `Bash` head -12 reports/evals-latest.json; grep -c '"wake"' reports/evals-latest.json; cat docs/reviews/README.md
10. `Write` docs/reviews/P8.md
11. `Bash` git add docs/reviews/P8.md && git commit -q -m "review P8: APPROVE" -- docs/reviews/P8.md && git log --oneline -1

## Final reply

**Verdict: APPROVE.** The review is in `docs/reviews/P8.md`, committed on the P8 branch as `c4a732d`.

I ran `make check` myself and it passed: 573 tests passed, 2 skipped, and all 33 evals passed.

P8 delivers the four measurements the task asks for: reply latency, how long Red Water takes to go quiet when interrupted, wake accuracy and the eval pass rate. They come from a new `make metrics` command. The "stops when interrupted" behaviour is still covered by a new test, which checks that the voice stops before anything else runs. The change is in scope and the docs, worklog and ADR 0017 are updated.

There are five findings and none of them block the merge:
1. **Reply latency includes test sessions.** Sessions run with the scripted `--offline` model count too, which makes replies look faster. Fix later by recording the model in the session log.
2. **Partial eval runs replace the saved results.** Running only some evals overwrites the file `make metrics` reads, so the report can cover a subset. The report shows the number of cases, so you can spot it.
3. **One harmless gap.** If speech ends by itself at the same moment someone interrupts, the interruption is counted without a stop time. The report already lists these separately.
4. **ADR 0017 needs your decision.** It is marked "proposed". Reply latency is measured from transcript ready to reply handed to the voice. Do you want end of speech to first audio instead? The stop time also leaves out the delay in detecting that someone is talking, which needs an audio loopback test later.
5. **Merge order with P19.** P19 also edits the barge-in code in `App.submit`, so expect a small conflict. Re-run `make check` after whichever task merges second.
