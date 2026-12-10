# Overnight queue

`make overnight` works through these tasks in order (see `scripts/overnight.py`). Each section is
`## <ID> — <title>`, then optional `minutes:` / `budget_usd:` lines (limits for **each agent
run**), then the builder's prompt. The runner adds the unattended-run rules to every prompt.
The lead edits this file on `main` before starting a night; finished tasks are skipped.

## P7 — Meeting summary
minutes: 45
Build P7. "Red Water, summarise the meeting" (and a Summary button in the web page, and `/m` in
the terminal) gives a short spoken summary and a full one on screen: decisions, action items with
owners (actions proposed/approved/done count; mention undone ones), open questions. Use the
current persona's LLM (core stays pure: the LLM call goes through the existing interface, with a
fake in tests). The summary is also written at the end of the session to
reports/sessions/<id>-summary.md. Spoken part at most 3 sentences. Invariants: it speaks only
because it was called; barge-in stops it like any reply. Tests + one eval.

## P8 — Measurements report
Build P8. `make metrics` (scripts/metrics.py) reads reports/sessions/*.jsonl and the latest eval
run and writes reports/metrics-latest.md: reply latency p50/p95 per persona and model,
interruption stop time p50/max, wake accuracy (from the wake evals: calls answered, chatter
ignored), approval flow counts (proposed/approved/rejected/undone), eval pass rate, dropped late
replies. Pure functions with tests on small fixture logs; no live devices.

## P13 — Voice/wake polish
Build P13 exactly as its row in docs/tasks.md says (review P12 follow-ups). Add a test for each
listed phrase. Do not loosen existing wake/approval tests.

## P15 — LLM hardening
Build P15 exactly as its row in docs/tasks.md says (review P14 follow-ups). Tests with the fake
transport only; no live model calls in tests.

## P18 — Voice follow-ups
Build P18 exactly as its row in docs/tasks.md says (review P17 follow-ups). No real downloads in
tests (fake the opener). For the Piper latency number, measure locally only if the model file is
present; otherwise leave a TODO line for the lead.

## E9 — Path guard for agent roles
Build E9 exactly as its row in docs/tasks.md says. Prefer a PreToolUse hook script in
.claude/hooks/ that reads the role from the agent run and refuses Edit/Write outside the role's
paths; test the script directly with sample hook payloads.

## E10 — task.py hardening
Build E10 exactly as its row in docs/tasks.md says (review follow-ups). Tests in temp git repos,
as the existing tests do.

## E7 — Setup diagram (draft)
minutes: 25
Build E7 as a draft for the lead: docs/diagram.md with two Mermaid diagrams. (1) The agent team:
lead → planner → builder → tester → reviewer → lead merges, with the worktrees, `make check`
gate, docs/reviews, docs/agent-runs, and the overnight run. (2) Red Water at run time: mic →
segmenter → Whisper → core (wake / persona router / approval) → LLM (local Qwen, Gemini fallback)
→ TTS (Kokoro/Piper) → speaker, with barge-in stop, the web page and the mock tools. Read the
code to get names right. Keep each diagram readable on one screen.

## E8 — README handoff (draft)
minutes: 25
Build E8 as a draft for the lead: rewrite README.md so a new person goes from clone to a running
Red Water in at most 3 commands (`make setup`, the model pulls, `make run`), then a short "what
it does" with the three invariants, "how we work" (agent roles, task flow, make check, overnight
run, where the evidence is), and links to docs/decisions, docs/diagram.md if present. Every
command you write must exist in the Makefile or scripts/. Keep it under 150 lines.
