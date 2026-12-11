# CLAUDE.md — shared context for humans and agents

This file is the single source of truth for how work happens in this repo.
Every agent (and every human teammate) reads it before starting. If a rule here
conflicts with something said in chat, **this file wins** — update it instead
of relying on chat.

## What we are building

**Red Water** — an AI meeting participant that:

1. **Speaks only when called** — by name ("Red Water, …") or by button. Otherwise silent.
2. **Stops when interrupted** — if a human speaks while it is talking, audio stops immediately.
3. **Asks approval before any action** — propose → approve/reject → undo. Actions use **mock tools only**.

Plus: a short meeting summary, persona routing ("souls": Secretary = fast, PM/PO = deep),
and simple measurements (latency, reliability). **Target: Mac only, but keep it Raspberry Pi
friendly** (no macOS-only code; small models). **Product LLM: local first** — a small model on Ollama
(`qwen3.5:4b`, measured with `make llm`), with Gemini `gemini-3.5-flash-lite` as the fallback.
Repo is public since 2026-12-11 (the Red Water team asked for it); still no secrets, no brief. See ADR 0006 and 0013.

These three behaviours are **product invariants**. Any change that could break one
must come with a test or eval that proves it still holds.

## Repo map

| Path | What lives there |
|---|---|
| `CLAUDE.md` | Rules (this file). `AGENTS.md` points here for non-Claude tools. |
| `docs/tasks.md` | Task board. Single place to see who is doing what. |
| `docs/decisions/` | Decision log (ADRs). One file per decision, never rewritten — superseded instead. |
| `docs/handoff.md` | Current state + next steps. Updated at the end of every work session. |
| `docs/worklog.md` | Log of tasks done, by whom (human/agent role), time taken. Evidence for "a week in a day". |
| `docs/reviews/` | Reviewer verdicts, one file per task (`<task-id>.md`); `INDEX.md` = all rounds at a glance. |
| `docs/agent-runs/` | Record of every agent run: readable transcript (`.md`) + full trace (`.jsonl`). |
| `src/redwater/` | Product code (Python). |
| `tests/` | Unit/integration tests (pytest). |
| `evals/` | Behaviour evals for the invariants (wake, interrupt, approval) + latency. |
| `scripts/` | Dev automation (worktrees, overnight run, etc.). |
| `reports/` | Generated reports (overnight runs, eval results). |
| `.claude/agents/` | Agent role definitions (planner, builder, tester, reviewer). |

## The team (roles)

Defined in `.claude/agents/`. Why these roles and models: `docs/decisions/0003-agent-roles.md`.

| Role | Job | Model | May change |
|---|---|---|---|
| **human (lead)** | Sets goals, resolves conflicts, approves, merges to `main` | — | anything |
| **planner** | Goal → small tasks with acceptance criteria and parallel lanes | Opus | `docs/tasks.md`, new ADRs, handoff "Next up" |
| **builder** | Builds one task in its own worktree, with tests, `make check` green | Sonnet | its task's code, tests, worklog line (status via `scripts/task.py`) |
| **tester** | Tries to break the work; tests and evals for the invariants | Sonnet | `tests/`, `evals/` only |
| **reviewer** | Independent APPROVE / CHANGES verdict before merge | Opus | `docs/reviews/<task-id>.md` only |

Flow per task: **planner → builder → tester → reviewer → human merges.**
Run a role with `scripts/agent.py run <role> <ID> "<prompt>"` so the run is recorded for review and the demo.

## Commands

```bash
make setup    # install deps (uv)
make check    # lint + format + tests + evals — THE gate. Must pass before any handoff.
              # Summary in reports/check-latest.md; agents read reports/check-latest.json.
              # Each step times out after REDWATER_CHECK_TIMEOUT seconds (default 300) -> FAIL.
make test     # tests only
make run      # run Red Water live: mic + voice + model, opens the web page (use headphones)
              # uv run python -m redwater --text --mute   -> type the meeting, replies on screen
make asr      # rank speech-to-text models on saved voice clips -> reports/asr-latest.md
make llm      # rank local models (Ollama) on Red Water's requests -> reports/llm-latest.md

make metrics  # session logs + latest eval run -> reports/metrics-latest.md

uv run python scripts/listen.py                               # live mic check (Ctrl-C to stop)
uv run python scripts/listen.py --save private/stt-clips      # also save each utterance for `make asr`

scripts/task.py start <ID>   # claim a task: branch + worktree in ../must-anion-wt/<ID> + board row
scripts/task.py list         # task worktrees and their status
scripts/task.py review <ID>  # builder: doing -> review
scripts/task.py merge <ID>   # lead: needs APPROVE in docs/reviews/<ID>.md + make check; then cleans up

scripts/agent.py run <role> <ID> "<prompt>"   # run an agent; full record in docs/agent-runs/<ID>/
scripts/agent.py index                         # refresh docs/reviews/INDEX.md (all review rounds)

make overnight                                # unattended run of docs/overnight-queue.md until 07:00,
                                              # $15 cap; never merges/pushes. Report: reports/overnight-latest.md
uv run python scripts/overnight.py --dry-run  # show tonight's plan; --until 06:30 --budget 10 --only P7,P8
```

## Working rules (agents and humans)

1. **Start** by reading `docs/handoff.md` and `docs/tasks.md`.
2. **Claim a task** with `scripts/task.py start <ID>`. Task **status** changes only through
   `scripts/task.py` (start / review / merge), which commits the board on `main`. Never edit
   `docs/tasks.md` on a task branch — parallel branches would conflict on it.
3. **One task = one branch = one git worktree** (`../must-anion-wt/<task-id>`, made by the script). A task's worktree
   belongs to that task: its roles work in it **one at a time**, in the order builder → tester →
   reviewer. Never edit a different task's worktree. Never commit directly to `main` except for
   docs-only bookkeeping (claiming tasks, status changes).
4. **Stay in scope.** If the task grows, split it into a new task row instead of expanding.
5. **Self-check:** run `make check` before marking a task `review`. Paste the result summary into
   the task's PR/commit message.
6. **Decisions:** any choice another person would ask "why?" about gets an ADR in `docs/decisions/`
   (copy `0000-template.md`, next number).
7. **Finish:** the **builder** appends the task's line to `docs/worklog.md`; the **tester** records
   work in its hand-off reply; the **reviewer** writes and commits `docs/reviews/<task-id>.md`. The
   **lead** updates `docs/handoff.md` after merging.
8. **No secrets** in the repo. Keys go in `.env` (gitignored); document names in `.env.example`.
9. **Mock tools only.** Never connect to real company systems, calendars, email, or ticketing.
10. **No employer or non-public company material** in the repo. The private trial brief stays
    outside git (`private/` is gitignored).

## Task status values

`todo` → `doing` → `review` → `done` (or `blocked` with a reason).

## Definition of done

- `make check` passes.
- New behaviour has a test or eval.
- Docs touched if behaviour, commands or decisions changed.
- Reviewer role (or the human) has approved.

## Code conventions

- Python 3.11 (matches Raspberry Pi OS Bookworm). Managed with `uv`.
- `ruff` for lint + format. Type hints on public functions.
- Small modules with clear boundaries: `audio`, `stt`, `wake`, `llm`, `tts`, `personas`, `tools`, `ui`, `metrics`.
- Every external service sits behind an interface with a fake implementation, so tests and evals
  run offline and fast.
