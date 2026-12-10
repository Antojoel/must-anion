# Reviews

One file per reviewed task: `docs/reviews/<task-id>.md`, written by the **reviewer** agent
(or a human). The human lead reads it before merging the task branch to `main`.

## Format

```markdown
# Review — <task-id> <task title>

- **Verdict:** APPROVE | CHANGES
- **Reviewer:** reviewer agent (model) | human
- **Date:** YYYY-MM-DD
- **Branch:** task/<id>-...
- **make check:** passed | failed (summary)

## Findings
1. `path/to/file.py` — problem. Why it matters. Suggested fix.

## Invariants
- Speaks only when called: not affected | covered by <test> | RISK
- Stops when interrupted: not affected | covered by <test> | RISK
- Asks before acting: not affected | covered by <test> | RISK
```

If the verdict is CHANGES, the builder fixes the findings and the reviewer writes a new
section `## Re-review` in the same file.
