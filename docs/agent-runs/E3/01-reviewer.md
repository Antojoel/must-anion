# E3 · run 01 · reviewer

- **When:** 2026-12-10 10:57 IST
- **Model:** opus (reviewer role)
- **Recorded:** imported final reply only — full trace logging started with E12

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/E3.md`. I haven't committed it, because the reviewer role can only change that file. That gap is finding 3.

I ran `make check` myself and it passed: lint and format clean, 13 tests passed, 1 eval passed. The branch also merges cleanly into `main`. The board-only-on-main approach and the union-merged worklog work, and a test covers two tasks merging in parallel.

Three problems block approval:
1. **`make check` can be skipped.** `merge` only runs `make check` if the task's worktree still exists. If the worktree is gone, it merges with no check at all, which breaks an acceptance criterion.
2. **The approval check can be fooled.** The pattern that looks for the approval matches anywhere in the review file, ignores case, and uses the last match. An unfilled template header (which lists both options, APPROVE and CHANGES) reads as an approval, and so can a later sentence or quote that mentions it. It should only match the real header line.
3. **Nobody is told to commit the review.** `merge` needs `docs/reviews/<ID>.md` committed on the task branch. Neither `reviewer.md` nor `CLAUDE.md` says who commits it, and the reviewer isn't allowed to.

Smaller findings:
- The branch edits the "Rules:" line in `docs/tasks.md`, which breaks the rule this task adds. It merges cleanly today, but that change belongs in a bookkeeping commit on `main`.
- `start` marks the task as claimed on the board before it creates the worktree, so a failed worktree step leaves the task stuck as claimed.
- If installing dependencies (`uv sync`) fails, `start` doesn't say so.
- Some refusals in the acceptance criteria have no tests: an existing worktree or branch, and tasks already in `doing` or `review`.
- A non-blocking note: `make check` runs on the task branch, not on the merged result, and an approval isn't tied to a specific commit. These should be written down in ADR 0004.
- A nit: setting `REDWATER_NO_SYNC=0` still turns the install off.

None of this touches the three product rules (speak only when called, stop when interrupted, ask before acting); it is dev tooling only.
