# Setup on one page

How one person works like a team (left), and what that team built (right).

```mermaid
flowchart LR
  subgraph team["Agent team environment (Part 1)"]
    direction TB
    lead(["Lead (human)<br/>goals · approves · merges"])
    subgraph ctx["Shared context, in the repo"]
      direction LR
      claude["CLAUDE.md<br/>rules"]
      board["docs/tasks.md<br/>board + acceptance criteria"]
      adr["docs/decisions/<br/>ADRs"]
      hand["docs/handoff.md<br/>docs/worklog.md"]
    end
    planner["planner · Opus<br/>goal → tasks"]
    subgraph wt["One task = one branch = one worktree<br/>../must-anion-wt/&lt;ID&gt; (scripts/task.py)"]
      direction LR
      builder["builder · Sonnet<br/>code + tests"]
      tester["tester · Sonnet<br/>tries to break it"]
      reviewer["reviewer · Opus<br/>APPROVE / CHANGES"]
      builder --> tester --> reviewer
    end
    gate{{"make check<br/>lint · format · tests · evals"}}
    records["docs/agent-runs/ (every run)<br/>docs/reviews/ + INDEX.md"]
    night["make overnight<br/>queue → build → review → check<br/>time + $ cap, never merges"]
    main[("main<br/>scripts/task.py merge:<br/>APPROVE + green check")]

    lead --> planner --> board
    board --> builder
    ctx -. read first .-> wt
    builder & reviewer --> gate
    reviewer --> records
    night --> wt
    gate --> main
    lead --> main
  end

  subgraph product["Red Water (Part 2) · local first"]
    direction TB
    mic["Mic<br/>(Mac, or the web page with<br/>browser echo cancellation)"]
    vad["Silero VAD<br/>speech start → barge-in"]
    stt["faster-whisper small.en<br/>speech → text"]
    core["core.Assistant (pure events)<br/>1 speaks only when called<br/>2 stops when interrupted<br/>3 asks before acting"]
    persona["Persona router<br/>Secretary (fast) · PM/PO (deep)"]
    llm["Ollama qwen3.5:4b<br/>(Gemini fallback)"]
    tools["Mock task tool<br/>propose → approve → undo"]
    tts["Kokoro / Piper voice<br/>(Mac speaker or the page)"]
    ui["Web page<br/>transcript · approvals · summary · stop"]
    logs["reports/sessions/ → make metrics"]

    mic --> vad --> stt --> core
    vad -- "someone talks" --> core
    core --> persona --> llm --> core
    core --> tools
    core --> tts
    core <--> ui
    core --> logs
  end

  main -. ships .-> product
```

Plain-text version for terminals:

```
 lead ──► planner ──► docs/tasks.md ──► builder ─► tester ─► reviewer      (one worktree per task)
   │                                      │                     │
   │                                      └──── make check ◄────┘  ──► docs/agent-runs, docs/reviews
   └──────────────────────────────► scripts/task.py merge (APPROVE + green) ──► main
 make overnight: the same loop, unattended, capped, never merges

 mic/page ─► VAD ─► Whisper ─► core (3 invariants) ─► persona ─► Ollama (Gemini fallback)
                 └─ barge-in ─┘        │  └─► mock tool (approve / undo)
                                       └─► Kokoro/Piper voice ─► speaker/page    web page: transcript, approvals, summary
```
