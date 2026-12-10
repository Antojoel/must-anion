# E11 · run 01 · reviewer

- **When:** 2026-12-10 17:42 IST
- **Model:** claude-opus-5-5
- **Where:** `task/E11-check-py-hardening`
- **Duration:** 90s · **Turns:** 9 · **Cost:** $0.39
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task E11 on branch task/E11-* against main: check.py hardening per review E4 findings 1-4 (docs/reviews/E4.md). It must be safe for an unattended overnight run: a hanging step cannot hang make check, a crash cannot leave a stale PASS report. Run make check yourself. Write docs/reviews/E11.md, commit only that file.

## What the agent did (8 tool calls)

1. `Bash` git branch --show-current && git log --oneline main..HEAD && git diff main...HEAD --stat && grep -n "E11" docs/tasks.md && cat docs/reviews/E4.md && cat docs/re
2. `Bash` git diff main...HEAD && cat scripts/check.py
3. `Bash` grep -n -A15 "### E11\|E11 —\|## E11" docs/tasks.md; sed -n 1,90p tests/test_check_script.py; grep -rn "REDWATER_CHECK_TIMEOUT\|check.py" --include=*.md --inclu
4. `Bash` make check 2>&1 | tail -25; echo EXIT=$?
5. `Bash` D=$(mktemp -d) && cat > /tmp/e11probe_$$.py <<'EOF' ⏎ import importlib.util, sys, time, json ⏎ from pathlib import Path ⏎ spec = importlib.util.spec_from_file_l
6. `Bash` pgrep -f "import time; time.sleep\(20\)" | xargs -r kill; sleep 0; pgrep -f "time.sleep\(20\)" | wc -l
7. `Write` docs/reviews/E11.md
8. `Bash` git add docs/reviews/E11.md && git commit -q -m "review E11: CHANGES" -- docs/reviews/E11.md && git log --oneline -1 && git status --short

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/E11.md`, committed as `5dc127c` on `task/E11-check-py-hardening`.

I ran `make check` myself and it passed: lint, format, 517 tests passed (2 skipped) and 30 evals passed.

**What works (the overnight-safety goals, E4 #1 and #2):**
- **A hanging step can't hang `make check`.** Each step has a timeout: 300 seconds by default, or the `REDWATER_CHECK_TIMEOUT` setting. A step that runs out of time is marked FAIL and the later steps still run. I also tried a hanging step that starts a second process of its own, which the new tests don't cover; `make check` still returned after 1 second.
- **A crash can't leave a stale PASS report.** The old reports are deleted before any step runs. A missing program, an unreadable test report or a timeout now become a failed step instead of a crash.
- **`dirty` now counts untracked files** (E4 #4).

**Blocking (finding 1), pasteable failure ids (E4 #3):** when a test file fails to import, the reported id is `.py::t.test_bad`. That isn't a valid pytest id, and it's worse than the old output. This is the failure an unattended builder is most likely to cause overnight, and it's the id an agent would paste into pytest. The fix is small: when pytest's report gives no class name, treat the test name as the file path. It needs one test.

**Non-blocking (findings 2–6):**
- **Leftover processes:** a timeout stops only the step's own process. Anything that process started keeps running, and these can pile up overnight. Running each step in its own process group would fix it.
- **Lost error output:** on a timeout, the step's error output is thrown away.
- **Unneeded wrapper:** `run_check_with_timeout` is only used by the tests and adds nothing.
- **Bad timeout values:** a timeout of 0 or less makes every step fail at once.
- **Untested paths:** there are no tests for the unreadable-report path or for `dirty` with an untracked file.
- **Undocumented setting:** `REDWATER_CHECK_TIMEOUT` isn't mentioned in CLAUDE.md, and E6 (the overnight run) will need it.

The builder needs to fix finding 1, and then E11 needs a re-review, because merge refuses any commit made after my review.
