"""P8 measurements: pure functions on small fixture logs, and the app writes what they read."""

import importlib.util
import json
from pathlib import Path

from redwater.app import App
from redwater.core import Heard, SpeechStarted
from redwater.fakes import FakeClock, FakeLLM, FakeTTS
from redwater.metrics import combine, eval_stats, parse_session, percentile, render

ROOT = Path(__file__).resolve().parents[1]


def log(*records: dict) -> list[str]:
    return [json.dumps(r) for r in records]


SESSION = log(
    {"event": "Heard", "response_ms": 800, "replies": 1, "interruptions": 0},
    {"event": "PlaybackFinished", "response_ms": 800, "replies": 1, "interruptions": 0},
    {"event": "Heard", "response_ms": 800, "replies": 2, "interruptions": 0},  # same time, new
    {"event": "SpeechStarted", "stop_ms": 40, "response_ms": 800, "replies": 2, "interruptions": 1},
    {"event": "SummaryRequested", "response_ms": 1200, "replies": 3, "interruptions": 2},
)

RUN = {
    "timestamp": "2026-12-10T20:00:00+00:00",
    "commit": "abc1234",
    "cases": [
        {"id": "e::test_scenario[wake_a]", "invariant": "wake", "outcome": "passed"},
        {"id": "e::test_scenario[wake_b]", "invariant": "wake", "outcome": "failed"},
        {"id": "e::test_scenario[approval_a]", "invariant": "approval", "outcome": "passed"},
        {"id": "e::test_other", "invariant": None, "outcome": "skipped"},
    ],
}


def test_replies_and_stops_are_counted_once() -> None:
    stats = parse_session(SESSION)
    assert stats.reply_ms == [800, 800, 1200]
    assert stats.stop_ms == [40]
    assert stats.interruptions == 2
    assert stats.bad_lines == 0


def test_old_logs_without_reply_count_and_broken_lines() -> None:
    lines = log(
        {"event": "Heard", "response_ms": None, "interruptions": 0},
        {"event": "Heard", "response_ms": 500, "interruptions": 0},
        {"event": "Approve", "response_ms": 500, "interruptions": 0},
        {"event": "Heard", "response_ms": 500, "interruptions": 0},  # not called: repeated value
        {"event": "Heard", "response_ms": 700, "interruptions": 1},
    )
    stats = parse_session([*lines, "", '{"event": "Hea', "[1]"])
    assert stats.reply_ms == [500, 700]
    assert stats.stop_ms == []
    assert stats.interruptions == 1
    assert stats.bad_lines == 2


def test_combine_adds_per_session_totals() -> None:
    total = combine([parse_session(SESSION), parse_session(SESSION)])
    assert total.sessions == 2
    assert total.interruptions == 4
    assert len(total.reply_ms) == 6


def test_eval_stats() -> None:
    stats = eval_stats(RUN)
    assert (stats.passed, stats.failed, stats.skipped) == (2, 1, 1)
    assert (stats.wake_passed, stats.wake_total) == (1, 2)
    assert stats.failures == ["e::test_scenario[wake_b]"]


def test_percentile_nearest_rank() -> None:
    assert percentile([5], 95) == 5
    assert percentile(list(range(1, 21)), 95) == 19


def test_report_has_the_four_measurements() -> None:
    report = render(parse_session(SESSION), RUN, "now")
    assert "| Reply latency | p50 800 ms · p95 1200 ms · max 1200 ms (n=3) |" in report
    assert "| Interruption stop time | p50 40 ms · p95 40 ms · max 40 ms (n=1); 1 " in report
    assert "| Wake accuracy (wake evals) | 50.0% (1/2) |" in report
    assert "| Eval pass rate | 66.6% (2/3), 1 skipped |" in report
    assert "e::test_scenario[wake_b]" in report


def test_report_without_any_input_says_no_data() -> None:
    report = render(combine([]), None, "now")
    assert report.count("| no data |") == 4
    assert "run `make evals`" in report


def test_script_writes_the_report(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("metrics_script", ROOT / "scripts/metrics.py")
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    (tmp_path / "sessions").mkdir()
    (tmp_path / "sessions" / "a.jsonl").write_text("\n".join(SESSION) + "\n")
    (tmp_path / "evals-latest.json").write_text(json.dumps(RUN))
    assert script.main(tmp_path) == 0
    report = (tmp_path / "metrics-latest.md").read_text()
    assert "(n=3)" in report and "50.0% (1/2)" in report


class StoppableTTS(FakeTTS):
    """Like PiperTTS: records how long the last stop took."""

    last_stop_latency_ms: float | None = None

    def stop(self) -> None:
        if self.speaking:
            self.last_stop_latency_ms = 42.4
        super().stop()


def test_app_logs_stop_time_only_for_real_interruptions(tmp_path: Path) -> None:
    tts = StoppableTTS(FakeClock())
    path = tmp_path / "s.jsonl"
    app = App(FakeLLM(FakeClock()), tts, show=lambda line: None, log_path=path)
    app.submit(Heard("you", "Red Water, what is next?"))
    app.drain()
    assert tts.speaking
    app.submit(SpeechStarted("bob"))
    assert not tts.speaking  # invariant 2: stopped on the input thread, before the core runs
    app.submit(SpeechStarted("bob"))  # nothing playing: must not repeat the earlier stop time
    app.drain()

    stats = parse_session(path.read_text().splitlines())
    assert stats.stop_ms == [42]
    assert stats.interruptions == 1
    assert len(stats.reply_ms) == 1
