"""Offline fakes for tests and evals: no audio, no network, deterministic time."""

from __future__ import annotations

import re

from redwater.interfaces import ActionProposal, Reply


class FakeClock:
    def __init__(self, start_ms: float = 0.0) -> None:
        self._now = start_ms

    def now_ms(self) -> float:
        return self._now

    def advance(self, ms: float) -> None:
        self._now += ms

    def set(self, ms: float) -> None:
        self._now = max(self._now, ms)


class FakeLLM:
    """Scripted model. 'create/add a task to X' proposes a task; anything else gets an answer.

    `latency_ms` advances the fake clock to simulate thinking time.
    """

    TASK_RE = re.compile(r"\b(?:create|add|make)\s+(?:a\s+)?task\s+(?:to\s+|for\s+)?(.+)", re.I)

    def __init__(self, clock: FakeClock, latency_ms: float = 300.0) -> None:
        self.clock = clock
        self.latency_ms = latency_ms
        self.calls: list[str] = []

    def respond(self, request: str, transcript: list[str]) -> Reply:
        self.calls.append(request)
        self.clock.advance(self.latency_ms)
        match = self.TASK_RE.search(request)
        if match:
            title = match.group(1).strip().rstrip(".?!")
            return Reply(
                text=f"I can create a task: {title}.",
                action=ActionProposal("create_task", {"title": title}, f"Create task '{title}'"),
            )
        return Reply(text=f"Answer to: {request}")


class FakeTTS:
    """Records what would be spoken. Speech lasts until `finish()` or `stop()`."""

    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.spoken: list[str] = []
        self.started_at_ms: list[float] = []
        self.stopped_at_ms: list[float] = []
        self._speaking = False

    @property
    def speaking(self) -> bool:
        return self._speaking

    def speak(self, text: str) -> None:
        self.spoken.append(text)
        self.started_at_ms.append(self.clock.now_ms())
        self._speaking = True

    def stop(self) -> None:
        if self._speaking:
            self._speaking = False
            self.stopped_at_ms.append(self.clock.now_ms())

    def finish(self) -> None:
        self._speaking = False
