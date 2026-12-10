# E5 · run 03 · reviewer

- **When:** 2026-12-10 12:31 IST
- **Model:** opus (reviewer role)
- **Recorded:** imported final reply only — full trace logging started with E12

## Final reply

E5 is approved. I added a "Re-review 2" section to `docs/reviews/E5.md` and committed only that file on `task/E5-eval-harness` (`5c25f62`, "review E5: APPROVE"). The last verdict line in the file is `- **Verdict:** APPROVE`, which is what `scripts/task.py merge` reads.

I ran `make check` myself and it passed: lint and format clean, 60 tests passed, 18 evals passed.

**The three findings from the last review:**
- **R1 (false wake-ups) is fixed.** "can / could / would / will" now count as a call only when followed by "you", and the words that are often nouns (should, list, help, show, book, make) are gone. I tried the problem sentences myself, and none of them makes Red Water respond now:
  - "Red Water can be slow on the Pi"
  - "Red Water will be demoed tomorrow"
  - "Red Water should be faster"
  - "Red Water can't hear us"
  - "Red Water list price is high"

  Real calls like "Red Water can you help" still work. The decision record (ADR 0005) now lists the false wake-ups that remain, not just the missed calls.
- **R2 is fixed.** Scenarios with an empty `spoken_contains` or an unknown action status are now rejected as errors.
- **R3 is fixed.** The worklog now says 17 scenarios, which matches the files.

**New issues, none blocking:**
- **N1:** A listed word followed by a hyphen still wakes it up. "Red Water add-on is broken", "send-off" and "how-to" all count as calls. The decision record already covers this under its general "starts with a listed word" limit. I suggested a one-line rule fix plus a test sentence, which could go into the P2 work.
- **N2:** An unknown action status gives the message "wrong type". A message listing the allowed statuses would be clearer.
- **N3:** Findings 6–8 from the first review are still open: measuring how fast playback stops, cancelling a late reply when someone starts talking, and a test with the name at the end of a sentence. They should become task rows when you merge.

The merge is yours.
