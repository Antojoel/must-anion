# E5 · run 02 · reviewer

- **When:** 2026-12-10 12:30 IST
- **Model:** opus (reviewer role)
- **Recorded:** imported final reply only — full trace logging started with E12

## Final reply

**Verdict: CHANGES.** E5 still can't merge: the new wake rule makes Red Water reply to ordinary sentences about the product, which breaks "speaks only when called". The re-review is in `docs/reviews/E5.md` (new `## Re-review` section, committed as `5b5d281` on `task/E5-eval-harness`).

I ran `make check` myself and it passed: lint and format clean, 52 tests and 18 evals passed, in 6.5s.

**Earlier findings:**
- **1 (fixed):** "Red Water's …" (straight or curly apostrophe) and "Red Waters …" no longer count as a call. Unit tests and a scenario cover it.
- **2 (partly fixed, still blocking):** "Red Water pricing page needs work" is now ignored. But the builder's new rule makes "name + request word" a call, and that list includes words like can, will, should, list and help. So statements about the product start triggering Red Water again. I checked these directly:
  - "Red Water can be slow on the Pi"
  - "Red Water will be demoed tomorrow"
  - "Red Water should be faster"
  - "Red Water can't hear us"
  - "Red Water list price is high"

  Each one makes it speak. The design note (ADR 0005) now says statements are never calls, which is wrong.
- **3 (fixed):** Badly written scenarios now raise an error: wrong value types, an empty event list, and times that go backwards. Each case has a test.
- **4 (fixed):** If the model asks for a tool that doesn't exist, Red Water says it can't do that and doesn't ask for approval. A test covers it.
- **5 (fixed, wasn't blocking):** A normal end of playback no longer counts as an interruption.
- **6–8 (not addressed, weren't blocking):** These are fine to leave. They should become task rows: measuring how fast playback stops, cancelling a slow reply when someone starts talking, and a test with the name at the end of a sentence.

**What the builder needs to fix (R1, blocking):**
- Count can/could/would/will as a call only when "you" follows ("Red Water can you …"). Drop "should" or require "should we" / "should I".
- Drop the ambiguous words (list, help, show, book, make), or keep them and name them in the ADR as a known risk.
- Add the false triggers above as test cases and to a scenario.
- Correct the ADR's list of known limits.

**Not blocking:**
- **R2:** An empty "should contain" list in a scenario checks nothing. A misspelled action status fails the run but isn't reported as a scenario error.
- **R3:** The E5 line in `docs/worklog.md` still says 15 scenarios. There are now 17.
