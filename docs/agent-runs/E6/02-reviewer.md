# E6 · run 02 · reviewer

- **When:** 2026-12-10 19:01 IST
- **Model:** claude-opus-5-5
- **Where:** `task/E6-overnight-run-script`
- **Duration:** 173s · **Turns:** 14 · **Cost:** $0.75
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Review task E6 (overnight run) on branch task/E6-overnight-run-script against main. See ADR 0015 on the branch. Check above all that it is safe unattended: it never merges or pushes; every agent run has a time limit and cost cap and the total budget/deadline cannot be exceeded; a crash, hang or the plan's usage limit in one task cannot stop or hang the night wrongly; the report is honest (no 'ready' without APPROVE and green make check). Also: agent.py run_agent refactor keeps 'agent.py run' behaviour; the queue prompts stay in scope of their task rows. Run make check yourself. Write docs/reviews/E6.md, commit only that file.

## What the agent did (13 tool calls)

1. `Bash` git log --oneline main..HEAD && git diff main...HEAD --stat && grep -n "E6" docs/tasks.md && cat docs/reviews/README.md
2. `Bash` git diff main...HEAD -- scripts/agent.py CLAUDE.md Makefile docs/ && cat scripts/overnight.py
3. `Read` /Users/user/.claude/projects/-Users-user-personal-must-anion-wt-E6/992ed491-7de7-48c2-bb7b-3f8b6e539dce/tool-results/bhifgdl2t.txt
4. `Bash` sed -n 1,70p scripts/agent.py && grep -n "def run_check\|def last_verdict\|def cmd_merge\|timeout\|def find_row\|def wt_root" -A3 scripts/task.py | head -80
5. `Bash` git remote -v; ls .claude; cat .claude/settings.json 2>/dev/null; head -12 .claude/agents/builder.md .claude/agents/reviewer.md; sed -n 205,290p scripts/task.py
6. `Bash` (make check > /tmp/e6-check.log 2>&1; echo "exit $?"); tail -25 /tmp/e6-check.log
7. `Bash` grep -nE "^\| (P8|P13|P15|P18|E9|E10|E7|E8|E6) \|" docs/tasks.md; git show main:docs/tasks.md | grep -nE "^\| (P8|P13|P15|P18|E9|E10|E7|E8|E6) \|"
8. `Bash` git show main:scripts/check.py | grep -n -i "timeout" | head; git log --oneline -3 main; grep -n "def test_" tests/test_overnight.py
9. `Bash` grep -rn "timeout\|budget\|124\|max-budget" tests/test_agent*.py | head; sed -n 150,206p tests/test_overnight.py; sed -n 240,288p tests/test_overnight.py
10. `Bash` ls tests | grep -i agent; grep -rln "run_agent\|timeout_min\|timeout-min" tests/; claude --help 2>/dev/null | grep -i "budget"
11. `Bash` grep -n "run_agent\|timeout\|budget" tests/test_agent_script.py; git diff main...HEAD --stat -- tests/test_agent_script.py
12. `Write` docs/reviews/E6.md
13. `Bash` git add docs/reviews/E6.md && git commit -q -m "review E6: CHANGES" -- docs/reviews/E6.md && git log --oneline -1 && git show --name-only --format= HEAD

## Final reply

**Verdict: CHANGES.** I wrote the review to `docs/reviews/E6.md` and committed only that file on `task/E6-overnight-run-script` (commit 9d2dda8).

I ran `make check` myself and it passed: 531 tests passed, 2 skipped, and 30 evals passed.

**Blocking:**
1. **The night's budget can be exceeded.** When an agent is killed for hitting its time limit, its cost is counted as $0, because the trace has no final `result` event. If every run times out, a "$15" night could spend about $36, and the report would show $0.00 for those runs. Fix: charge the run's full cap when no cost comes back, and add a test.
2. **The time limit and cost cap in `agent.py` have no tests.** Nothing checks the kill, exit code 124, the "killed after…" note, or that `--max-budget-usd` is passed to `claude`. The overnight tests swap `run_agent` for a fake, so the real one is never run with limits. Fix: two small tests using the existing fake `claude`.
3. **The report says "Merged or pushed: nothing" without checking.** The runner itself never merges or pushes. But the builder and reviewer can both run any Python through `uv run`, so either could push or run `task.py merge`. The repo has a GitHub remote. Fix: record main and the remote refs at the start and end of the night, and report what was actually found.

**Should fix:**
- **"ready" doesn't mean `task.py merge` will accept the branch.** The runner doesn't check for commits after the review, a dirty worktree, or agent exit codes. For example, a fix-round builder that ran out of time is still followed by a re-review, and `make check` then runs on uncommitted edits.
- **Usage-limit retries have no cap.** If the reset time is stale, the runner retries at once, over and over, and commits a record on main each time.
- **The watchdog kills only `claude`, not the processes it started.** Fix: kill the whole process group, as `check.py` already does.
- **Queue prompts:** P8's prompt asks for more than its task row. E8's prompt contradicts itself: it lists the model pulls as a setup step but also says every command must be in the Makefile or `scripts/`, and `ollama pull` is in neither.
- **`caffeinate` exists only on macOS**, which goes against the "no macOS-only code" rule.

**Confirmed fine:**
- Each agent run is capped at whatever time and budget the night has left, and none starts too close to the deadline.
- A crash in one task is reported as an error and the night carries on.
- A usage limit that resets after the deadline ends the night honestly.
- "ready" needs APPROVE and a green `make check`.
- `agent.py run` behaves as before: the existing tests pass unchanged.
- The other queue prompts stay within their task rows.
