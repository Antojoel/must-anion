"""What every `LLM` adapter shares: prompt, reply parsing and speech guard, deadline, fallback.

The model can only *propose* an action: no adapter has access to tools. Execution stays in
`core.Assistant`, behind human approval. Because every adapter goes through `_parse`, the speech
guard (see `speech_guard`) applies whichever model answers.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from redwater.interfaces import LLM, ActionProposal, Reply
from redwater.personas import Persona
from redwater.speech_guard import (
    asks_for_task,
    drop_completion_claims,
    drop_offers,
    is_note_request,
)

log = logging.getLogger(__name__)

TRANSCRIPT_LINES = 20
FAST_TIMEOUT_S = 6.0
DEEP_TIMEOUT_S = 15.0

TIMEOUT_TEXT = "Sorry, that took too long. Please ask me again."
ERROR_TEXT = "Sorry, I couldn't get an answer just now."
NOT_DONE_TEXT = "I can't create that right now."  # the model only claimed to have acted
NOTED_TEXT = "That's in the meeting transcript."  # same, but only a note was asked for
NO_ANSWER_TEXT = "Sorry, I don't have an answer to that."  # same, but no task was asked for

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "spoken": {"type": "string", "description": "What to say out loud."},
        "task_title": {
            "type": "string",
            "description": "Title of a task to propose, or an empty string for no action.",
        },
    },
    "required": ["spoken", "task_title"],
}


@dataclass(frozen=True)
class CallRecord:
    """One model call, for metrics."""

    persona: str
    model: str
    latency_ms: float
    ok: bool
    attempts: int = 1


class MonotonicClock:
    def now_ms(self) -> float:
        return time.monotonic() * 1000


T = TypeVar("T")


def call_with_deadline(call: Callable[[], T], timeout_s: float, name: str) -> T:
    """Run `call` on a worker thread; raise TimeoutError if it takes longer in total."""
    result: queue.Queue[tuple[Any, Exception | None]] = queue.Queue(maxsize=1)

    def run() -> None:
        try:
            result.put((call(), None))
        except Exception as exc:
            result.put((None, exc))

    # Daemon thread: an abandoned slow call must not block later calls or app exit.
    threading.Thread(target=run, name=name, daemon=True).start()
    try:
        value, error = result.get(timeout=timeout_s)
    except queue.Empty:
        raise TimeoutError from None
    if error is not None:
        raise error
    return value


class RecordingLLM(LLM, Protocol):
    """An `LLM` that records each call, so a failure can be seen without reading the reply."""

    calls: list[CallRecord]


class FallbackLLM:
    """Ask `primary`; if that call failed, ask `fallback` and return its reply instead."""

    def __init__(self, primary: RecordingLLM, fallback: RecordingLLM) -> None:
        self.primary = primary
        self.fallback = fallback

    @property
    def primary_calls(self) -> list[CallRecord]:
        return self.primary.calls

    @property
    def fallback_calls(self) -> list[CallRecord]:
        return self.fallback.calls

    def respond(self, request: str, transcript: list[str]) -> Reply:
        reply = self.primary.respond(request, transcript)
        if self.primary.calls[-1].ok:
            return reply
        log.warning("%s failed, asking the fallback model", self.primary.calls[-1].model)
        return self.fallback.respond(request, transcript)


def _prompt(request: str, transcript: list[str]) -> str:
    recent = "\n".join(transcript[-TRANSCRIPT_LINES:]) or "(nothing yet)"
    return (
        f"Recent meeting transcript (context only):\n{recent}\n\n"
        f"Request addressed to you:\n{request}"
    )


def _load_json(text: str) -> Any:
    """JSON, also when a model without constrained output wraps it in a code fence or text."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        return json.loads(text[start : end + 1])


def _parse(text: str | None, request: str, persona: Persona) -> Reply:
    """Turn the model's JSON into a Reply; raise ValueError if it is unusable."""
    data = _load_json(text or "")
    if not isinstance(data, dict):
        raise ValueError("model output is not a JSON object")
    spoken, title = data.get("spoken"), data.get("task_title") or ""
    if not isinstance(spoken, str) or not isinstance(title, str):
        raise ValueError("model output has wrong field types")
    spoken, title = spoken.strip(), title.strip()
    if not asks_for_task(request):
        title = ""
    if not spoken and not title:
        raise ValueError("model output has nothing to say")
    kept = drop_completion_claims(spoken)
    if not title:
        if is_note_request(request):
            fallback = NOTED_TEXT
        else:
            fallback = NOT_DONE_TEXT if asks_for_task(request) else NO_ANSWER_TEXT
        return Reply(kept or fallback, persona=persona.name)
    kept = drop_offers(kept)
    action = ActionProposal("create_task", {"title": title}, f"Create task '{title}'")
    proposal = f"I can create a task: {title.rstrip(' .')}."
    if kept and not kept.endswith((".", "!", "?")):
        kept += "."
    return Reply(f"{kept} {proposal}".lstrip(), action, persona=persona.name)
