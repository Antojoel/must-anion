"""Run scripted meeting scenarios (evals/scenarios/*.json) against the core with offline fakes.

Scenario file:
{
  "name": "...", "invariant": "wake | interrupt | approval | latency", "description": "...",
  "llm_latency_ms": 300,                       # optional
  "events": [{"at_ms": 0, "type": "heard", "speaker": "alice", "text": "Red Water, ..."}, ...],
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
    Undo,
)
from redwater.fakes import FakeClock, FakeLLM, FakeTTS
from redwater.tools import MockTaskTool

INVARIANTS = {"wake", "interrupt", "approval", "latency"}
TOP_KEYS = {"name", "invariant", "description", "llm_latency_ms", "events", "expect"}

# event type -> (constructor, allowed fields)
EVENTS: dict[str, tuple[Any, set[str]]] = {
    "heard": (lambda e: Heard(e["speaker"], e["text"]), {"speaker", "text"}),
    "speech_started": (lambda e: SpeechStarted(e.get("speaker", "human")), {"speaker"}),
    "button": (lambda e: ButtonPressed(), set()),
    "playback_finished": (lambda e: PlaybackFinished(), set()),
    "approve": (lambda e: Approve(e.get("action_id")), {"action_id"}),
    "reject": (lambda e: Reject(e.get("action_id")), {"action_id"}),
    "undo": (lambda e: Undo(e.get("action_id")), {"action_id"}),
}

EXPECTATIONS = {
    "spoken_count",  # int: number of utterances Red Water spoke
    "spoken_contains",  # list[str]: each must appear in some utterance (case-insensitive)
    "speaking_at_end",  # bool
    "interruptions",  # int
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
    for i, event in enumerate(data["events"]):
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


def run(data: dict[str, Any]) -> ScenarioResult:
    validate(data, data.get("name", "scenario"))
    clock = FakeClock()
    llm = FakeLLM(clock, latency_ms=data.get("llm_latency_ms", 300))
    tts = FakeTTS(clock)
    tool = MockTaskTool()
    assistant = Assistant(llm, tts, {tool.name: tool}, clock)

    for event in data["events"]:
        if "at_ms" in event:
            clock.set(event["at_ms"])
        build: Any = EVENTS[event["type"]][0]
        parsed: Event = build(event)
        assistant.handle(parsed)

    actual: dict[str, Any] = {
        "spoken_count": len(tts.spoken),
        "speaking_at_end": tts.speaking,
        "interruptions": assistant.metrics.interruptions,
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
