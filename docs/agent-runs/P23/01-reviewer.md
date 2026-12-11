# P23 · run 01 · reviewer

- **When:** 2026-12-11 12:15 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P23-any-device-python`
- **Duration:** 79s · **Turns:** 8 · **Cost:** $0.37
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review P23 (any device: src/redwater/doctor.py, CUDA in audio_in.default_device, kill_tree in scripts/check.py + scripts/agent.py, README install table) against its criteria in docs/tasks.md. Check: --apply never touches secrets or values already set, never installs software; commands per OS are correct; nothing breaks the Mac path. It was only run on macOS; Linux/Windows are covered by tests with fake machine profiles — say if that is enough for the criteria. Run make check. Be brief. Write docs/reviews/P23.md with a verdict line; commit only that file.

## What the agent did (7 tool calls)

1. `Bash` cd /Users/user/personal/must-anion-wt/P23; grep -n "P23" docs/tasks.md | head; git log --oneline main..HEAD; git diff --stat main...HEAD; cat docs/reviews/READM
2. `Bash` cd /Users/user/personal/must-anion-wt/P23; sed -n 95,125p docs/tasks.md; git diff main...HEAD -- README.md scripts src/redwater/audio_in.py docs/worklog.md test
3. `Bash` cd /Users/user/personal/must-anion-wt/P23; make check > /tmp/p23check.txt 2>&1; echo "exit=$?"; tail -15 /tmp/p23check.txt
4. `Bash` cd /Users/user/personal/must-anion-wt/P23; cat .env.example; grep -rn "REDWATER_LOCAL_MODEL\|REDWATER_STT_MODEL\|REDWATER_TTS_ENGINE\|REDWATER_STT_DEVICE\|compu
5. `Bash` cd /Users/user/personal/must-anion-wt/P23; sed -n 110,140p src/redwater/audio_in.py; grep -rn "default_device\|cuda" tests | head
6. `Bash` cd /Users/user/personal/must-anion-wt/P23; sed -n 112,122p tests/test_asr_bench.py; sed -n 100,131p tests/test_doctor.py
7. `Bash` cd /Users/user/personal/must-anion-wt/P23; cat > docs/reviews/P23.md <<'EOF' ⏎ # Review — P23 Any device: check, suggest, apply ⏎  ⏎ - **Verdict:** CHANGES ⏎ - 

## Final reply

**Verdict: CHANGES.** The review is at `docs/reviews/P23.md`, committed on the task branch as `3582daa`.

I ran `make check` myself and it passed: 724 tests passed (2 skipped) and all 42 evals passed. That was on macOS only.

**What's fine:**
- **Secrets and settings:** `--apply` only writes the four suggested settings. It never touches `GEMINI_API_KEY` and keeps values already set unless you pass `--force`.
- **No installs:** the only thing it runs is `ollama pull`, and only when Ollama is running.
- **Commands per OS:** the install commands it prints for macOS, Linux and Windows are correct.
- **Mac path:** speech-to-text still picks the Apple GPU or CPU on a Mac exactly as before.

**What needs fixing:**
1. **Suggestions get lost on a fresh machine.** If there's no `.env` yet, which is the README's first command, the doctor copies `.env.example`. That file already contains `REDWATER_STT_MODEL=small.en`, so the doctor treats it as the user's own value and keeps it. On a Pi, the smaller `base.en` suggestion is silently dropped, and the message wrongly says "kept your values". This fails the criterion that `--apply` writes the suggested settings.
2. **The fake machine profiles aren't enough for the criteria.** They properly test the suggestion rules. But the criteria also require `make check` to pass in a Linux container, and that was never done. The fakes never run the real machine checks on Linux or the Linux speech-to-text device choice. Nothing tests the Windows-only code at all. The fix is one `make check` and one doctor run in a Linux container, plus either a faked-Windows test for `kill_tree` or a note that Windows is untested.
3. **A test would fail on Linux with an NVIDIA GPU.** `tests/test_asr_bench.py` expects the CPU on Linux without faking `ctranslate2` (the library that reports CUDA GPUs), and nothing tests the new CUDA result.
4. **Minor:** if the CUDA libraries are missing, speech-to-text may fail on the first transcription rather than at load, so the fall-back to CPU may never kick in.

None of the three product rules are affected.
