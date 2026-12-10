# Worklog

Append one line per finished task. This is the evidence for "a week of work in a day".
`Legacy est.` = rough time a traditional team would spend on the same task.

| Date | Task | Who (human / agent role) | Time taken | Legacy est. | Notes |
|---|---|---|---|---|---|
| 2026-12-10 | E1 Repo skeleton + shared context | human + Claude Code | ~1h | 1–2 days | Rules, ADRs, task board, handoff, Makefile |
| 2026-12-10 | E2 Agent roles (planner, builder, tester, reviewer) | lead; reviewer agent (CHANGES → fixed) | ~45m | 1–2 days | Role files, ADR 0003, reviews format, role tests; found gap → E9 |
| 2026-12-10 | E3 Task worktree script (start/list/review/merge) | lead (builder role) | ~40m | 1–2 days | Board only on main, union-merged worklog, merge gate needs APPROVE + make check on merged result; 15 tests; reviewer CHANGES → fixed |
| 2026-12-10 | E4 make check gate with summary + reports | lead (builder role) | ~25m | 0.5–1 day | All steps always run; summary table; reports/check-latest.{md,json} incl. failing test names; 4 tests |
| 2026-12-10 | E5 Eval harness + core logic + 17 invariant scenarios | lead (builder role) | ~35m | 2–3 days | Pure core, fakes, mock task tool, JSON scenarios; mutation check: breaking each invariant fails evals; reviewer CHANGES ×2 (false triggers, lax validation) → fixed |
| 2026-12-10 | E12 Agent run records + review index; worktrees renamed | lead (builder role) | ~35m | 1 day | scripts/agent.py run/index; 8 earlier reviews imported; 5 tests with fake claude |
| 2026-12-10 | P3 Piper TTS with instant stop | builder | ~30m | 1–2 days | Sentence streaming, callback-stream mute (est. stop ~20 ms on MacBook; abort() alone took 105–130 ms), scripts/say.py, ADR 0007; 14 offline tests |
| 2026-12-10 | P5 Gemini adapter + persona router | builder | ~15m | 1–2 days | Secretary/PM personas + keyword router; GeminiLLM with propose-only create_task, total deadline + spoken fallback, per-call latency; offline tests with fake client; live smoke test run by the lead and passed (Secretary 1890 ms, PM 2879 ms); reviewer CHANGES → fixed (code writes the pre-approval sentence); re-review CHANGES → fixed (completion claims filtered per sentence on every reply, proposals only when asked for; ~15m more) |
| 2026-12-10 | P1 Mic → Silero VAD → faster-whisper → core events | lead (builder role) | ~70m | 2–3 days | Streaming VAD without torch; live mic test by lead → ASR benchmark on real voice: small.en on Apple GPU 19% WER, 4/4 calls, 315 ms (base: 44%, 3/4) |
| 2026-12-10 | P2+P4+P6 live app: one event queue, mic/keyboard/voice wired to core, late-reply drop, background STT, Gemini busy retry, text mode | lead (builder role) | ~75m | 3–4 days | 244 tests, 22 evals; live text-mode run on Gemini: propose → approve → undo, PM answer |
| 2026-12-10 | P11 Speech filter polish (review P5 #1–4) | builder | ~15m | 0.5–1 day | Neutral reply for note requests; promises and "we've" claims filtered, honest recall kept; repeated offer sentence dropped; 'track' accepted as task request, prompt and gate use the same words |
| 2026-12-10 | P11 fixes after review (CHANGES) | builder | ~15m | 0.5 day | 'I'll note/remind/mark/follow up/update' introductions kept (must-keep tests); neutral reply when no task was asked; 'jot down that'/'remember that' are note requests; model's own approval question removed |
| 2026-12-10 | P12 from live test: voice approval, trailing name without comma, no invented meeting facts | lead (builder role) | ~30m | 1 day | 8 new evals (30 total), 396 tests; live Gemini: 'I have not heard the agenda yet' |
| 2026-12-10 | P14 Local LLM (Ollama) first, Gemini fallback, `make llm` benchmark | builder | ~10m | 1–2 days | OllamaLLM + shared llm_common + FallbackLLM; offline tests with fake HTTP; live on installed qwen2.5:7b 11/12, p50 1.2 s; candidate models not pulled yet, default provisional; found MLX gemma4:12b rejects structured output; ADR 0013 |
| 2026-12-10 | P9 web UI: live transcript, state orb, approval cards, undo, tasks, measurements; SSE server (stdlib) | lead (builder role) | ~45m | 2–3 days | 433 tests; checked in Chrome: approve/undo from the page, reload restores state, no console errors |
| 2026-12-10 | P16 default local model qwen3.5:4b from make llm (11/12, 865 ms) | lead | ~10m | 0.5 day | measured 0.8b/2b/4b |
| 2026-12-10 | P17 Kokoro-82M voice (kokoro-onnx int8) default, Piper kept, live engine/voice switch + preview in web UI | lead (builder role) | ~35m | 1–2 days | measured int8 240–500 ms/sentence; live switch checked via UI |
| 2026-12-10 | E11 check.py hardening: per-step timeout, no crash, no stale report, pasteable ids, dirty incl. untracked | lead | ~15m | 0.5 day | 5 new tests |
| 2026-12-10 | P7 meeting summary: voice/button/'/m'/key M; model gives decisions + open questions (≤3 spoken sentences), action items from the approval log (never invented); panel in the page; <session>-summary.md; owners in action items wait for an owner field in the task tool (not guessed from model text) | lead | ~50m | 1 day | evals caught 2 false triggers ('what did we decide about X', 'in 10 minutes') |
| 2026-12-10 | P19 speaker mode: echo guard (90th-percentile coupling, ratio 1.5 from replayed echo), Stop button, own-voice filter, device line + --mic/--speaker/--speaker-mode | lead | ~50m | 1–2 days | live: no self-interruptions, barge-in at normal voice |
