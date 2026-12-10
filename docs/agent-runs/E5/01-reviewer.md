# E5 · run 01 · reviewer

- **When:** 2026-12-10 12:28 IST
- **Model:** opus (reviewer role)
- **Recorded:** imported final reply only — full trace logging started with E12

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/E5.md`, committed as `cfd571e` on `task/E5-eval-harness`.

I ran `make check` myself and it passed: lint, format, 41 tests and 16 evals, in 6.4 seconds.

**Does the core enforce the invariants, and would the evals catch a regression?** Mostly yes. On a throwaway copy in `/tmp` I broke the core 9 different ways: stopping the wake rule from requiring the name at the start, leaving the button armed, always answering, not stopping on interruption, running the action as soon as it's proposed, letting an action run regardless of its status, and making reject and undo do nothing. Every one made at least one eval fail.

**Blocking findings:**
1. **Wake false trigger.** "Red Water's notes were wrong" counts as a call, because the wake pattern treats the apostrophe as the end of the name. Red Water would answer when nobody called it, which breaks "speaks only when called." The fix is small: exclude the possessive form and add a scenario for it.
2. **The decision record overstates the wake rule.** It cites "Red Water pricing page…" as the false trigger the rule prevents, but that sentence still triggers when it starts the utterance. The scenario for it only passes because its sentence starts with "The red water…". The record should list this as a known limitation, or the rule should be tightened.
3. **Some broken scenario files still pass instead of raising an error,** which the acceptance criteria forbid:
   - `spoken_contains` given as a plain string instead of a list is checked one letter at a time, so it almost always passes.
   - Event times that go backwards are silently accepted.
   - A scenario with no events is accepted.
4. **A proposed action for a tool that doesn't exist crashes on approval** and stays pending forever. Nothing runs, so it's safe, but the user is still asked "Shall I go ahead?" for an action that can never run. The core should refuse such a proposal up front.

**Non-blocking:**
- A normal end of playback is recorded the same way as an interruption.
- How quickly playback stops after an interruption isn't measured yet.
- Once the model call becomes async, speech that starts while the model is still thinking will need to cancel the reply that comes back.
- A further wake scenario with the name at the end of a sentence would be useful.

Only the review file was committed, and the temporary copy has been deleted. The builder needs to fix the blocking findings and then ask for a re-review.
