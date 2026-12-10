"""Red Water's core behaviour: pure event-in, behaviour-out logic. No audio, no network.

The three product invariants live here:
1. Speaks only when called: by name at the start of an utterance, or by the button.
2. Stops when interrupted: human speech while speaking stops playback at once.
3. Asks before acting: an action only runs after Approve; Reject drops it; Undo reverses it.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from redwater.interfaces import LLM, TTS, ActionProposal, Clock, Tool

# ---------- events ----------


@dataclass(frozen=True)
class Heard:
    """A final transcript segment from a human.

    `speech_seq`: the live app's count of human speech starts when this utterance *ended*
    (so starts during transcription or queueing count as talking over the reply).
    """

    speaker: str
    text: str
    speech_seq: int | None = field(default=None, compare=False)
    ended_at: float | None = field(default=None, compare=False)  # monotonic s, set by the mic


@dataclass(frozen=True)
class SpeechStarted:
    """Voice activity: a human started talking."""

    speaker: str


@dataclass(frozen=True)
class ButtonPressed:
    """Push-to-talk: the next utterance is addressed to Red Water."""


@dataclass(frozen=True)
class PlaybackFinished:
    pass


@dataclass(frozen=True)
class Approve:
    action_id: int | None = None  # None = the latest pending action


@dataclass(frozen=True)
class Reject:
    action_id: int | None = None


@dataclass(frozen=True)
class Undo:
    action_id: int | None = None  # None = the latest executed action


Event = Heard | SpeechStarted | ButtonPressed | PlaybackFinished | Approve | Reject | Undo


# ---------- state ----------


@dataclass
class PendingAction:
    id: int
    proposal: ActionProposal
    status: str = "pending"  # pending | executed | rejected | undone
    undo_token: Any = None


@dataclass
class Metrics:
    response_ms: list[float] = field(default_factory=list)  # heard -> speech start
    interruptions: int = 0
    dropped_replies: int = 0  # replies discarded because a human started talking meanwhile


_NAME = r"red[\s\-]*water(?!['’]s?\b)\b"  # not "Red Water's" / "Red Waters"
_REQUEST_WORDS = (
    # question words and clear imperatives; modals only as "can you / could you / ..."
    r"what|what's|how|why|when|who|where|which|please|"
    r"(?:can|could|would|will)\s+you|"
    r"give|tell|create|add|summari[sz]e|remind|explain|draft|send"
)
# A call is: greeting + name ("hey Red Water ..."), name + punctuation or end of utterance
# ("Red Water, ...", "Red Water?"), or name + a request word ("Red Water what's next").
# Talking ABOUT Red Water ("Red Water pricing page needs work", "Red Water's notes") is not a call.
WAKE_RE = re.compile(
    rf"^\s*(?:"
    rf"(?:hey|hi|ok|okay)[\s,]+{_NAME}[\s,:!.?]*"
    rf"|{_NAME}\s*(?:[,:!.?]+\s*|$)"
    rf"|{_NAME}\s+(?=(?:{_REQUEST_WORDS})\b(?![\-'’]))"  # not "Red Water add-on ..."
    rf")",
    re.IGNORECASE,
)
# Trailing call: "what's on the agenda, Red Water?" (a comma must set the name apart). Only for
# a question or a request ("Summarise that, Red Water."), not a statement ("I said, Red Water.").
TRAILING_RE = re.compile(rf",\s*{_NAME}\s*([.!?]*)\s*$", re.IGNORECASE)
_STARTS_WITH_REQUEST = re.compile(
    rf"^\s*(?:{_REQUEST_WORDS}|summari[sz]e|list|note)\b(?![\-'’])", re.I
)


def strip_wake(text: str) -> str | None:
    """The request without the wake name, or None if the utterance isn't addressed to us."""
    match = WAKE_RE.match(text)
    if match:
        return text[match.end() :].strip()
    trailing = TRAILING_RE.search(text)
    if trailing:
        before = text[: trailing.start()].strip()
        question = "?" in trailing.group(1)
        if before and (question or _STARTS_WITH_REQUEST.match(before)):
            return before + "?" * question
    return None


class Assistant:
    def __init__(
        self,
        llm: LLM,
        tts: TTS,
        tools: dict[str, Tool],
        clock: Clock,
        speech_seq: Callable[[], int] | None = None,
    ) -> None:
        """`speech_seq` counts human speech starts *as they happen* (the live app passes a
        counter the microphone bumps). If it changes while the model is thinking, a human started
        talking: the late reply is dropped, not spoken over them (and nothing is proposed)."""
        self.llm = llm
        self._speech_seq = speech_seq or (lambda: 0)
        self.tts = tts
        self.tools = tools
        self.clock = clock
        self.transcript: list[str] = []
        self.actions: dict[int, PendingAction] = {}
        self.metrics = Metrics()
        self._button_armed = False
        self._ids = itertools.count(1)

    # ---- public API ----

    def handle(self, event: Event) -> None:
        if isinstance(event, Heard):
            self._on_heard(event)
        elif isinstance(event, SpeechStarted):
            self._on_speech_started()
        elif isinstance(event, ButtonPressed):
            self._button_armed = True
        elif isinstance(event, PlaybackFinished):
            pass  # reported by the TTS adapter; not an interruption
        elif isinstance(event, Approve):
            self._on_approve(event.action_id)
        elif isinstance(event, Reject):
            self._on_reject(event.action_id)
        elif isinstance(event, Undo):
            self._on_undo(event.action_id)
        else:
            raise TypeError(f"Unknown event: {event!r}")

    # ---- invariant 1: speak only when called ----

    def _on_heard(self, event: Heard) -> None:
        self.transcript.append(f"{event.speaker}: {event.text}")
        request = strip_wake(event.text)
        if request is None and self._button_armed:
            request = event.text.strip()
        self._button_armed = False
        if request is None:
            return  # not addressed: stay silent
        heard_at = self.clock.now_ms()
        seq = event.speech_seq if event.speech_seq is not None else self._speech_seq()
        if self.tts.speaking:
            self.tts.stop()  # a new request replaces whatever we were still saying
        reply = self.llm.respond(request or "(called with no request)", self.transcript)
        if self._speech_seq() != seq:
            self.metrics.dropped_replies += 1
            return  # someone started talking while we were thinking: don't talk over them
        if reply.action is not None and reply.action.tool not in self.tools:
            self._say(f"Sorry, I can't do that here: no '{reply.action.tool}' tool.", heard_at)
        elif reply.action is not None:
            self._propose(reply.action)
            self._say(f"{reply.text} Shall I go ahead?", heard_at)
        else:
            self._say(reply.text, heard_at)

    def _say(self, text: str, heard_at_ms: float | None = None) -> None:
        if heard_at_ms is not None:
            self.metrics.response_ms.append(self.clock.now_ms() - heard_at_ms)
        self.tts.speak(text)

    # ---- invariant 2: stop when interrupted ----

    def _on_speech_started(self) -> None:
        if self.tts.speaking:
            self.tts.stop()
            self.metrics.interruptions += 1

    # ---- invariant 3: ask before acting ----

    def _propose(self, proposal: ActionProposal) -> PendingAction:
        action = PendingAction(next(self._ids), proposal)
        self.actions[action.id] = action
        return action

    def _find(self, action_id: int | None, status: str) -> PendingAction | None:
        if action_id is not None:
            action = self.actions.get(action_id)
            return action if action and action.status == status else None
        matches = [a for a in self.actions.values() if a.status == status]
        return matches[-1] if matches else None

    def _on_approve(self, action_id: int | None) -> None:
        action = self._find(action_id, "pending")
        if action is None:
            return  # nothing pending: never execute anything
        tool = self.tools[action.proposal.tool]
        action.undo_token = tool.execute(action.proposal.args)
        action.status = "executed"
        self._say(f"Done: {action.proposal.summary}.")

    def _on_reject(self, action_id: int | None) -> None:
        action = self._find(action_id, "pending")
        if action is not None:
            action.status = "rejected"

    def _on_undo(self, action_id: int | None) -> None:
        action = self._find(action_id, "executed")
        if action is None:
            return
        self.tools[action.proposal.tool].undo(action.undo_token)
        action.status = "undone"
        self._say(f"Undone: {action.proposal.summary}.")
