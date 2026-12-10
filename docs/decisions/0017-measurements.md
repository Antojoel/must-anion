# 0017 — How the measurements are taken (P8)

- **Date:** 2026-12-10
- **Status:** proposed
- **Decided by:** builder (P8), for the lead to confirm at merge

## Context

P8 asks for reply latency, interruption stop time, wake accuracy and eval pass rate. Session logs
had the latest reply time only, and no stop time. `make check` reports only the names of failing
evals, so per-scenario results could not be read from it.

## Decision

- The session log gains `stop_ms` (on the `SpeechStarted` that cut the voice off) and `replies`
  (running count). `stop_ms` is the voice's own figure: stop requested → speaker silent.
- `evals/conftest.py` writes `reports/evals-latest.json` (each case, its invariant and outcome)
  on every eval run. `make metrics` reads it and does not run evals itself.
- Wake accuracy = passed wake scenarios / wake scenarios run.

## Consequences

- No numbers come from live devices or models; the report states what each one leaves out.
- Stop time does not include voice-activity detection delay; that needs an audio loopback test.
- A partial eval run (`pytest evals -k ...`) replaces the report with that subset.
