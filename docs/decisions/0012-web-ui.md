# 0012 — Web UI: one local page, standard library, live over Server-Sent Events

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead)

## Context
The meeting needs a screen: transcript, what Red Water is doing, approval buttons, measurements.
It must run on a Mac now and a Raspberry Pi later, with no build step.

## Decision
- `redwater.web.WebUI`: `http.server` (stdlib) + one static page (`web/index.html`, no external
  assets, works offline). Live updates by **Server-Sent Events** (one-way push is all we need;
  no WebSocket dependency). Commands by `POST /api/command`, mapped to the same core events as
  the keyboard (`Approve/Reject/Undo/ButtonPressed/Heard`).
- The App publishes structured messages (`heard`, `said`, `stopped`, `state`, `action`, `model`,
  `metrics`, `notice`); a browser that connects gets a snapshot + recent history.
- **Bound to 127.0.0.1 only**: the page can approve actions, so it is not on the network.
- `make run` opens it; `--no-web` / `--no-browser` / `--port` to change that.

## Consequences
- No login: anyone on this machine can approve. Fine for a local demo; a shared screen or Pi
  in a room would need auth before binding to the network.
- Unknown commands are refused (400); approval still only acts on pending actions (invariant 3).
