# Task board

Rules: claim with `scripts/task.py start <ID>`; statuses change only through `scripts/task.py` (committed on `main`). One task = one branch/worktree.
Status: `todo` · `doing` · `review` · `done` · `blocked (reason)`.
Owner: `human`, `lead` (human driving a main Claude Code session), or an agent role (`planner`, `builder`, `tester`, `reviewer`), optionally `builder-2` etc. for parallel runs.
Every task needs acceptance criteria in the **Acceptance criteria** section at the bottom before a builder picks it up.

## Part 1 — Agent environment (60%)

| ID | Task | Owner | Status | Branch |
|---|---|---|---|---|
| E1 | Repo skeleton, CLAUDE.md, ADRs, task board, handoff, worklog | human | done | main |
| E2 | Agent role definitions in `.claude/agents/` (planner, builder, tester, reviewer) | lead | done | task/E2-agent-roles (merged) |
| E3 | Worktree script: create/list/remove a worktree per task | lead | done | task/E3-worktree-script (merged) |
| E4 | `make check` gate: ruff + pytest + evals, with a summary output | lead | done | task/E4-check-summary (merged) |
| E5 | Eval harness skeleton (`evals/`) with fakes for STT/LLM/TTS | lead | done | task/E5-eval-harness (merged) |
| E6 | Overnight run script (headless) + morning report in `reports/` | builder | done | task/E6-overnight-run-script (merged) |
| E7 | One-page setup diagram | builder | done | task/E7-one-page-setup (merged) |
| E8 | README handoff: clone → running in ≤3 commands | builder | done | task/E8-readme-handoff-clone (merged) |
| E9 | Path-guard hook: enforce each role's allowed paths (found in E2); add "Files you may change" to builder.md (review E2 #8) | | todo | |
| E10 | task.py hardening: auto `merge --abort` on crash/Ctrl-C or missing uv/make; `list` test checks branch; flush output; `start` hint suggests `claude --agent` only for real roles (review E3 notes A–B); agent.py: refuse non-planner runs without a worktree, Ctrl-C keeps a transcript, failure-path tests (review E12 #2,#4,#6); asr_bench: numeric clip sort past 99, label actual device after fallback (review P1) | | todo | |
| E11 | check.py hardening: per-step timeout, no stale report on crash, pytest-pasteable failure ids, dirty flag counts untracked (review E4 #1–4; #1–2 before E6) | builder | done | task/E11-check-py-hardening (merged) |
| E12 | Agent run logs + review index for the demo; worktrees in `../must-anion-wt/` | lead | done | task/E12-agent-run-logs (merged) |

## Part 2 — Red Water product (40%)

| ID | Task | Owner | Status | Branch |
|---|---|---|---|---|
| P1 | Audio pipeline: mic in, VAD, STT (faster-whisper) | lead | done | task/P1-audio-in (merged) |
| P2 | Wake logic: name match + push-to-talk; stays quiet otherwise — logic done in E5 (`core.strip_wake`); wire STT → `Heard`. Also: hyphen false trigger (E5 N1), trailing-name scenario | lead | done | task/P2-wake-logic-name (merged) |
| P3 | TTS (Piper) with cancellable playback | builder | done | task/P3-tts-piper (merged) |
| P4 | Barge-in: stop speaking when user talks — logic done in E5; wire VAD → `SpeechStarted`. Also: cancel a late model reply when a human starts talking (E5 #7); STT runs on the VAD thread, so move transcription off it (review P1 #6) | lead | done | delivered in task/P2-wake-logic-name (merged) |
| P5 | Persona router: Secretary (fast) vs PM/PO (deep) | builder | done | task/P5-gemini-personas (merged) |
| P6 | Mock tool + approve / reject / undo flow — logic + `MockTaskTool` done in E5; wire UI buttons → `Approve/Reject/Undo` | lead | done | delivered in task/P2-wake-logic-name (merged) |
| P7 | Meeting summary (decisions, actions, owners) | builder | done | task/P7-meeting-summary-decisions (merged) |
| P8 | Metrics: latency, interrupt stop time, wake accuracy, eval pass rate — also measure interruption stop latency (E5 #6) | builder | done | task/P8-metrics-latency-interrupt (merged) |
| P9 | Web UI: transcript, state, approval cards, summary, metrics | builder | done | task/P9-web-ui-transcript (merged) |
| P10 | Raspberry Pi deployment (bonus) — deferred by lead (ADR 0006); keep code Pi-friendly | lead | blocked (deferred) | |
| P11 | Speech filter polish: future-tense/'we've' promises, no repeated proposal sentence, neutral reply for 'note that…', 'track' counts as a task request (review P5 #1–4) | builder | done | task/P11-speech-filter-polish (merged) |
| P12 | From the lead's live test: questions ending with the name without a comma ('Should we ship on Friday Redwater?'); voice approval ('yes/go ahead' right after a proposal, 'Red Water, approve' any time, 'no/cancel', 'undo that'); Secretary must not invent meeting facts (agenda) | builder | done | task/P12-from-the-lead (merged) |
| P13 | Voice/wake polish (review P12 re-review): more object verbs ('rename/trust/see Red Water?'), 'Yeah, Red Water.' should respect the window, bare 'Don't.' rejects silently, negative cases as evals; summary phrasings (review P7 re-review): openers tell/make/write/'I want'/'I'd like', 'summarising'; live 2026-12-10: STT heard 'Redwater had a task to…' for 'add a task' (not a call) — accept common mishearings of add (had/at) after the name; live 2026-12-10: a pause after the name split 'Red water' / 'what you can do' (reply to the bare name, then dropped) — a bare 'Red Water' should arm the button (next utterance addressed) instead of answering | builder | done | task/P13-voice-wake-polish (merged) |
| P14 | Local LLM as primary (lead's decision): fastest good small model on Ollama, measured on Red Water's prompts; Gemini as fallback when the local model fails or is missing | builder | done | task/P14-local-llm-as (merged) |
| P15 | LLM: the Secretary prompt says it CAN propose tasks (approval needed) — live 2026-12-10 qwen3.5:4b answered 'I can't add tasks; I only take notes'; add an llm_cases.json case (rest split to P22) | builder | done | task/P15-llm-hardening-review (merged) |
| P22 | LLM hardening (review P14), split from P15: tests that prose / title-on-non-task never produce an action under lenient parsing; one shared time budget for local+fallback; detect no-schema models at warm-up; FallbackLLM.calls for metrics; privacy notes in .env.example (fallback sends transcript to Google; OLLAMA_HOST over plain HTTP) | | todo | |
| P23 | Any device: `python -m redwater.doctor` checks the machine (OS, CPU, RAM, NVIDIA/Apple GPU, Ollama, mic/speaker), suggests the right model/STT/voice and applies them (.env, ollama pull); NVIDIA CUDA for speech-to-text; Windows-safe check/agent scripts; install steps for Windows/Linux/Mac without make; tests on Linux (Docker) | builder | done | task/P23-any-device-python (merged) |
| P24 | Web UI redesign: a 'presence' orb (red ink in dark water) whose motion shows the state (listening / someone talking / thinking / speaking / interrupted), three-column layout (orb + controls, transcript, approvals + measurements), animated approval cards; system fonts, offline, reduced-motion respected, mobile layout | builder | done | task/P24-web-ui-redesign (merged) |
| P25 | Shortcut keys in the page become buttons too (A approve, R reject, U undo, S stop, M summary, / type): click = same action as the key (lead's request) | builder | done | task/P25-shortcut-keys-in (merged) |
| P16 | Default local model qwen3.5:4b (make llm: 11/12, p50 865 ms vs 2b 9/12, 472 ms; 0.8b 8/12) | builder | done | task/P16-default-local-model (merged) |
| P17 | Kokoro-82M voice (kokoro-onnx, no torch) as default TTS, Piper kept; engine + voice switchable live from the web UI; measured first-audio latency | builder | done | task/P17-kokoro-82m-voice (merged) |
| P18 | Voice follow-ups (review P17): checksum + .part cleanup for the Kokoro download, startup Piper-fallback test, measured Piper latency in ADR 0014; share `models/` across task worktrees (each new worktree re-downloaded Kokoro, live 2026-12-10) | | todo | |
| P19 | Speaker mode (no headphones): Red Water must not hear itself — echo guard (loudness gate learned from the playback; real echo cancellation moved to P20), Stop button, drop transcripts that repeat what it just said, barge-in needs real human speech over the echo; live test on laptop speakers | builder | done | task/P19-speaker-mode-no (merged) |
| P20 | Speaker mode with real echo cancellation — **browser as mic + speaker** (ADR 0018): page captures the mic with Chrome's echo canceller and streams 16 kHz to the server; TTS blocks play in the same tab; stop cuts page playback; headphone path unchanged; P19 guard kept as second layer. Measured 2026-12-10: echo median 0.20 → 0.0000, 'Wait' 5–6× the residual | builder | done | task/P20-speaker-mode-with (merged) |
| P21 | Wake: verb forms after the name without a comma ('Redwater as a PM analyzes …', 'Redwater analysing …'), found in the P20 acceptance run; no new false calls (evals) | builder | done | task/P21-wake-verb-forms (merged) |

## Deliverables

| ID | Task | Owner | Status | Branch |
|---|---|---|---|---|
| D1 | "What you used" table | builder | done | task/D1-what-you-used (merged) |
| D2 | Pitch / Loom recording | builder | done | task/D2-pitch-loom-recording (merged) |
| D3 | Repo access for the Red Water team — made public on their request (2026-12-11); audit first: no secrets/keys in history, brief not committed | human | done |  |

## Acceptance criteria

Written by the planner (or lead) before a task starts. Reviewers check against these.

Tasks that are `done` without a section below were accepted against their board row and the
reviewer's findings: see `docs/reviews/<ID>.md` and `docs/reviews/INDEX.md` (all rounds).
The overnight queue (`docs/overnight-queue.md`) carries the scope of each queued task as its prompt.

### E7 — One-page setup diagram
- One page (`docs/diagram.md`, Mermaid, renders on GitHub): human lead, the four roles + models,
  worktrees, `make check`, overnight run, shared context files (CLAUDE.md, board, ADRs, handoff,
  reviews, agent-runs), and the Red Water runtime (mic/page → VAD/STT → core → LLM / tools → TTS).
- Linked from the README. Matches the code (names of scripts and files are real).

### E8 — README handoff
- Clone → running in ≤ 3 commands on a Mac (`make setup`, `ollama pull`, `make run`), plus the
  `--text --mute` no-hardware path. Lists prerequisites, `.env.example` keys, and where to start reading.
- A newcomer finds: what Red Water does (3 invariants), how the agent team works, how to run
  `make check`, the overnight run and a review. Every command in it was run once before merge.

### E9 — Path guard
- A hook (or wrapper check) refuses edits outside each role's allowed paths (tester: `tests/`,
  `evals/`; reviewer: `docs/reviews/<ID>.md`; builder: its worktree); `builder.md` lists its files.
- Tests prove a refused write and an allowed write per role. `make check` passes.

### E10 — task.py / agent.py hardening
- The items listed in the row, each with a test (crash/Ctrl-C during merge leaves no half-merge;
  agent.py refuses non-planner runs without a worktree; Ctrl-C keeps a transcript). `make check` passes.

### P15 — Secretary can propose tasks
- The Secretary prompt says it can propose tasks (they need approval) and must not refuse a task
  request; an `evals/llm_cases.json` case "add a task to book a venue" expects a `create_task`
  proposal; a unit test checks the prompt says so. `make llm` still ranks `qwen3.5:4b` ≥ 11/12.

### P25 — Shortcut keys as buttons
- Each key in the shortcut list is a real button that does exactly what the key does (one shared
  function); keys keep working; buttons are keyboard-focusable with a visible focus and an
  accessible name; a test checks every shortcut has a button. `make check` passes.

### P24 — Web UI redesign
- Same page, same element ids and commands (every existing test passes); no external fonts or scripts.
- The orb shows each state distinctly; an interruption is visible as it happens; motion is off
  under `prefers-reduced-motion`; keyboard focus visible; usable at 375 px wide.
- Approve / Reject / Undo, Ask, Stop, Summary, voice and page-audio controls all still work (live check).

### P23 — Any device: check, suggest, apply
- `uv run python -m redwater.doctor` prints what it found (OS, arch, CPU cores, RAM, GPU, Ollama
  and its models, audio devices) and a suggestion per setting with the reason; `--apply` writes only
  the suggested non-secret keys to `.env` (keeps the rest, never touches keys) and pulls the model if
  Ollama is there; it never installs system software itself — it prints the command per OS.
- Speech-to-text uses CUDA when an NVIDIA GPU is usable, else CPU; the Mac path is unchanged.
- `scripts/check.py` and `scripts/agent.py` run on Windows (no `os.killpg` there).
- README: install on macOS / Linux / Windows, with and without `make`.
- Tests for detection rules (fake machine profiles) and `.env` merging; `make check` passes on
  macOS and in a Linux container.

### P22 — LLM hardening (split from P15)
- The items listed in the row, each with a test. `make check` passes.

### P18 — Voice follow-ups
- Kokoro download verified by checksum, `.part` files cleaned on failure; startup falls back to
  Piper when Kokoro is missing (tested); Piper latency measured in ADR 0014; one `models/` shared
  by all task worktrees (no second download). `make check` passes.

### D1 — "What you used" table
- `docs/what-you-used.md` with the brief's groups (top-tier / cost-efficient / free-local), plan,
  use and rough cost per tool, from the agent-run records; one line on why each tool. Linked from README.

### D2 — Pitch (≈10 min)
- Script in `docs/pitch.md`: the one-person team and shared context, why a week in a day (worklog,
  review rounds), what surprised us and what didn't work (echo cancellation attempts, usage limit),
  and a live demo of the three invariants + summary + personas. Recorded (Loom) or given live.

### D3 — Repo access
- No secrets in history (`git log -p | grep` for keys clean) and the brief never committed; then
  access as the Red Water team asks (they asked for public, 2026-12-11).

### P21 — Wake: verb forms after the name
- "Redwater analyzes / analyses / analysing …" and "Redwater as a PM analyzes …" without a comma are
  calls; "Red Water analysis …", "Red Water as a PM tool …" stay silent (unit tests + eval).
- `make check` passes.

### P20 — Speaker mode via the browser's echo canceller (ADR 0018)
- Speaker mode on: the web page is the audio device. Mic via `getUserMedia` with
  `echoCancellation: true`, 16 kHz frames to the server into the existing VAD/Segmenter/STT path.
- Every TTS block (Kokoro and Piper) plays in the same tab; the page reports finished; barge-in /
  Stop button / key S cut page playback immediately and still count as interruptions.
- Speaker mode off (headphones): unchanged — the Mac's mic and speaker, all existing tests pass.
- Page shows clearly when it is the mic (and asks for permission); reconnect after a page reload works.
- Tests: fake page client (frames in, blocks out) covering speech → Heard, barge-in → stop sent,
  playback finished → PlaybackFinished; `make check` passes.
- Live test on laptop speakers: normal-voice "Wait" stops it in ≥ 9/10 tries; ≤ 1 self-interruption
  in 10 long answers; stop latency recorded in the session log.

### E2 — Agent roles
- `.claude/agents/` has planner, builder, tester, reviewer, each with name, description, tools, model.
- Models: planner + reviewer = Opus; builder + tester = Sonnet.
- Each role reads `CLAUDE.md` first, states the paths it may change, and defines its hand-off.
- Role rules do not contradict `CLAUDE.md`.
- `CLAUDE.md` lists the roles and the per-task flow; ADR 0003 records why.
- A test fails `make check` if a role file is missing or gains a forbidden tool.

### E3 — Task worktree script
- `scripts/task.py start <ID>` creates branch `task/<ID>-<slug>` from `main` and worktree
  `../must-anion-wt/<ID>` (changed in E12; first `../redwater-wt/`), installs deps there, and claims the row on the board (owner, `doing`, branch).
- Refuses unknown task IDs, tasks already `doing`/`review`/`done`, and an existing worktree.
- `scripts/task.py list` shows each task worktree with its branch and board status.
- `scripts/task.py review <ID>` sets the row to `review` (usable from inside the task worktree).
- `scripts/task.py merge <ID>` (lead only) merges only if `docs/reviews/<ID>.md` on the branch ends
  in an APPROVE verdict and `make check` passes; then marks `done`, removes worktree and branch.
- Board edits happen only on `main` (commit touches `docs/tasks.md` only), so parallel task branches
  never conflict on the board. `docs/worklog.md` uses git's union merge so parallel appends don't conflict.
- Tests run the script against a temporary git repo; `make check` passes.


### E4 — `make check` gate with summary output
- `make check` runs lint, format check, tests and evals; **every step runs** even if an earlier one
  fails, and the exit code is non-zero if any step fails.
- Prints a summary table: step, PASS/FAIL, duration, counts (passed/failed/skipped), and the
  names of failing tests.
- Writes `reports/check-latest.json` (machine-readable: timestamp, branch, commit, dirty flag,
  per-step results) and `reports/check-latest.md` (human-readable), for agents and the overnight run.
- Tests cover a passing run, a failing run, failing test names, and the report files.
- `scripts/task.py merge` keeps working (it relies on the `make check` exit code).

### E5 — Eval harness with fakes + invariant evals
- Interfaces for LLM, TTS, tools and clock (`src/redwater/interfaces.py`) with offline fakes
  (`src/redwater/fakes.py`): fake clock, scripted LLM with configurable latency, TTS that records
  and can be stopped. A mock task tool with undo (`src/redwater/tools.py`) — no real systems.
- A minimal core (`src/redwater/core.py`): pure event → behaviour logic enforcing the three
  invariants (wake by name at the start of an utterance or by button; stop on human speech while
  speaking; actions only run after approval, with reject and undo). P2/P4/P6 later wire audio/LLM to it.
- Scenario evals as data files in `evals/scenarios/*.json` (events + expectations), run by
  `src/redwater/scenario.py`; unknown event or expectation types are errors, never silent passes.
- At least 10 scenarios covering all three invariants, incl. false-trigger and double-approve cases;
  response delay is recorded and checked.
- All offline, `make check` runs them in seconds and passes.

### E12 — Agent run logs + review index (for the demo)
- `scripts/agent.py run <role> <ID> "<prompt>"` runs `claude -p --agent <role>` in the task's
  worktree with that role's allowed tools, and records the run in `docs/agent-runs/<ID>/NN-<role>.{md,jsonl}`:
  the full trace (every tool call) and a readable transcript (role, time, duration, cost, prompt,
  tool calls, final reply). Records are committed on `main` (bookkeeping), never on the task branch,
  so they don't break the review-commit rule.
- The 8 reviewer outputs from E2–E5 are imported (marked as final-reply-only).
- `scripts/agent.py index` writes `docs/reviews/INDEX.md`: per task, the review rounds and verdicts
  (e.g. CHANGES → CHANGES → APPROVE) with links to reviews and run records; `run` refreshes it.
- Task worktrees live in `../<repo-name>-wt/<ID>` (here `../must-anion-wt/`), not `../redwater-wt/`.
- Tests use a fake `claude` command (no API calls); `make check` passes.

### P5 — Gemini adapter + persona router (Secretary / PM-PO)
- `src/redwater/personas.py`: two personas with their own system prompts — **Secretary** (fast,
  1–2 spoken sentences, notes/recall/quick answers) and **PM/PO** (deeper: business insight, options,
  a clear recommendation/proposal; still spoken-length, ≤ 6 sentences). A deterministic router picks
  one per request (deep signals like analyse/research/strategy/proposal/risks/compare/"should we" →
  PM; explicit "as PM"/"as secretary" overrides; default Secretary). Unit-tested.
- `src/redwater/gemini_llm.py`: `GeminiLLM` implements the `LLM` interface with `google-genai`,
  models from `.env` (`REDWATER_FAST_MODEL`/`REDWATER_DEEP_MODEL`, default `gemini-3.5-flash-lite`),
  recent transcript as context, and structured output so it can **propose** a `create_task` action
  (never execute). `Reply` carries which persona answered.
- Errors/timeouts never crash: a short spoken fallback reply. Records model latency per call.
- Offline tests with an injected fake client; an optional live smoke test runs only when
  `GEMINI_API_KEY` is set **and** `REDWATER_LIVE=1` (skipped otherwise).
- No new dependencies (already on main). `make check` passes.

### P3 — Text-to-speech with instant stop
- `src/redwater/tts_piper.py`: `PiperTTS` implements the `TTS` interface: small Piper voice
  (`REDWATER_TTS_VOICE`, default `en_US-lessac-low`, downloaded to `models/` on first use — gitignored),
  playback through `sounddevice` in short blocks so `stop()` halts audio within ~100 ms.
- Speaks sentence by sentence (first sentence starts while the rest is synthesised) to cut delay.
- Exposes `speaking`, an `on_finished` callback (→ `PlaybackFinished`), and the last stop latency (ms).
- Tests with a fake synthesiser and fake audio sink: stop mid-speech, finished callback, sentence
  streaming, stop latency recorded. `scripts/say.py "text"` speaks on the Mac for a manual check.
- Pi-friendly (no macOS-only APIs). No new dependencies. `make check` passes.

### P1 — Microphone, voice activity, speech-to-text
- `src/redwater/audio_in.py`: 16 kHz mono mic stream via `sounddevice`; Silero VAD (bundled with
  faster-whisper, no torch); emits `SpeechStarted` as soon as speech begins (for barge-in) and
  `Heard(text)` after end of speech, transcribed with faster-whisper (`REDWATER_STT_MODEL`, default `base`).
- Measures and exposes STT time per utterance.
- Tests with recorded/synthetic audio arrays and a fake transcriber (no mic needed);
  `scripts/listen.py` prints events live from the Mac mic for a manual check.
- Pi-friendly; `make check` passes.
- **Added 2026-12-10 after the lead's live mic test:** the default STT model is chosen by measurement
  on real voice: `small.en` (19% WER, 4/4 calls vs `base` 44%, 3/4), on the Apple GPU (`mps`, ~315 ms)
  when available, else CPU (Pi). Hotword bias off by default (measured: no gain for small.en).
- **ASR monitoring:** `make asr` replays saved clips (`private/stt-clips/`, never committed) through
  candidate engines — Whisper sizes/devices and Gemini transcription — and writes
  `reports/asr-latest.md` ranked by calls detected, word error rate and latency. Live runs log
  every utterance (model, STT ms, called?) to `reports/asr-live.jsonl`.
