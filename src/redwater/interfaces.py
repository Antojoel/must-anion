"""Boundaries between Red Water's core logic and the outside world.

Every external service sits behind one of these, with an offline fake in `fakes.py`,
so tests and evals run fast and without network, audio or API keys.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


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


class Tool(Protocol):
    name: str

    def execute(self, args: dict[str, Any]) -> Any:
        """Run the action and return an undo token."""
        ...

    def undo(self, token: Any) -> None: ...
