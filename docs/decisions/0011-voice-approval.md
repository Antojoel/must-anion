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
  - bare, only **explicit** words ("yes", "go ahead", "do it", "cancel", "never mind", "undo
    that") — never filler like "okay", "yeah", "sure", "no" (review P12 #2) — and only within
    20 s of Red Water asking "Shall I go ahead?" (undo: of "Done"), with nothing else said by Red
    Water since (review P12 #3), and only if something is pending (executed, for undo).
  - "Go ahead, Red Water." / "Yes, Red Water." count as addressed.
- **Trailing name**: with a comma, a question ("?" or question word) or a request ("summarise
  ..., Red Water"). Without a comma (speech-to-text dropped it): only a question with "?" *and* a
  question word, and not when the name is an object ("think of / using / demo Red Water?",
  review P12 #1).
- **Personas**: meeting facts only from the transcript; say "not heard yet" instead of inventing.

## Consequences
- A bare "yes"/"no" said to someone else within 20 s of the question can approve or reject.
  Undo exists for that; the window keeps it rare. Typed `/a /r /u` and (P9) buttons remain.
- Some questions that mention the product may still count as calls ("Is it Friday Red Water?").
  The reply is only spoken, never an action; the object-word list blocks the common forms.
- Gemini `gemini-3.5-flash-lite` returned 503 "high demand" in ~2 of 5 calls at times on
  2026-12-10; other small models were worse (3.1-flash-lite: all 503; 2.5-flash-lite: retired).
  Kept: one retry, then a short apology. Demo fallback: `--offline`.
