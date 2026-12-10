"""Boundaries between Red Water's core logic and the outside world.

Every external service sits behind one of these, with an offline fake in `fakes.py`,
so tests and evals run fast and without network, audio or API keys.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np


@dataclass(frozen=True)
class ActionProposal:
    """Something Red Water wants to do. Never executed without human approval."""

    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    summary: str = ""


@dataclass(frozen=True)
class Reply:
    text: str
    action: ActionProposal | None = None
    persona: str | None = None  # which persona answered, if the model routes by persona


class Clock(Protocol):
    def now_ms(self) -> float: ...


class LLM(Protocol):
    def respond(self, request: str, transcript: list[str]) -> Reply: ...


class TTS(Protocol):
    @property
    def speaking(self) -> bool: ...

    def speak(self, text: str) -> None: ...

    def stop(self) -> None: ...


class Synthesiser(Protocol):
    @property
    def sample_rate(self) -> int:
        """Rate of the audio in Hz. Valid once `synthesize` has returned."""
        ...

    def synthesize(self, sentence: str) -> np.ndarray:
        """Mono int16 audio for one sentence."""
        ...


class AudioSink(Protocol):
    """One utterance's output stream. Used from a single thread, except `mute`."""

    @property
    def latency_s(self) -> float:
        """How long written audio can still be sounding after `write` returns."""
        ...

    def write(self, block: np.ndarray) -> None: ...

    def mute(self) -> float:
        """Silence the output now, discarding buffered audio. Thread-safe and non-blocking.

        Returns the estimated seconds until the speaker is actually silent.
        """
        ...

    def close(self) -> None:
        """Play out what is buffered, then release the device."""
        ...

    def abort(self) -> None:
        """Discard what is buffered and release the device. May take ~100 ms."""
        ...


class Tool(Protocol):
    name: str

    def execute(self, args: dict[str, Any]) -> Any:
        """Run the action and return an undo token."""
        ...

    def undo(self, token: Any) -> None: ...
