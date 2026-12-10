# P14 · run 01 · builder

- **When:** 2026-12-10 16:34 IST
- **Model:** claude-sonnet-5-5
- **Where:** `task/P14-local-llm-as`
- **Duration:** 320s · **Turns:** 20 · **Cost:** $0.87
- **Outcome:** ok (exit 0)
- **Full trace:** [01-builder.jsonl](01-builder.jsonl)

## Prompt

> Build task P14 (row P14 in docs/tasks.md): a LOCAL small LLM via Ollama becomes Red Water's primary model; Gemini becomes the fallback. Ollama 0.40 runs at http://localhost:11434 on this Mac (also runs on Raspberry Pi). Requirements:
> 1. src/redwater/ollama_llm.py: OllamaLLM implementing the LLM protocol (respond(request, transcript) -> Reply). Use Ollama's /api/chat over HTTP with the standard library (urllib, no new dependency). Same personas/routing (redwater.personas.route), same prompt builder and the same _parse + speech guard as src/redwater/gemini_llm.py — move the shared, provider-neutral parts (RESPONSE_SCHEMA, _prompt, _parse, reply texts, CallRecord) into a new src/redwater/llm_common.py and import them from both adapters, without changing Gemini behaviour. Pass the JSON schema as Ollama's 'format', 'think': false, keep_alive '30m', temperature low. Timeouts: 6 s fast / 15 s deep, returning TIMEOUT_TEXT / ERROR_TEXT like Gemini and recording CallRecord(ok=False). Models from env REDWATER_LOCAL_MODEL (Secretary) and REDWATER_LOCAL_DEEP_MODEL (PM; defaults to REDWATER_LOCAL_MODEL); OLLAMA_HOST overrides the URL. Default model: 'qwen3.5:2b' for now (the lead will set it from measurements). A warm_up() method that loads the model (empty prompt, keep_alive) so the first meeting reply is fast; available() that checks the server and that the model is pulled.
> 2. FallbackLLM(primary, fallback) in src/redwater/llm_common.py: uses primary; if primary's last CallRecord is not ok, asks the fallback and returns that reply. Keeps both call lists for metrics.
> 3. src/redwater/__main__.py build_llm: local Ollama model as primary when available (warm it up at start, print which), Gemini as fallback when GEMINI_API_KEY is set; Gemini alone if no local model; scripted offline model with --offline. Add --model to override the local model. Print 'Model: local qwen3.5:2b (fallback: Gemini gemini-3.5-flash-lite)'.
> 4. scripts/llm_bench.py + 'make llm': runs candidate local models (default: qwen3.5:2b qwen3.5:4b gemma4:e2b, args to change) and optionally gemini, over ~12 fixed Red Water requests in evals-like fixture (secretary questions answered from a short transcript, 'not heard yet' cases, task requests that must propose a task with a sensible title, requests that must NOT propose, two PM questions). Warm up each model first, then measure per request latency, JSON valid, proposal correct, and length. Write reports/llm-latest.md (ranked: correctness first, then p50 latency) and .json. Network/model errors must not crash the bench.
> 5. Tests with a fake HTTP layer (no real Ollama in make check): request shape (format schema, think false, model per persona), timeout and error paths, fallback behaviour, build_llm choice. .env.example: document REDWATER_LOCAL_MODEL, REDWATER_LOCAL_DEEP_MODEL, OLLAMA_HOST.
> Do not touch the web UI (task P9 runs in parallel) beyond __main__.py's build_llm and its flags. Keep invariant 3. make check must pass. Append your worklog line, commit, then run scripts/task.py review P14.

## What the agent did (19 tool calls)

1. `Bash` git branch --show-current && git status --short && git log --oneline | head -5 && cat docs/handoff.md && cat docs/tasks.md && ls src/redwater tests evals script
2. `Bash` cd /Users/user/personal/must-anion-wt/P14/src/redwater && cat gemini_llm.py personas.py interfaces.py __main__.py
3. `Bash` cat tests/test_gemini_llm.py tests/test_gemini_live.py src/redwater/speech_guard.py; cat src/redwater/app.py src/redwater/fakes.py; cat .gitignore pyproject.tom
4. `Bash` cat scripts/asr_bench.py src/redwater/asr_bench.py scripts/check.py | head -250; echo ----; curl -s -m 5 http://localhost:11434/api/version; echo; curl -s -m 5  — ❌ refused/error
5. `Bash` cd /Users/user/personal/must-anion-wt/P14 && cat scripts/asr_bench.py src/redwater/asr_bench.py scripts/check.py | head -250; echo ----; curl -s -m 5 http://loc
6. `Read` /Users/user/.claude/projects/-Users-user-personal-must-anion-wt-P14/ba78f238-b34c-42a8-be24-45af696d7d60/tool-results/be0bn8afz.txt
7. `Bash` cat evals/test_scenarios.py; grep -n "main(\|__main__\|build_llm\|Model:" tests/*.py; cat docs/decisions/0011*.md | head -20; cat README.md | head -40 ⏎ for m i
8. `Write` src/redwater/llm_common.py
9. `Bash` python3 - <<'EOF' ⏎ from pathlib import Path ⏎ p = Path("src/redwater/gemini_llm.py") ⏎ s = p.read_text() ⏎  ⏎ def cut(start, end, new=""): ⏎     global s ⏎    
10. `Bash` python3 - <<'EOF' ⏎ from pathlib import Path ⏎ p = Path("src/redwater/gemini_llm.py") ⏎ s = p.read_text() ⏎ s = s.replace('''    call_with_deadline, ⏎ ) ⏎ from 
11. `Bash` python3 - <<'EOF' ⏎ from pathlib import Path ⏎ p = Path("src/redwater/gemini_llm.py") ⏎ s = p.read_text() ⏎ a = s.index("from redwater.llm_common import (") ⏎ b
12. `Bash` make llm ARGS="--models qwen2.5:7b qwen3.5:2b" 2>&1; cat reports/llm-latest.md | sed -n '/## Replies/,$p'
13. `Bash` make llm ARGS="--models gemma4:12b" 2>&1
14. `Bash` for m in qwen3.5/manifests/2b qwen3.5/manifests/4b gemma4/manifests/e2b gemma4/manifests/12b qwen2.5/manifests/7b; do echo "== $m"; curl -s -m 10 -H 'Accept: ap
15. `Bash` cat > tests/test_ollama_llm.py <<'EOF' ⏎ """OllamaLLM and FallbackLLM against a fake HTTP layer: offline, no Ollama server.""" ⏎  ⏎ import io ⏎ import json ⏎ im
16. `Bash` printf 'Red Water, create a task to book the room\n/a\n/q\n' | uv run python -m redwater --text --mute --model qwen2.5:7b 2>&1; echo ----; printf '/q\n' | uv ru
17. `Bash` ls ../P9/docs/decisions | tail -3; date; stat -f '%Sm' scripts/task.py ⏎ cat > docs/decisions/0012-local-model-first.md <<'EOF' ⏎ # 0012 — A local model first,  — ❌ refused/error
18. `Bash` mv docs/decisions/0012-local-model-first.md docs/decisions/0013-local-model-first.md && sed -i '' 's/^# 0012 — /# 0013 — /' docs/decisions/0013-local-model-firs
19. `Bash` git add .env.example Makefile README.md docs/decisions/0013-local-model-first.md docs/worklog.md src/redwater evals/llm_cases.json scripts/llm_bench.py tests &&

## Final reply

P14 is built, committed (`2ae8cef`) and in `review`. `make check` passes: 464 tests passed, 2 skipped, 30 evals passed.

**Before you rely on it:** `qwen3.5:2b`, `qwen3.5:4b` and `gemma4:e2b` aren't pulled on this Mac, and I didn't download them. Until you pull the default, `make run` uses Gemini if a key is set, otherwise the scripted offline model. To measure them (about 10.6 GB in total):

```
ollama pull qwen3.5:2b && ollama pull qwen3.5:4b && ollama pull gemma4:e2b
make llm ARGS="--gemini"
```

**What changed**
- **Local model:** `ollama_llm.py` is the new adapter, with warm-up and availability checks.
- **Shared code and fallback:** the prompt, parsing, speech guard and `FallbackLLM` are in `llm_common.py`. The existing Gemini tests pass unchanged.
- **Startup:** `__main__.py` picks local first, with the new `--model` flag to override it.
- **Benchmark:** `make llm` runs `llm_bench.py` on the 12 requests in `evals/llm_cases.json`.
- **Docs and config:** `.env.example`, `README.md`, the worklog and ADR 0013 (P9 already uses 0012).

**How I tested it**
- **Offline:** new tests use a fake HTTP layer, including checks that a task from either model runs only after approval.
- **Live benchmark:** the installed `qwen2.5:7b` got 11 of 12 right, with a median of 1.2 s and a maximum of 2.9 s. It missed "remind us to send the release notes".
- **Live app:** in text mode, a task was proposed, approved and created in the mock tool.
- **Not tested live:** Gemini, since this worktree has no `.env`.

**For the reviewer**
- **Structured output can fail:** the installed `gemma4:12b` (an MLX build) rejected all 12 requests with HTTP 501 "structured output is unavailable". It still counts as "available", so every request would fall back to Gemini, or give an error reply without a key. Check the candidates for this in `make llm`.
- **Slower worst case:** a local timeout adds 6 s (15 s for PM questions) before Gemini even starts.
- **Privacy:** with a Gemini key set, the transcript still goes to the cloud whenever the local model fails.
- **Choices I made:** `--model` overrides both personas' models, and both must be pulled for local to be used.
- **Benchmark scoring:** answers are checked by keywords, so read the replies in the report before choosing a model.

**Follow-ups**
1. **Set the default model** from the measurements.
2. **Update `CLAUDE.md`** (lead): it still says Gemini is used for everything and doesn't list `make llm`. I left it because it's outside the builder's remit.
3. **Models without structured output:** either detect them at startup or retry without the schema.
4. **Merging with P9:** both tasks may touch `__main__.py`, so expect a possible conflict.
5. **Raspberry Pi:** latency there is unmeasured, and the 6 s limit may be too tight.
