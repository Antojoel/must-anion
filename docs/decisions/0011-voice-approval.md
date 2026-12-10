# 0011 — Voice approval and looser trailing-name calls (from the live test)

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead), after the first live `make run`

## Context
In the first live run the lead said "Yes." to approve (nothing happened: keyboard only), and four
attempts at "Should we ship on Friday Redwater?" got no answer: speech-to-text dropped the comma
or the "?", and the trailing-name rule needed both. The Secretary also invented an agenda.

## Decision
- **Voice approval.** An utterance that is only a decision — "yes / go ahead / do it",
  "no / cancel / never mind", "undo that" — acts on the latest action:
  - addressed ("Red Water, go ahead") at any time;
  - bare ("Yes.") only within 20 s of Red Water asking "Shall I go ahead?" (undo: of "Done"),
    and only if something is pending (executed, for undo). Otherwise it is ordinary meeting talk.
- **Trailing name**: a comma or a "?" sets the name apart; and it must be a question ("?" or a
  question word at the start: should, can, do, is, ...) or a request ("summarise ..., Red Water").
- **Personas**: meeting facts only from the transcript; say "not heard yet" instead of inventing.

## Consequences
- A bare "yes"/"no" said to someone else within 20 s of the question can approve or reject.
  Undo exists for that; the window keeps it rare. Typed `/a /r /u` and (P9) buttons remain.
- "Did you see Red Water?" now counts as a call (question + name). Accepted: it is rare in a
  meeting that Red Water is in, and the reply is only spoken, never an action.
- Gemini `gemini-3.5-flash-lite` returned 503 "high demand" in ~2 of 5 calls at times on
  2026-12-10; other small models were worse (3.1-flash-lite: all 503; 2.5-flash-lite: retired).
  Kept: one retry, then a short apology. Demo fallback: `--offline`.
