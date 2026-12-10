"""The eval runner must fail loudly on mistakes, never pass silently (task E5)."""

from __future__ import annotations

import pytest

from redwater import scenario
from redwater.core import strip_wake

BASE = {
    "name": "t",
    "invariant": "wake",
    "events": [{"type": "heard", "speaker": "a", "text": "Red Water, hi"}],
    "expect": {"spoken_count": 1},
}


def with_(**changes):
    return {**BASE, **changes}


@pytest.mark.parametrize(
    "data, message",
    [
        (with_(expect={"spoken_cout": 1}), "unknown expectations"),
        (with_(events=[{"type": "herd", "speaker": "a", "text": "x"}]), "unknown type"),
        (with_(events=[{"type": "heard", "speaker": "a", "txt": "x"}]), "unknown fields"),
        (with_(invariant="vibes"), "invariant must be"),
        (with_(expect={}), "must check something"),
        ({**BASE, "extra": 1}, "unknown keys"),
    ],
)
def test_invalid_scenarios_are_errors(data, message) -> None:
    with pytest.raises(scenario.ScenarioError, match=message):
        scenario.run(data)


def test_wrong_expectation_fails_with_reason() -> None:
    result = scenario.run(with_(expect={"spoken_count": 0, "tasks": ["x"]}))
    assert not result.passed
    assert any("spoken_count" in f for f in result.failures)
    assert any("tasks" in f for f in result.failures)


def test_max_response_needs_a_response() -> None:
    silent = with_(events=[{"type": "heard", "speaker": "a", "text": "hello"}])
    result = scenario.run({**silent, "expect": {"max_response_ms": 1000}})
    assert not result.passed  # no response at all must not count as "fast enough"


def test_slow_model_breaks_latency_budget() -> None:
    result = scenario.run(with_(llm_latency_ms=2500, expect={"max_response_ms": 1000}))
    assert not result.passed and result.response_ms == [2500]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Red Water, what's next?", "what's next?"),
        ("hey red water what's next", "what's next"),
        ("Red-Water: status", "status"),
        ("redwater", ""),
        ("We asked Red Water yesterday", None),
        ("Redwaters are rivers", None),
        ("red waterfall", None),
    ],
)
def test_strip_wake(text: str, expected: str | None) -> None:
    assert strip_wake(text) == expected
