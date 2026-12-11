# What I used

Rough numbers. Agent costs are the API-equivalent figures Claude Code reports for each recorded run
(`docs/agent-runs/`, 49 runs up to 2026-12-11 midday). They were covered by the Claude Pro
subscription, not billed separately.

| Group | Tool / API | Plan | What I used it for | Rough cost |
|---|---|---|---|---|
| Top-tier plans | — | — | Not needed: everything below fit a Pro subscription and free local models | — |
| Cost-efficient plans | **Claude Code**, Claude Opus | Claude Pro | Lead session that drove the work. Reviewer agent: independent APPROVE / CHANGES verdicts (46 review runs, 38 with cost records) | Pro subscription; reviews ≈ $15 API-equivalent |
| Cost-efficient plans | **Claude Code**, Claude Sonnet | Claude Pro (same) | Builder agents writing code and tests in their own worktrees (11 runs), incl. the overnight run | ≈ $5 API-equivalent |
| Cost-efficient plans | **Overnight run** (`make overnight`, Claude Code headless) | Claude Pro (same) | Unattended build → review → check. It made P8 and P13 ready, then stopped at the Pro plan's 5-hour usage limit | ≈ $2.50–2.80, part of the two rows above (builder + reviewer) |
| Free / local | **Google Gemini API**, `gemini-3.5-flash-lite` | Free tier (cloud) | Fallback model when the local one fails or is missing; one engine in the `make asr` comparison | ≈ $0 |
| Free / local | **Ollama** + `qwen3.5:4b` | Free | Red Water's model (Secretary + PM/PO personas). Picked by `make llm`: 11/12 cases, p50 865 ms | $0 |
| Free / local | **faster-whisper** `small.en` + **Silero VAD** | Free | Speech-to-text and voice activity. Picked by `make asr`: 19% word error vs 44% for `base` | $0 |
| Free / local | **Kokoro-82M** (kokoro-onnx), **Piper** | Free | Red Water's voice. Kokoro sounds natural; Piper is fastest (for a Pi) | $0 |
| Free / local | **Chrome** (WebRTC echo cancellation) | Free | Speaker mode: the page is the mic + speaker, so Red Water does not hear itself (ADR 0018) | $0 |
| Free / local | Python 3.11, **uv**, **ruff**, **pytest**, git worktrees, GitHub (private repo) | Free | Packaging, lint/format, about 670 tests + 41 evals behind `make check`, one worktree per task | $0 |

**Total, roughly:** a Claude Pro subscription. About $20 of agent work at API prices, and the product costs nothing to run.

## Why these tools

- **Claude Code:** one tool covers the lead session, headless agents (`claude -p --agent <role>`),
  per-role tool limits and a budget cap per run, which is everything the one-person team needs
  (ADR 0001, 0003).
- **Opus reviews, Sonnet builds:** reviews caught real bugs before merge (an echoed "go ahead"
  could approve Red Water's own proposal; another web page could take over the speaker), and
  building is cheaper on Sonnet (ADR 0003).
- **Local first:** private, free, works offline and fits a Pi. Gemini is only the fallback
  (ADR 0006, 0013).
- **Measured, not guessed:** `make llm`, `make asr` and `make metrics` rank and report on Red
  Water's own prompts, voice clips and sessions (ADR 0007, 0013, 0014, 0017).
- **What it taught about limits:** on Pro, agents share the 5-hour usage window with the lead
  session, and the overnight run stopped there. Larger runs would need Max or API billing.
