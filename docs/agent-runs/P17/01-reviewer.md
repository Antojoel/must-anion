# P17 · run 01 · reviewer

- **When:** 2026-12-10 17:30 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P17-kokoro-82m-voice`
- **Duration:** 111s · **Turns:** 10 · **Cost:** $0.57
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task P17 (Kokoro voice default, live voice switching in the web UI) on branch task/P17-kokoro-82m-voice against main. See ADR 0014 on the branch. Check: invariant 2 (stop when interrupted) unchanged with per-utterance synthesiser and switching mid-speech; invariant 1 (the Preview speaks only on a button press); web 'voice' command validation and the cross-site protections still apply to it; thread-safety of set_voice (background load) vs the core thread; the model download (fixed https URL, partial file handling, no secrets); Piper fallback when Kokoro is unavailable; new dependency is Pi-installable. Model files are in models/kokoro on main's checkout (gitignored), not in the worktree; judge with the fakes. Run make check yourself. Write docs/reviews/P17.md, commit only that file.

## What the agent did (9 tool calls)

1. `Bash` git log --oneline main..HEAD && git diff main...HEAD --stat && grep -n "P17" docs/tasks.md && cat docs/reviews/README.md
2. `Bash` git diff main...HEAD -- src docs .env.example pyproject.toml tests; sed -n 30,80p docs/tasks.md | grep -n -A15 "P17"
3. `Read` /Users/user/.claude/projects/-Users-user-personal-must-anion-wt-P17/d5802831-6939-4f6c-930b-f15f8d757fdc/tool-results/be73odw7q.txt
4. `Bash` grep -n "P17" docs/tasks.md; sed -n 160,210p src/redwater/web.py; grep -n "kokoro\|models" .gitignore; (make check > /tmp/p17check.txt 2>&1; echo EXIT $?) ; tai
5. `Bash` grep -n "speaking\|stop()\|PlaybackFinished\|def _speak\|tts.speak" src/redwater/app.py | head -40; sed -n 170,260p src/redwater/tts_piper.py
6. `Bash` sed -n 55,100p src/redwater/app.py; sed -n 150,160p src/redwater/app.py; sed -n 232,262p src/redwater/app.py; sed -n 320,340p src/redwater/app.py; grep -n "koko
7. `Bash` sed -n 296,305p src/redwater/app.py; grep -n "PlaybackFinished" -A6 src/redwater/assistant.py 2>/dev/null | head -20; grep -rn -i "piper\|--voice\|kokoro" READM
8. `Write` docs/reviews/P17.md
9. `Bash` git add docs/reviews/P17.md && git commit -q -m "review P17: CHANGES" -- docs/reviews/P17.md && git log --oneline -1 && git status --short

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/P17.md`, committed on `task/P17-kokoro-82m-voice` as 330949d.

I ran `make check` myself and it passed: 502 tests passed, 2 skipped, 30 evals passed.

**Two problems block the merge (both small fixes):**
1. **The `voice` command doesn't reject bad input cleanly.** If the web page sends a list or object as the engine (e.g. `{"engine":[1]}`), the voice check throws a `TypeError` instead of returning a 400 error. I reproduced it: the browser gets a dropped connection and the server prints a traceback. The fix is to check that the engine is a string first, with a test that goes through the real `set_voice` (the current web test replaces it with a stand-in).
2. **Quick voice switches can lose the person's last choice.** Each switch request loads its voice on its own background thread, and the switches don't wait for each other.
   - If someone picks Kokoro (slow to load) and then Piper (fast), Piper is applied first and Kokoro then overwrites it.
   - The page and the snapshot can show a different voice from the one actually speaking.
   - The preview can play twice.

   The fix is to apply a switch only if it is still the newest request, and to set the voice and the recorded engine/voice together under a lock. A test should show the last request wins.

**Recommended, not blocking:**
- **Preview cuts off replies.** The page asks for a preview on every dropdown change, so changing voice while Red Water is answering cuts the reply off. ADR 0014 says that never happens. Preview only from the ▶ button, or skip it while speaking.
- **Model download.** It has no timeout, so a stalled network hangs startup before the Piper fallback can run. It also has no SHA-256 check on the downloaded files.
- **Hidden errors.** The work queued for the core thread (`_Call`) hides its errors without logging them.
- **Missing tests.** None cover stopping speech after a voice switch, the Piper fallback, or rejecting a cross-site `voice` request.
- **Docs.** The README doesn't mention `--voice` or how to choose Piper on a Pi, and the ADR has no Piper latency number.

**What holds:**
- **Stops when interrupted:** a reply keeps the voice it started with, and the stop path is unchanged.
- **Speaks only when called:** the preview plays only after a person acts in the page.
- **Cross-site protections:** they still apply to the `voice` command.
- **Download safety:** the URL is fixed https, and a part-downloaded file is kept aside and renamed only when complete. No secrets are involved.
- **Piper fallback:** it is there at startup.
- **Raspberry Pi:** the new dependency installs there, since arm64 Linux packages exist and PyTorch isn't needed.

Once the builder fixes findings 1 and 2, the task needs a re-review.
