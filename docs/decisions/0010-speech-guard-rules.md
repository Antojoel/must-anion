# 0010 — Speech guard rules after P11 (supersedes the "Consequences" of 0008)

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead), after reviews P5 and P11

## Context
ADR 0008 made code, not the model, write the pre-approval sentence and filter claims of done
actions. Review P5 listed gaps (promises, "we've", repeats, "track"); P11 fixed them, and its
first version over-filtered ordinary answers ("I'll note one risk: ...").

## Decision
- Filter: past claims ("I've added", "we've created") and promises to act ("I'll create the
  task", "I'll send the invite") are removed. Content-introducing verbs are kept when followed by
  content ("I'll note one risk: ...", "I'll remind everyone that ...").
- The model's own "Shall I go ahead?" is removed; the core adds it once, only with a proposal.
- "track", "jot down that", "remember that" count as task/note requests, same words in prompt and code.
- If nothing is left: a neutral reply ("Sorry, I don't have an answer to that." / note acknowledged).

## Consequences
- Still pattern-based: some claims get through ("The room is booked."). Nothing runs without
  Approve, so invariant 3 holds; misses only affect wording.
