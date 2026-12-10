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
        (with_(expect={"spoken_contains": "hi"}), "wrong type"),
        (with_(expect={"spoken_count": "1"}), "wrong type"),
        (with_(expect={"speaking_at_end": 0}), "wrong type"),
        (with_(events=[]), "non-empty"),
        (with_(expect={"spoken_contains": []}), "wrong type"),
        (with_(expect={"action_statuses": ["aproved"]}), "wrong type"),
        (
            with_(
                events=[
                    {"at_ms": 500, "type": "button"},
                    {"at_ms": 100, "type": "heard", "speaker": "a", "text": "x"},
                ]
            ),
            "at_ms",
        ),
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
        ("Red Water's notes were wrong", None),
        ("Red Water pricing page needs work", None),
        ("Red Water what's next", "what's next"),
        ("Red Water?", ""),
        ("Red Water can be slow on the Pi", None),
        ("Red Water will be demoed tomorrow", None),
        ("Red Water should be faster", None),
        ("Red Water can't hear us", None),
        ("Red Water list price is high", None),
        ("Red Water can you help", "can you help"),
    ],
)
def test_strip_wake(text: str, expected: str | None) -> None:
    assert strip_wake(text) == expected


def test_unknown_tool_is_refused_not_proposed() -> None:
    from redwater.core import Assistant, Heard
    from redwater.fakes import FakeClock, FakeTTS
    from redwater.interfaces import ActionProposal, Reply

    class WireTransferLLM:
        def respond(self, request, transcript):
            return Reply("I can wire the money.", ActionProposal("wire_money", {"amount": 1}))

    clock = FakeClock()
    tts = FakeTTS(clock)
    assistant = Assistant(WireTransferLLM(), tts, {}, clock)
    assistant.handle(Heard("a", "Red Water, pay the vendor"))
    assert assistant.actions == {}
    assert "can't do that" in tts.spoken[-1] and "go ahead" not in tts.spoken[-1]


def test_playback_finished_is_not_an_interruption() -> None:
    events = [
        {"type": "heard", "speaker": "a", "text": "Red Water, hi"},
        {"type": "playback_finished"},
        {"type": "speech_started", "speaker": "b"},
    ]
    result = scenario.run(
        with_(events=events, expect={"interruptions": 0, "speaking_at_end": False})
    )
    assert result.passed, result.failures
