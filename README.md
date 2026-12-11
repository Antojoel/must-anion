# Red Water

An AI meeting speaker that **speaks only when called**, **stops when interrupted**, and **asks for
approval before taking any action**. It was built in two days by one person working with a team of
AI agents (planner, builder, tester, reviewer), each in its own git worktree, all checked by one command.

Everything runs on a Mac: speech-to-text, the language model and the voice are local and small enough
for a Raspberry Pi. Gemini is the only cloud part, and only as a fallback model.

## Run it (3 commands)

Works on macOS, Linux (incl. Raspberry Pi) and Windows, on CPU, NVIDIA GPU (CUDA) or Apple Silicon.
You need [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com).

```bash
uv run python -m redwater.doctor --apply   # checks this machine, picks model / speech / voice, pulls the model
make run                                    # mic + voice + model; opens http://127.0.0.1:8765
```

The doctor shows what it found (OS, CPU, RAM, GPU, Ollama, mic and speaker), what it suggests and
why, and the install command for anything missing on your OS. It writes only those settings to
`.env`, keeps any value you already set, and never touches keys.

| | Install the tools | Run |
|---|---|---|
| **macOS** | `brew install uv ollama` | `make run` |
| **Linux / Raspberry Pi** | `curl -LsSf https://astral.sh/uv/install.sh \| sh`, `curl -fsSL https://ollama.com/install.sh \| sh`, `sudo apt install libportaudio2` | `make run` |
| **Windows** (PowerShell) | `winget install astral-sh.uv Ollama.Ollama` | `uv run python -m redwater` |

Without `make` (e.g. Windows): `uv sync` instead of `make setup`, `uv run python scripts/check.py`
instead of `make check`, and `uv run python -m redwater` instead of `make run`. An NVIDIA GPU is
used for speech-to-text when the CUDA libraries are installed; otherwise the CPU is used.

The first `make run` downloads the speech-to-text model (Whisper `small.en`) and the voice (Kokoro).

- **Earphones:** Red Water uses the Mac's mic and speaker directly.
- **Laptop speakers:** speaker mode. Click **🎙 Use this page as mic + speaker** in the web page, so
  that the browser's echo canceller removes Red Water's own voice from the mic (Chrome; ADR 0018).
- **No mic, no speaker, no network:**
  `uv run python -m redwater --text --mute --offline`. Type the meeting, and the replies appear on screen.

Optional: copy `.env.example` to `.env` and add a `GEMINI_API_KEY` to use Gemini as the fallback
when the local model fails. Never commit `.env`. Every other setting (`REDWATER_LOCAL_MODEL`,
`OLLAMA_HOST`, `REDWATER_STT_MODEL`, `REDWATER_TTS_ENGINE`, `REDWATER_KOKORO_VOICE`, …) is
documented in `.env.example`; empty means the default.

## Try it

| Say | What happens |
|---|---|
| "We agreed to ship the beta on Friday." | Nothing. It is not being called. |
| "Red Water, add a task to book the venue." → "Go ahead." | It proposes the task, waits for approval, then does it. **Undo** in the page reverts it. |
| "Red Water, as PM, what are the risks of shipping on Friday?" | The PM/PO persona gives a deeper answer with a recommendation. Talk over it and it stops. |
| "Red Water, summarise the meeting." (or the **Summary** button) | Two sentences plus the action items, also saved under `reports/sessions/`. |

Keys in the page: **A** approve · **R** reject · **U** undo · **S** stop · **M** summary.
Mock tools only: nothing is sent to a real calendar, email or ticket system.

## Measurements

`make metrics` writes `reports/metrics-latest.md` from the session logs and the latest eval run.
On 2026-12-11, from 9 live sessions:

| Measurement | Value |
|---|---|
| Reply latency (transcript → reply ready) | p50 1.4 s · p95 3.4 s (n=21) |
| Stop when interrupted (stop → silent) | p50 30 ms (n=2; 3 more interruptions not timed); speaker mode: see ADR 0018 |
| Wake accuracy (scripted wake scenarios) | 100% (17/17) |
| Evals (invariants as scenarios) | 100% (41/41) |

`make llm` ranks local models on Red Water's own requests, and `make asr` ranks speech-to-text models
on recorded voice clips. The defaults were picked from those reports (ADRs 0007, 0013, 0014).

## How the one-person team works

```
lead (human) ── goals, approves, merges
   │
   ├─ planner  (Opus)    goal → task rows with acceptance criteria        docs/tasks.md
   ├─ builder  (Sonnet)  one task, one branch, one worktree               ../must-anion-wt/<ID>
   ├─ tester   (Sonnet)  tries to break it: tests + evals                 tests/, evals/
   └─ reviewer (Opus)    independent APPROVE / CHANGES                    docs/reviews/<ID>.md
                     │
          make check (lint + format + tests + evals) is the gate for every hand-off and merge
```

- **Shared context lives in the repo, not in chat:** [`CLAUDE.md`](CLAUDE.md) (rules),
  [`docs/tasks.md`](docs/tasks.md) (board + acceptance criteria), [`docs/decisions/`](docs/decisions/)
  (why), [`docs/handoff.md`](docs/handoff.md) (where we are), [`docs/worklog.md`](docs/worklog.md)
  (who did what, how fast, against a legacy estimate).
- **Every agent run is recorded:** [`docs/agent-runs/`](docs/agent-runs/) (readable transcript + full trace),
  and [`docs/reviews/INDEX.md`](docs/reviews/INDEX.md) lists every review round (CHANGES → APPROVE).
- **Tasks:** `scripts/task.py start <ID>` claims a task and creates its branch and worktree.
  `scripts/task.py merge <ID>` merges only if the last review says APPROVE and `make check` passes on the result.
- **Agents:** `scripts/agent.py run <role> <ID> "<prompt>"` runs a role and records the run. A review:
  `scripts/agent.py run reviewer <ID> "Review <ID>"` writes its verdict to `docs/reviews/<ID>.md`.
- **Overnight:** `make overnight` works through [`docs/overnight-queue.md`](docs/overnight-queue.md)
  unattended (build → review → check, with a time and money cap) and never merges or pushes. The
  morning report is in `reports/overnight-latest.md`.

Diagram: [`docs/diagram.md`](docs/diagram.md). Tools and costs: [`docs/what-you-used.md`](docs/what-you-used.md).

## Commands

```bash
make check      # THE gate: lint + format + tests + evals -> reports/check-latest.md
make test       # tests only
make run        # Red Water live
make metrics    # measurements -> reports/metrics-latest.md
make llm        # rank local models -> reports/llm-latest.md
make asr        # rank speech-to-text models on private/stt-clips -> reports/asr-latest.md
make overnight  # unattended queue (see above)
uv run python scripts/listen.py   # live mic check
```

Raspberry Pi: the code has no macOS-only parts, and every model has a smaller setting for a Pi
(`--voice piper`, `qwen3.5:2b`, Whisper on cpu). It has not been run on a Pi yet (P10).

## Where to start reading

1. [`CLAUDE.md`](CLAUDE.md): the rules every human and agent follows.
2. [`docs/handoff.md`](docs/handoff.md): current state and next steps.
3. `src/redwater/core.py`: the three invariants as a pure event machine, and
   `evals/scenarios/` for how they are tested.
