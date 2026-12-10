"""Run scripted meeting scenarios (evals/scenarios/*.json) against the core with offline fakes.

Scenario file:
{
  "name": "...", "invariant": "wake | interrupt | approval | latency", "description": "...",
  "llm_latency_ms": 300,                       # optional
  "events": [{"at_ms": 0, "type": "heard", "speaker": "alice", "text": "Red Water, ..."}, ...],
  # a heard event may add "talked_over_while_thinking": true (a human starts talking mid-LLM call)
  "expect": {"spoken_count": 1, ...}
}
Unknown keys, event types or expectations raise ScenarioError: typos must never pass silently.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from redwater.core import (
    Approve,
    Assistant,
    ButtonPressed,
    Event,
    Heard,
    PlaybackFinished,
    Reject,
    SpeechStarted,
    SummaryRequested,
    Undo,
)
from redwater.fakes import FakeClock, FakeLLM, FakeTTS
from redwater.tools import MockTaskTool

INVARIANTS = {"wake", "interrupt", "approval", "latency"}
TOP_KEYS = {"name", "invariant", "description", "llm_latency_ms", "events", "expect"}

# event type -> (constructor, allowed fields)
EVENTS: dict[str, tuple[Any, set[str]]] = {
    "heard": (
        lambda e: Heard(e["speaker"], e["text"]),
        {"speaker", "text", "talked_over_while_thinking"},
    ),
    "speech_started": (lambda e: SpeechStarted(e.get("speaker", "human")), {"speaker"}),
    "button": (lambda e: ButtonPressed(), set()),
    "playback_finished": (lambda e: PlaybackFinished(), set()),  # runner also ends fake playback
    "approve": (lambda e: Approve(e.get("action_id")), {"action_id"}),
    "reject": (lambda e: Reject(e.get("action_id")), {"action_id"}),
    "undo": (lambda e: Undo(e.get("action_id")), {"action_id"}),
    "summary": (lambda e: SummaryRequested(), set()),  # the Summary button (P7)
}


def _str_list(v: Any) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0


EXPECTATION_TYPES = {
    "spoken_count": _int,
    "spoken_contains": lambda v: _str_list(v) and len(v) > 0,
    "speaking_at_end": lambda v: isinstance(v, bool),
    "interruptions": _int,
    "dropped_replies": _int,
    "llm_calls": _int,
    "tasks": _str_list,
    "action_statuses": lambda v: (
        _str_list(v) and set(v) <= {"pending", "executed", "rejected", "undone"}
    ),
    "max_response_ms": _num,
}

EXPECTATIONS = {
    "spoken_count",  # int: number of utterances Red Water spoke
    "spoken_contains",  # list[str]: each must appear in some utterance (case-insensitive)
    "speaking_at_end",  # bool
    "interruptions",  # int
    "dropped_replies",  # int: replies dropped because a human talked while the model thought
    "llm_calls",  # int: how often the model was asked (0 = stayed out of it entirely)
    "tasks",  # list[str]: final state of the mock task tool
    "action_statuses",  # list[str]: status of each proposed action, in order
    "max_response_ms",  # number: every response delay must be <= this
}


class ScenarioError(ValueError):
    pass


@dataclass
class ScenarioResult:
    name: str
    invariant: str
    passed: bool
    failures: list[str] = field(default_factory=list)
    response_ms: list[float] = field(default_factory=list)


def load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    validate(data, path.name)
    return data


def validate(data: dict[str, Any], label: str) -> None:
    unknown = set(data) - TOP_KEYS
    if unknown:
        raise ScenarioError(f"{label}: unknown keys {sorted(unknown)}")
    for key in ("name", "invariant", "events", "expect"):
        if key not in data:
            raise ScenarioError(f"{label}: missing '{key}'")
    if data["invariant"] not in INVARIANTS:
        raise ScenarioError(f"{label}: invariant must be one of {sorted(INVARIANTS)}")
    if not isinstance(data["events"], list) or not data["events"]:
        raise ScenarioError(f"{label}: 'events' must be a non-empty list")
    last_at = 0.0
    for i, event in enumerate(data["events"]):
        if "at_ms" in event:
            if not _num(event["at_ms"]) or event["at_ms"] < last_at:
                raise ScenarioError(f"{label}: event {i} at_ms must be a number >= {last_at}")
            last_at = event["at_ms"]
        kind = event.get("type")
        if kind not in EVENTS:
            raise ScenarioError(f"{label}: event {i} has unknown type {kind!r}")
        extra = set(event) - EVENTS[kind][1] - {"type", "at_ms"}
        if extra:
            raise ScenarioError(f"{label}: event {i} ({kind}) has unknown fields {sorted(extra)}")
    unknown_expect = set(data["expect"]) - EXPECTATIONS
    if unknown_expect:
        raise ScenarioError(f"{label}: unknown expectations {sorted(unknown_expect)}")
    if not data["expect"]:
        raise ScenarioError(f"{label}: 'expect' is empty — a scenario must check something")
    for key, value in data["expect"].items():
        if not EXPECTATION_TYPES[key](value):
            raise ScenarioError(f"{label}: expectation '{key}' has the wrong type: {value!r}")


def run(data: dict[str, Any]) -> ScenarioResult:
    validate(data, data.get("name", "scenario"))
    clock = FakeClock()
    llm = FakeLLM(clock, latency_ms=data.get("llm_latency_ms", 300))
    tts = FakeTTS(clock)
    tool = MockTaskTool()
    speech_starts = [0]  # what the live microphone would count, as it happens
    assistant = Assistant(llm, tts, {tool.name: tool}, clock, speech_seq=lambda: speech_starts[0])

    for event in data["events"]:
        if "at_ms" in event:
            clock.set(event["at_ms"])
        if event["type"] == "playback_finished":
            tts.finish()
        if event.get("talked_over_while_thinking"):
            llm.during_next_call = lambda: speech_starts.__setitem__(0, speech_starts[0] + 1)
        build: Any = EVENTS[event["type"]][0]
        parsed: Event = build(event)
        assistant.handle(parsed)

    actual: dict[str, Any] = {
        "spoken_count": len(tts.spoken),
        "speaking_at_end": tts.speaking,
        "interruptions": assistant.metrics.interruptions,
        "dropped_replies": assistant.metrics.dropped_replies,
        "llm_calls": len(llm.calls),
        "tasks": list(tool.tasks.values()),
        "action_statuses": [a.status for a in assistant.actions.values()],
    }
    failures: list[str] = []
    for key, expected in data["expect"].items():
        if key == "spoken_contains":
            spoken = " | ".join(tts.spoken).lower()
            failures += [
                f"spoken_contains: {s!r} not in {tts.spoken!r}"
                for s in expected
                if s.lower() not in spoken
            ]
        elif key == "max_response_ms":
            slow = [ms for ms in assistant.metrics.response_ms if ms > expected]
            if slow or not assistant.metrics.response_ms:
                failures.append(
                    f"max_response_ms: expected <= {expected}, got {assistant.metrics.response_ms}"
                )
        elif actual[key] != expected:
            failures.append(f"{key}: expected {expected!r}, got {actual[key]!r}")

    return ScenarioResult(
        name=data["name"],
        invariant=data["invariant"],
        passed=not failures,
        failures=failures,
        response_ms=list(assistant.metrics.response_ms),
    )
