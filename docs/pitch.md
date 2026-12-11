# Pitch: 5-minute Loom (what the Red Water team asked for)

Record this one. The 10-minute script below is the long version, for Q&A material.

| Time | Say | Show |
|---|---|---|
| 0:00–0:30 | "Red Water speaks only when called, stops when interrupted, and asks before it acts. I built it in two days as one person running a team of AI agents." | README top |
| 0:30–1:45 | "Roles: planner and reviewer on Opus, builder and tester on Sonnet, each task in its own worktree. Shared context lives in the repo: CLAUDE.md, the board with acceptance criteria, ADRs, the handoff. `make check` (about 700 tests, 42 evals) gates every merge, and a merge needs an APPROVE from an independent reviewer. Every agent run is recorded. An overnight queue runs unattended with time and money caps." | `docs/diagram.md`, `docs/reviews/INDEX.md` |
| 1:45–2:15 | "About 30 tasks in the worklog: roughly 15–17 hours of my time against an estimated 30–45 engineer-days." | `docs/worklog.md` |
| 2:15–3:00 | "What surprised me: the reviewer caught Red Water approving its own proposal through the speaker. Echo on laptop speakers took five attempts; the browser's echo canceller won: 10 of 10 'Wait' stops. And the overnight run hit my Pro plan's usage limit." | ADR 0018 |
| 3:00–4:30 | Live demo: chatter stays silent → "Redwater, add a task to book the venue" → "Go ahead" → Undo → "Redwater, explain in detail the risks of shipping on Friday" → "Wait" → Summary button | the app (`make run`, click 🎙) |
| 4:30–5:00 | "Runs locally, about $20 of agent work at API prices on a Pro plan. `python -m redwater.doctor` sets it up on Mac, Linux or Windows; it passed `make check` on Linux too. Next: a real Pi and Windows run." | `docs/what-you-used.md` |

# Pitch: about 10 minutes, then Q&A

Script for the lead. Times are targets. **[Show]** marks what is on screen. Read the numbers from the
repo on the day: `docs/worklog.md`, `docs/reviews/INDEX.md`, `make metrics`.

## 0:00 – What I built (45 s)
- "Red Water is a meeting speaker that speaks only when called, stops when interrupted, and asks
  before it acts. I built it in two days as one person running a team of AI agents."
- "The environment that let me do that is 60% of this trial, so I'll start there and end with a live demo."

**[Show]** README top, then `docs/diagram.md`.

## 0:45 – The one-person team (2.5 min)
- **Roles, not one chatbot:** planner and reviewer on Opus, builder and tester on Sonnet
  (`.claude/agents/`). Each task gets its own branch and git worktree (`scripts/task.py start`),
  so agents work in parallel without stepping on each other.
- **Shared context lives in the repo, not in chat:** `CLAUDE.md` holds the rules for humans and
  agents; `docs/tasks.md` is the board with acceptance criteria; `docs/decisions/` holds 20 decision records (ADRs);
  `docs/handoff.md` says where we are. A teammate or a new agent reads the same files I do.
- **Self-checking:** `make check` (lint, format, about 700 tests, 42 evals on main after P20) is the gate for every
  hand-off and merge. The three invariants are evals (`evals/scenarios/`), so a change that breaks
  "speaks only when called" fails the gate.
- **Independent review:** `scripts/task.py merge` refuses to merge without an APPROVE in
  `docs/reviews/<ID>.md` and a green check on the merged result.
- **Everything is on record:** every agent run has a transcript in `docs/agent-runs/`, and
  `docs/reviews/INDEX.md` shows each task's review rounds.
- **Overnight:** `make overnight` runs a queue unattended (build, review, fix, check) with time and
  money caps, and it can never merge or push. The morning report says what is ready.

**[Show]** `docs/reviews/INDEX.md` (CHANGES → APPROVE), one transcript in `docs/agent-runs/P19/`,
and `make check` output.

## 3:15 – Why it's about a week's work in a day (1 min)
- `docs/worklog.md` has about 28 finished tasks, each with the time taken and a legacy estimate.
  Together: roughly **15 hours of my time against ~30–45 engineer-days** estimated for a traditional team.
- The speed comes from parallel worktrees, agents that check themselves, and reviews that catch
  real bugs before merge rather than after.
- Honest caveat: the legacy estimates are mine, so they're rough. The review and run records are the evidence.

## 4:15 – What surprised me, and what didn't work (2 min)
1. **The reviewer agent was the most valuable role.** It found that Red Water could hear its own
   "Shall I go ahead?" through the speaker and **approve its own proposal**. It also found that
   another web page could take over the speaker stream. Both were fixed before merge, with tests.
2. **Echo on laptop speakers was the hardest problem.** On a MacBook, Red Water's voice reaches the
   mic as loud as a person, so "Wait" got lost. What I tried, measured on recordings:
   - a loudness gate: 0 of 3 caught
   - SpeexDSP echo cancellation: removed ~25%
   - a frequency-based detector: 1 of 3
   - macOS voice processing: wouldn't start on this Mac
   - **the browser's own echo canceller:** echo dropped from 0.20 to ~0.00.

   Making the web page the mic and speaker gave **10 of 10 "Wait" stops on laptop speakers** and 0
   self-interruptions in 5 answers (P20 acceptance run, ADR 0018). Measure first, then decide.
3. **The overnight run hit the plan's limit.** On Claude Pro, the agents share a 5-hour usage window
   with me. The run made two tasks ready, then waited for the reset. Lesson: size the queue to the plan.
4. **Speech-to-text drops commas.** "Redwater as a PM analyse…" sometimes isn't a call. I made the
   wake rules more forgiving, with evals for the false calls each change could add.
5. **A gate is only a gate if you read its exit code.** I once committed with a failing test because
   the output went through a pipe. Now commits happen only on `make check`'s own exit status.

## 6:15 – Live demo (3 min)
Laptop speakers. Chrome is open on http://127.0.0.1:8765 and 🎙 is clicked. Terminal: `make run`.

| Say / do | Shows |
|---|---|
| "We agreed to ship the beta on Friday. Bob will prepare the deck." | **Silent**: not called |
| "Redwater, add a task to book the venue." → "Go ahead." | **Asks before acting**: approval card, then done |
| Click **Undo** | Undo with the mock tool |
| "Redwater, explain in detail the risks of shipping on Friday." | **PM/PO persona**: deeper answer |
| …say "**Wait**" 2–3 s in | **Stops when interrupted**, on speakers |
| "Redwater, summarise the meeting." | **Summary**: decisions and action items |
| Point at the metrics panel | Reply latency, interruptions, tasks |

If the mic misbehaves, type the same lines in the page; the rules are the same.

## 9:15 – Close (45 s)
- "Measurements: the reply is ready about 1.4 s after the transcript (p50 over 21 replies;
  speech-to-text and the voice are not included), wake accuracy is 100% on 17 scenarios, and all
  42 evals pass." (README, Measurements)
- "It all runs locally on a Pro subscription plus free models, about $20 of agent work at API
  prices (`docs/what-you-used.md`). It's built to fit a Raspberry Pi, though I haven't had one to test on yet."
- "What's next: the Pi, a wake-word rule that handles garbled transcripts better, and longer
  overnight runs on a bigger plan."

## Q&A notes
- **Why not one big agent?** Separate roles and models are cheaper (Sonnet builds) and safer
  (Opus reviews independently, in a separate run with no Edit tool, allowed to write only its review file; E9 would enforce that with a hook).
- **How do agents avoid conflicts?** One worktree per task, and the board changes only through
  `scripts/task.py` on `main`.
- **What stops an agent going rogue overnight?** Blocked commands (push, merge, rebase, reset),
  time and money caps, and a check that main only gained bookkeeping commits.
- **Privacy:** local models by default; Gemini only as a fallback, with a note in `.env.example`.
