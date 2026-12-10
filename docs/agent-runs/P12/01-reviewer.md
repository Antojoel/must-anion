# P12 · run 01 · reviewer

- **When:** 2026-12-10 16:26 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P12-from-the-lead`
- **Duration:** 135s · **Turns:** 12 · **Cost:** $0.60
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task P12 on branch task/P12-* against main (see the P12 row on main's docs/tasks.md, ADR 0011 on the branch, commit message). It comes from the lead's first live run. Check hardest: invariant 3 with voice approval (can any ordinary meeting sentence approve, reject or undo something by accident? try many), invariant 1 with the looser trailing-name rule (false calls), and the persona prompt change. Run make check yourself. Write docs/reviews/P12.md, commit only that file.

## What the agent did (11 tool calls)

1. `Bash` git branch --show-current && git log --oneline main..HEAD && git diff main...HEAD --stat && git show main:docs/tasks.md | grep -n "P12" && cat docs/reviews/READ
2. `Bash` git log main..HEAD --format='%H%n%B' 
3. `Bash` git diff main...HEAD -- src docs tests
4. `Bash` make check 2>&1 | tail -25
5. `Bash` sed -n 1,320p src/redwater/core.py
6. `Bash` cat > /tmp/p12probe.py <<'EOF' ⏎ from redwater.core import strip_wake, voice_decision ⏎ wake = ["Should we ship on Friday Redwater?","What do you think of Red W
7. `Bash` sed -n 1,60p src/redwater/personas.py; grep -rn "heard\|invent" src/redwater/*.py | grep -v "core.py" | head -30; grep -rln "Red Water?" tests evals | head; ls 
8. `Bash` cat evals/scenarios/wake_talking_about_red_water_is_not_a_call.json evals/scenarios/wake_statement_ending_with_name_is_not_a_call.json | grep -i text; grep -n "
9. `Write` docs/reviews/P12.md
10. `Bash` cat > /tmp/p12probe3.py <<'EOF' ⏎ import sys; sys.path.insert(0,"tests") ⏎ from test_app import make_app, run ⏎ from redwater.core import Heard ⏎ app, tts, _, _
11. `Bash` git add docs/reviews/P12.md && git commit -m "review P12: CHANGES" -- docs/reviews/P12.md && git log --oneline -2

## Final reply

My verdict on P12 is **CHANGES**. `make check` passes when I run it myself (lint and format clean, 396 tests passed with 2 skipped, 30 evals passed), but trying many ordinary meeting sentences broke invariants 1 and 3.

**Blocking problems:**
1. **Invariant 1 (false calls from the trailing name):** any sentence ending in "…Red Water?" is now a call, even with no comma and no question word. Red Water now answers "What do you think of Red Water?", "Should we demo Red Water?", "Are we still using Red Water?", "Who built Red Water?" and "Let's go with red water?", and the request it answers is cut short (for example "What do you think of?"). On `main` all of these were silent. ADR 0011 describes a narrower rule than the code. Suggested fix: without a comma, require a question word at the start and refuse when the word just before the name is something like "of", "on", "using", "demo" or "tried".
2. **Invariant 3 (accidental approval):** within 20 seconds of "Shall I go ahead?", anyone saying "Okay.", "Yeah.", "Sure.", "Yeah, yeah." or "Okay thanks." approves the action. I confirmed "Okay thanks." from a second speaker creates the task. These are everyday filler and acknowledgement words, not approval, and the ADR only lists "yes / go ahead / do it". Suggested fix: a bare reply should only count when it is an explicit "yes", "go ahead", "do it", "approve" or "confirm".
3. **The 20-second window outlives later replies:** if Red Water proposes something and then answers a different question, a bare "Yes." still approves the old proposal. I confirmed this through the app.

**Smaller findings:**
- A bare "No." said to a colleague inside the window rejects the action and makes Red Water say "Okay, I won't." without being called.
- "Go ahead, Red Water.", "Yes, Red Water." and "No, Red Water." do nothing, because speech-to-text usually adds that comma. This fails safe but the lead will hit it live.
- The new tests only check the happy path. A few negative cases with "?" and filler-word replies would have caught all of the above.

The persona prompt change is fine: the Secretary is told to take meeting facts only from the transcript and say it hasn't heard them yet, and the PM is told to state its assumptions. Scope, safety and docs are fine too.

Review written to `docs/reviews/P12.md` and committed alone on `task/P12-from-the-lead` as fa38886, "review P12: CHANGES".
