# P17 · run 02 · reviewer

- **When:** 2026-12-10 17:33 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P17-kokoro-82m-voice`
- **Duration:** 58s · **Turns:** 9 · **Cost:** $0.30
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Re-review task P17. The lead addressed your findings in the latest commit. Re-check findings 1 (bad engine types -> 400) and 2 (newest switch wins, single preview), and the recommended items, run make check yourself, add a '## Re-review' section with a new verdict line, commit only your review file.

## What the agent did (8 tool calls)

1. `Bash` cat docs/reviews/P17.md && git log --oneline main..HEAD && git show --stat HEAD
2. `Bash` git diff 330949d HEAD -- src README.md docs/decisions && git diff 330949d HEAD --stat
3. `Bash` make check 2>&1 | tail -15
4. `Bash` git diff 330949d HEAD -- tests && sed -n 1,80p src/redwater/voices.py && grep -n "_input_lock" src/redwater/*.py
5. `Bash` sed -n 140,150p src/redwater/app.py && sed -n 240,270p src/redwater/app.py && grep -n "_lock" src/redwater/tts.py | head -20
6. `Bash` grep -rn "def set_synthesiser\|def stop\|_lock" src/redwater/tts_piper.py src/redwater/*.py | grep -v "^src/redwater/app.py" | head -30
7. `Bash` grep -n -i "piper" docs/decisions/0014-kokoro-voice.md | head; grep -n "fallback\|except" src/redwater/__main__.py | head
8. `Bash` cat >> docs/reviews/P17.md <<'EOF' ⏎  ⏎ ## Re-review ⏎  ⏎ - **Verdict:** APPROVE ⏎ - **Reviewer:** reviewer agent (Opus) ⏎ - **Date:** 2026-12-10 ⏎ - **Branch:*

## Final reply

**Verdict: APPROVE.** The review is in `docs/reviews/P17.md` under a new `## Re-review` section, committed as `5d2c3bc`. I ran `make check` myself and it passed: 512 tests passed with 2 skipped, 30 evals passed, and lint and format are clean.

- **Finding 1 (bad engine types → 400): fixed.** The voice check now rejects any engine that isn't text, so a list, `{}` or a number no longer crashes the request. A new test sends these through the real web server and the real `App.set_voice` and gets 400 each time.
- **Finding 2 (newest switch wins, single preview): fixed.**
  - The voice still loads in the background. When it finishes, it takes effect only if no newer switch was asked for since.
  - The engine and voice the page shows now change together with the voice actually in use.
  - An older, overtaken request doesn't announce itself or play a preview.
  - A new test loads Kokoro slowly, switches to Piper meanwhile, and shows that only Piper is ever applied.
  - The new locking can't deadlock with stop-on-interrupt, and an interruption waits for a switch only for a moment.
- **Recommended items:**
  - **Preview cutting off a reply (3): fixed.** Changing the dropdowns no longer speaks. Only the ▶ button plays a preview, and not while a reply is playing.
  - **Silent errors (5): fixed.** Background-task errors are now logged.
  - **Tests (6):** new ones show stop still works after a switch and that a `voice` request from another site is refused.
  - **Docs (7):** the README now has a voice line.

Three things are still open. I listed them as follow-ups that don't block the merge:
- Check the Kokoro download against a known checksum, and delete the partial `.part` file when a download fails.
- Add a test for the startup fallback to Piper.
- Add a measured Piper latency number to ADR 0014.

The task can go to you for merge.
