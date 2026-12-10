# P11 · run 01 · builder

- **When:** 2026-12-10 16:08 IST
- **Model:** claude-sonnet-5-5
- **Where:** `task/P11-speech-filter-polish`
- **Duration:** 154s · **Turns:** 8 · **Cost:** $0.44
- **Outcome:** ok (exit 0)
- **Full trace:** [01-builder.jsonl](01-builder.jsonl)

## Prompt

> Build task P11 (see docs/tasks.md row P11): polish the pre-approval speech guard per review findings 1-4 in docs/reviews/P5.md section 'Re-review 2' (read it first). (1) neutral fallback text when the model only acknowledges a note ('note that ...') instead of 'I can't create that right now'; (2) speech_guard: also strip future-tense/'we've'/'I'll' promises of done actions, keep honest recall like 'I noted earlier that Bob owns it' — with tests for each; (3) no repeated proposal sentence ('I can add that. I can create a task: ...'); (4) 'track' counts as asking for a task, consistent with the prompt. Keep invariant 3 (asks before acting). Files: src/redwater/speech_guard.py, src/redwater/gemini_llm.py, src/redwater/personas.py, tests. make check must pass. Append your worklog line, commit, then run scripts/task.py review P11.

## What the agent did (7 tool calls)

1. `Bash` git branch --show-current && git status --short && git log --oneline | head -5 && cat docs/handoff.md && grep -n "P11\|P5\b\|| P5 " docs/tasks.md && cat docs/re
2. `Bash` cat src/redwater/speech_guard.py src/redwater/gemini_llm.py src/redwater/personas.py; grep -rln "speech_guard\|gemini_llm\|redwater.personas\|strip_claims" src 
3. `Bash` cat tests/test_speech_guard.py tests/test_gemini_llm.py tests/test_gemini_live.py tests/test_personas.py; cat docs/decisions/0008*; sed -n 25,45p docs/tasks.md;
4. `Read` /Users/user/.claude/projects/-Users-user-personal-must-anion-wt-P11/62321c99-cbf0-4be6-bdb6-1863324cab75/tool-results/bdyque70n.txt
5. `Bash` cat > /tmp/p11_edit.py <<'EOF' ⏎ from pathlib import Path ⏎  ⏎  ⏎ def sub(path: str, old: str, new: str) -> None: ⏎     p = Path(path) ⏎     s = p.read_text() ⏎
6. `Bash` uv run python - <<'EOF' ⏎ from pathlib import Path ⏎ p = Path("src/redwater/gemini_llm.py") ⏎ p.write_text(p.read_text().replace('''`core.Assistant`, behind hum
7. `Bash` echo "| 2026-12-10 | P11 Speech filter polish (review P5 #1–4) | builder | ~15m | 0.5–1 day | Neutral reply for note requests; promises and \"we've\" claims fil

## Final reply

P11 is committed (`8970ef3`) and moved to `review`. `make check` passes: lint and format clean, 284 tests passed, 2 live tests skipped, 18 evals passed. I didn't run the live Gemini test, even though the system prompt changed.

**What changed**
1. **Note requests:** if the model only acknowledges "note …", Red Water now says "That's in the meeting transcript." Other requests still get "I can't create that right now."
2. **Promises:** "I'll …", "I'm going to …", "we'll …", "we've …" and "it will be added" claims are now removed. Honest recall such as "I noted earlier that Bob owns it" is kept.
3. **Repeated proposal:** a sentence that only offers the task ("I can add that.") is dropped when a proposal follows. "I can add that, but Friday is risky" is kept.
4. **"Track":** it now counts as asking for a task, as does "as an action". "On track", "track record" and "fast-track" don't. The prompt now uses the same request words as the code.

**Files:** `speech_guard.py`, `gemini_llm.py`, `personas.py`, `test_speech_guard.py`, `test_gemini_llm.py` and my line in `docs/worklog.md`.

**Testing:** there are offline tests for each of the four items. For invariant 3, a "track" request is run end to end: nothing executes until Approve. Promises made without a proposal are never spoken.

**For the reviewer**
- **"We" is treated more narrowly than "I",** because "we" often means the team. It's only removed when it acts on something like "it", "a task" or "the room", so "We have recorded two incidents" stays.
- **Still gets through:** "The room is booked.", "Let me add that." and "I'm on it."
- **Removed although honest:** "I'll note one risk: no buffer." (the risk is lost with it) and "Alice said we've booked the room."
- **"Track" is broad:** a question like "how do we track churn?" now allows a proposal if the model makes one. It would still need approval.

**Follow-ups**
- ADR 0008 lists the old request words and describes the gaps as "tracked in P11". The lead or planner should add a superseding ADR.
- Consider handling the three sentences that still get through, plus an eval scenario that replays bad model replies.
- Run the live test (`REDWATER_LIVE=1`) to check the new prompt wording.
