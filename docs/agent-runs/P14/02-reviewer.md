# P14 · run 02 · reviewer

- **When:** 2026-12-10 16:43 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P14-local-llm-as`
- **Duration:** 81s · **Turns:** 11 · **Cost:** $0.59
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Review task P14 (local Ollama LLM as primary, Gemini fallback, make llm benchmark) on branch task/P14-* against main. Hand-off: docs/agent-runs/P14/01-builder.md on main. Check: same safety path as Gemini (speech guard + parse shared via llm_common, invariant 3), fallback logic and its privacy note (transcript goes to cloud only on fallback), timeouts, no new dependency, tests do not need a real Ollama, benchmark robustness. Ollama is installed on this machine but models may still be downloading; judge with the fakes. Run make check yourself. Write docs/reviews/P14.md, commit only that file.

## What the agent did (10 tool calls)

1. `Bash` git branch --show-current && git log --oneline main..HEAD && git diff --stat main...HEAD && grep -n "P14" docs/tasks.md && cat docs/reviews/README.md
2. `Bash` git diff main...HEAD -- src scripts Makefile .env.example docs README.md evals
3. `Bash` git show main:docs/agent-runs/P14/01-builder.md | tail -60
4. `Read` /Users/user/.claude/projects/-Users-user-personal-must-anion-wt-P14/b62caaca-4bc7-403d-b246-ac1d907e08b6/tool-results/b44ezkorv.txt
5. `Bash` make check 2>&1 | tail -15
6. `Bash` grep -rn "\.calls\b\|llm\.calls\|CallRecord\|_MonotonicClock\|gemini_llm import" src scripts evals tests | grep -v "^src/redwater/llm_common\|^src/redwater/olla
7. `Bash` cat tests/test_ollama_llm.py tests/test_build_llm.py && sed -n 1,40p tests/test_llm_bench.py
8. `Bash` sed -n 40,115p tests/test_llm_bench.py; git status --short; ls docs/reviews | head -30
9. `Write` docs/reviews/P14.md
10. `Bash` git add docs/reviews/P14.md && git commit -q -m "review P14: APPROVE" -- docs/reviews/P14.md && git log --oneline -2

## Final reply

**Verdict: APPROVE.** The review is in `docs/reviews/P14.md` and committed on `task/P14-local-llm-as` as `7246190`. I didn't query Ollama itself; everything was judged with the fakes, and the tests don't need a running Ollama.

I ran `make check` myself and it passed: 464 tests passed, 2 skipped, and all 30 evals passed.

On the points you asked about:
- **Safety path (invariant 3):** the local and Gemini models go through the same speech guard and parsing code in `llm_common.py`, so the rules don't depend on which model answers. Tests show a task proposed by the local model, or by Gemini as fallback, still runs only after approval.
- **Fallback:** Gemini is asked only when the local call fails (error, timeout or unusable output). The next request tries local again. Tests cover this.
- **Privacy:** the transcript goes to Gemini only when that fallback happens, or when there is no local model and a key is set. The warning is only in ADR 0013 for now.
- **Timeouts:** each local call has an overall time limit as well as the network timeout, and both are tested.
- **No new dependency:** the Ollama adapter uses only Python's standard library, and `pyproject.toml` and `uv.lock` are unchanged.
- **Benchmark robustness:** a missing model, a crash mid-run or a model that fails every request is recorded and ranked last without stopping the run.

None of the findings block the merge:
1. **`CLAUDE.md` is now wrong:** it still says Gemini is used for everything and doesn't list `make llm`. The builder isn't allowed to edit it, so please update it when you merge.
2. **Privacy note in `.env.example`:** it should say that setting `GEMINI_API_KEY` means the transcript can go to Google when the local model fails.
3. **`OLLAMA_HOST`:** if it points to another machine, the transcript is sent there over plain HTTP. `.env.example` should say so.
4. **Worst-case wait:** if the local model times out, the total is about 12 s for the fast persona and 30 s for the PM/PO one. Some model builds can't produce structured output (the installed `gemma4:12b` returns HTTP 501), and they fall back to Gemini on every request. Both are documented in the ADR. A follow-up could share one time budget and detect such models at startup.
5. **Timed-out local call keeps running:** Ollama keeps generating after the deadline, so the next request may wait behind it on a Raspberry Pi.
6. **`FallbackLLM` has no `calls` list:** nothing reads it today, but a future metrics task would need to handle that.
7. **Default model `qwen3.5:2b` is provisional:** the builder only measured the installed `qwen2.5:7b`. Once the downloads finish, run `make llm ARGS="--gemini"` and set the default.
