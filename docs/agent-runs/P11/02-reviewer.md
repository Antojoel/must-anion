# P11 · run 02 · reviewer

- **When:** 2026-12-10 16:13 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P11-speech-filter-polish`
- **Duration:** 86s · **Turns:** 9 · **Cost:** $0.47
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Review task P11 on branch task/P11-speech-filter-polish against main. Criteria: the P11 row in docs/tasks.md on main plus findings 1-4 of 'Re-review 2' in docs/reviews/P5.md. Hand-off: docs/agent-runs/P11/01-builder.md on main. Invariant 3 (asks before acting) must still hold. Run make check yourself, write docs/reviews/P11.md, commit only that file.

## What the agent did (8 tool calls)

1. `Bash` git log --oneline main..HEAD && git diff main...HEAD --stat && git show main:docs/tasks.md | grep -n "P11" && git show main:docs/reviews/P5.md | sed -n '/Re-rev
2. `Bash` git diff main...HEAD -- src docs && git show main:docs/agent-runs/P11/01-builder.md | tail -60
3. `Bash` make check 2>&1 | tail -15; git status --short
4. `Bash` git diff main...HEAD -- tests
5. `Bash` uv run python - <<'EOF' ⏎ from redwater.speech_guard import * ⏎ from redwater.gemini_llm import _parse ⏎ from redwater.personas import SECRETARY, PM ⏎ for s in 
6. `Bash` uv run python - <<'EOF' ⏎ import json ⏎ from redwater.gemini_llm import _parse ⏎ from redwater.personas import SECRETARY, PM ⏎ def p(spoken,title,req,per=PM): ⏎
7. `Write` docs/reviews/P11.md
8. `Bash` git add docs/reviews/P11.md && git commit -q -m "review P11: CHANGES" -- docs/reviews/P11.md && git log --oneline -1 && git status --short

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/P11.md`, committed on `task/P11-speech-filter-polish` as `8bc1879` ("review P11: CHANGES"). That is the only file I changed.

I ran `make check` myself and it passed: lint and format clean, 284 tests passed, 2 live tests skipped, 18 evals passed, at `8970ef3`.

Each of the four P5 findings has been addressed, with tests:
1. A "note that …" request now gets a neutral reply ("That's in the meeting transcript.").
2. Promises and "we've" claims are removed, and honest recall like "I noted earlier that …" is kept.
3. The repeated offer sentence is gone.
4. "Track" counts as a task request, and the prompt and the code use the same words.

**Blocking finding:** the new filter for promises like "I'll …" also catches sentences that are just answers. When that sentence is the whole reply, a plain question gets an off-topic answer. I passed these replies through the reply parser with the PM persona:
- "what's the biggest risk for Friday?" with the reply "I'll note one risk: there is no test buffer." becomes **"I can't create that right now."**
- The same happens with "I'll remind everyone that Friday is tight." and "I'll mark this as high risk because …".

Before P11 those replies were spoken unchanged, so this task introduced the problem. The fix I suggested: stop counting a promise when the verb only introduces content (`note`, `remind`, `mark`, `follow up`, `update` followed by "that", a colon, or "you/everyone"). Add those sentences as tests that must be kept.

**Smaller findings (not blocking):**
- When nothing is left and the request didn't ask for a task, the reply should be neutral rather than "I can't create that right now."
- "Jot down that …" and "remember that …" aren't recognised as note requests yet.
- If the model asks "Shall I go ahead?" itself, the question is heard twice. This was already the case before P11.
- Some claims still get through, such as "The room is booked." and "Let me add that." Nothing runs without Approve, so the risk is low.
- The lead or planner needs to write an ADR that replaces 0008.
- The live Gemini test hasn't been run with the new prompt wording.

**Asks before acting still holds.** A "track" request only proposes a task, and the tool runs only after Approve. Promises made without a proposal are never spoken. The offer-dropping only runs once a proposal exists, so the code-written proposal sentence is always kept.
