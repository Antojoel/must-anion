"""Offline fakes for tests and evals: no audio, no network, deterministic time."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable

import numpy as np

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
        self.during_next_call: Callable[[], None] | None = None  # e.g. a human starts talking

    def respond(self, request: str, transcript: list[str]) -> Reply:
        self.calls.append(request)
        self.clock.advance(self.latency_ms)
        if self.during_next_call is not None:
            hook, self.during_next_call = self.during_next_call, None
            hook()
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


class FakeSynthesiser:
    """Silent audio, `seconds` long per sentence.

    A sentence listed in `gates` is not returned until its event is set (slow synthesis).
    """

    def __init__(self, seconds: float = 0.09, sample_rate: int = 16_000) -> None:
        self.seconds = seconds
        self.sample_rate = sample_rate
        self.sentences: list[str] = []
        self.gates: dict[str, threading.Event] = {}

    def synthesize(self, sentence: str) -> np.ndarray:
        self.sentences.append(sentence)
        if sentence in self.gates:
            self.gates[sentence].wait(timeout=5)
        return np.zeros(round(self.seconds * self.sample_rate), dtype=np.int16)


class FakeAudioSink:
    """Records blocks. With `realtime`, each write takes as long as the audio would."""

    latency_s = 0.0

    def __init__(self, sample_rate: int = 16_000, realtime: bool = False) -> None:
        self.sample_rate = sample_rate
        self.realtime = realtime
        self.blocks: list[int] = []  # length of each block written
        self.started = threading.Event()
        self.muted = False
        self.closed = False
        self.aborted = False

    def write(self, block: np.ndarray) -> None:
        self.blocks.append(len(block))
        self.started.set()
        if self.realtime:
            time.sleep(len(block) / self.sample_rate)

    def mute(self) -> float:
        self.muted = True
        return 0.0

    def close(self) -> None:
        self.closed = True

    def abort(self) -> None:
        self.aborted = True
