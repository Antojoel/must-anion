# 0016 — Voice and wake polish: bare name waits, quieter rejects (amends 0005, 0011)

- **Date:** 2026-12-10
- **Status:** accepted
- **Decided by:** human (lead, task P13); details by the builder, for review

## Context
Follow-ups from the P12 and P7 re-reviews and the live test: a pause after the name split the
call from the request, speech-to-text heard "add a task" as "had a task", and some talk to
colleagues was still taken as meant for Red Water.

## Decision
- **A bare name** ("Red Water", "Hey Red Water.") arms the button instead of being answered:
  the next utterance is addressed, if it **starts within 10 s** (`NAME_ARM_MS`) and is
  transcribed within 35 s (`NAME_ARM_MAX_MS`; the mic cuts utterances at 20 s). The button has no
  time limit. When a bare-name call expires, the "listening" indicator is cleared.
- **After the button or a bare name**, explicit decision words ("go ahead", "cancel") work at any
  time, as in "Red Water, go ahead". Filler still needs the 20 s window.
- **Filler with the name not at the start** ("Yeah, Red Water.", "No, Red Water.") counts only
  inside the 20 s window. Explicit words ("Yes, Red Water.") still work at any time.
- **A reject nobody addressed to us** ("Don't.", "Cancel that.") rejects on screen, without speech.
- **Misheard "add":** "had / at" after the name, before "a task / action item / to-do / reminder
  to / for", is read as "add".
- **More object words** (see, rename, trust, install, open, run, hear, met, really, not, …) stop
  a trailing name from being a call.
- **Summary openers:** also "tell / make / write", "I want / I'd like", and "summarising".

## Consequences
- A stray "Red Water." still makes an utterance that starts in the next 10 s a request. Later
  talk is ignored. A pause longer than 10 s after the name means calling again.
- A noise (speech start with no transcript) inside the 10 s can leave the indicator on, and a
  *typed* line addressed, for up to 35 s.
- "Red Water had a task to finish yesterday" is now taken as a request. Nothing runs without
  approval.
- "Yeah, go ahead, Red Water." now needs the window, because it opens with filler.
