# P13 · run 03 · builder

- **When:** 2026-12-10 22:10 IST
- **Model:** claude-sonnet-5-5
- **Where:** `task/P13-voice-wake-polish`
- **Duration:** 97s · **Turns:** 10 · **Cost:** $0.35
- **Outcome:** ok (exit 0)
- **Full trace:** [03-builder.jsonl](03-builder.jsonl)

## Prompt

> The reviewer asked for changes: read docs/reviews/P13.md in your worktree and fix
> every blocking finding (and the easy non-blocking ones). Add tests for what you fix. When
> `make check` passes, commit (the task is already in review; do not run task.py again).

## What the agent did (9 tool calls)

1. `Bash` git branch --show-current && git status --short && git log --oneline -5 && cat docs/reviews/P13.md && cat docs/handoff.md && grep -n "P13" docs/tasks.md && git 
2. `Bash` cat src/redwater/core.py src/redwater/app.py; cat docs/decisions/0016-voice-wake-polish.md; tail -3 docs/worklog.md
3. `Bash` ls tests evals evals/scenarios src/redwater src/redwater/ui; cat evals/test_*.py; cat tests/test_wake_polish.py evals/scenarios/wake_bare_name_arms_next_utteran
4. `Read` src/redwater/core.py
5. `Read` src/redwater/app.py
6. `Bash` cat docs/decisions/0016-voice-wake-polish.md; tail -2 docs/worklog.md; cat src/redwater/scenario.py; sed -n 195,400p src/redwater/web/index.html; grep -n "butto
7. `Grep` max_|SpeechStarted|ended_at|on_speech|min_speech|start_ms|def feed in /Users/user/personal/must-anion-wt/P13/src/redwater/audio_in.py
8. `Bash` cat > /tmp/p13_fix.py <<'EOF' ⏎ import json ⏎ from pathlib import Path ⏎  ⏎  ⏎ def sub(path, old, new, count=1): ⏎     p = Path(path) ⏎     s = p.read_text() ⏎ 
9. `Bash` git status --short && git add src/redwater/core.py src/redwater/app.py src/redwater/web/index.html docs/decisions/0016-voice-wake-polish.md docs/worklog.md eval

## Final reply

I fixed the one blocking finding: a bare "Red Water" no longer stays armed forever. It's committed as `a74717d`, and `make check` passes (621 tests passed, 2 skipped, 41 evals). I didn't run `task.py`, as you asked.

**What changed**
- **Expiry (finding 1):** after a bare name, the next utterance must start within 10 s (`NAME_ARM_MS`). The button still has no time limit.
- **Long sentences:** I timed the 10 s to when speech *starts*, not when the transcript arrives. The mic allows utterances up to 20 s, so timing the transcript would have dropped a long request that began on time.
- **35 s cap (`NAME_ARM_MAX_MS`):** this stops a cough inside the window from keeping Red Water listening.
- **Indicator (finding 4):** when the call expires, the app sends a new `disarmed` message, the web button goes back to "Ask Red Water", and the console says it stopped listening.
- **Findings 2 and 3:** the reviewer accepted both, so there's no code change. Finding 2 (every unaddressed reject is silent) still needs your confirmation as lead.

**Files touched:** `core.py`, `app.py`, `web/index.html`, ADR 0016, the worklog, `tests/test_wake_polish.py` and two new scenarios in `evals/scenarios/`.

**Testing:** the new tests and evals cover:
- talk after the window gets no model call and no speech
- the 10 s boundary and a long request that started in time
- a noise followed by late talk
- the button not expiring
- the indicator clearing once, including from the idle core thread

I didn't try it with a live mic or in a browser, so the page's JavaScript change is untested.

**For the reviewer**
- A cough within the 10 s can leave a *typed* line addressed to Red Water for up to 35 s. ADR 0016 records this.
- Someone who pauses more than 10 s after the name has to call again. The 10 s is the reviewer's suggested value, worth checking in the next live test.

**Follow-ups:** none new.
