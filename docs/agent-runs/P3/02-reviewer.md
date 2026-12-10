# P3 · run 02 · reviewer

- **When:** 2026-12-10 13:45 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P3-tts-piper`
- **Duration:** 97s · **Turns:** 11 · **Cost:** $0.41
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Review task P3 (text-to-speech with instant stop) on branch task/P3-tts-piper against main. Acceptance criteria: git show main:docs/tasks.md (section P3). Hand-off: docs/agent-runs/P3/01-builder.md on main. Follow your checklist, run make check yourself, write docs/reviews/P3.md and commit only that file.

## What the agent did (10 tool calls)

1. `Bash` git status; git log --oneline main..HEAD; git diff --stat main...HEAD; git show main:docs/tasks.md | sed -n '/P3/,/^## /p' | head -80; cat docs/reviews/README.m
2. `Bash` git diff main...HEAD; git show main:docs/agent-runs/P3/01-builder.md | tail -60
3. `Bash` git diff main...HEAD -- docs/worklog.md src/redwater/interfaces.py src/redwater/fakes.py scripts/say.py; cat src/redwater/tts_piper.py
4. `Bash` cat tests/test_tts_piper.py; git show main:docs/agent-runs/P3/01-builder.md | tail -50
5. `Bash` grep -n -iE 'piper|sounddevice|numpy|dotenv' pyproject.toml; git diff main...HEAD -- pyproject.toml uv.lock | head; ls docs/decisions; git ls-tree --name-only m
6. `Bash` make check 2>&1 | tail -20; cat reports/check-latest.md | head -30
7. `Bash` sed -n 30,46p src/redwater/interfaces.py; P=.venv/lib/python3.11/site-packages/piper_tts; ls $P | head -20; grep -n "^def download_voice\|return" $P/download_vo
8. `Bash` P=.venv/lib/python3.11/site-packages/piper_tts; grep -n "sample_rate" $P/config.py | head -3; grep -n "config: PiperConfig\|def load" $P/voice.py | head; sed -n
9. `Write` docs/reviews/P3.md
10. `Bash` git add docs/reviews/P3.md && git commit -q -m "review P3: APPROVE" -- docs/reviews/P3.md && git log --oneline -1 && git status --short

## Final reply

**Verdict: APPROVE.** The review is in `docs/reviews/P3.md`, committed alone as `870c367` on `task/P3-tts-piper`.

- **`make check`:** I ran it myself and it passed: lint, format, 79 tests and 18 evals.
- **Acceptance criteria:** all are met.
  - Speech plays sentence by sentence, so the first sentence is heard while the rest is still being made.
  - `stop()` silences the audio within about 10 ms instead of waiting for the device to close. Closing it took over 100 ms when the builder measured it.
  - `speaking`, `on_finished` and the last stop time are exposed, and `scripts/say.py` works as the manual check.
  - No new dependencies were added and nothing is Mac-only.
  - The Piper calls in the code match the installed Piper version.
- **Invariants:** "stops when interrupted" is covered by five tests, including one with the voice wired to the core. The other two invariants are not affected.

The review lists seven findings; none block the merge:
1. **Thread safety:** the "finished speaking" callback runs on the playback thread, and the core can't safely be called from there. The app wiring should pass it through a single event queue.
2. **Possible stuck queue:** a new utterance waits with no time limit for the previous one to release the speaker. If that release ever hangs, every later reply stays silent.
3. **Stop time is an estimate:** the recorded stop time is calculated, not measured with a microphone. P8 should measure it for real and leave out stops made before any audio started.
4. **ADR number clash:** P5 is running in parallel and could also claim ADR 0007. Renumber whichever merges second.
5. Some tests depend on timing and could fail at random on a slow machine or a Pi.
6. Sentence splitting breaks after abbreviations like "Dr.", which only adds a short pause.
7. **Licence (your call):** the Piper voice library (`piper-tts`) is GPL-3.0. That matters if Red Water is ever given out, and is worth an ADR.

The merge is yours.
