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
    """Voice activity: a human started talking.

    `stop_ms`: set by the live app when this speech cut Red Water off (for the session log).
    """

    speaker: str
    stop_ms: float | None = field(default=None, compare=False)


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


@dataclass(frozen=True)
class SummaryRequested:
    """The Summary button (web page, or /m): a person asked for the meeting summary."""


Event = (
    Heard
    | SpeechStarted
    | ButtonPressed
    | PlaybackFinished
    | Approve
    | Reject
    | Undo
    | SummaryRequested
)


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
    r"give|tell|create|add|summari[sz]e|remind|explain|draft|send|"
    # STT often drops the comma after the name (live test 2026-12-11): "Redwater analyse ..."
    # Only verbs that are never nouns here ("Red Water recap feature" stays silent: review P20 #3).
    # Verb forms too: STT writes "analyzes" / "analysing" (P20 acceptance run). Not the nouns
    # "analysis" / "analyses" (plural), nor "analysing tool" (review P21).
    r"analy[sz]e|analyzes|"
    # "analyses" is also the plural noun: a call only when an object follows (review P21 round 2)
    r"analyses(?=\s+(?:the|this|that|these|those|our|my|your|their|risks?|plans?|data|options?)\b)|"
    r"analy[sz]ing(?!\s+(?:tool|feature|capability|engine|pipeline|module)s?\b)"
)
# "Redwater as a PM, ..." / "Redwater as a PM analyse ...": a persona, then a comma or a request.
# "Red Water as a PM tool would save us time" is talk about Red Water (review P20 #3).
_AS_PERSONA = (
    r"as\s+(?:the\s+|a\s+|an\s+|our\s+)?(?:pm|po|p\.m\.|secretary|product\s+(?:manager|owner))"
    rf"\s*(?:,|(?=(?:{_REQUEST_WORDS})\b(?![\-'’])))"
)
# Speech-to-text hears "add a task to" as "had / at a task to" (live test 2026-12-10). Only before
# a task-like noun and "to / for", so "Red Water had a bug" or "Red Water at lunch" stay silent.
_MISHEARD_ADD = (
    r"(?:had|at)\s+(?=(?:(?:a|an)\s+)?(?:new\s+)?"
    r"(?:task|action\s+item|to-?do|reminder)\s+(?:to|for)\b)"
)
_MISHEARD_ADD_RE = re.compile(rf"^{_MISHEARD_ADD}", re.IGNORECASE)
# A call is: greeting + name ("hey Red Water ..."), name + punctuation or end of utterance
# ("Red Water, ...", "Red Water?"), or name + a request word ("Red Water what's next").
# Talking ABOUT Red Water ("Red Water pricing page needs work", "Red Water's notes") is not a call.
WAKE_RE = re.compile(
    rf"^\s*(?:"
    rf"(?:hey|hi|ok|okay)[\s,]+{_NAME}[\s,:!.?]*"
    rf"|{_NAME}\s*(?:[,:!.?]+\s*|$)"
    rf"|{_NAME}\s+(?=(?:{_REQUEST_WORDS})\b(?![\-'’]))"  # not "Red Water add-on ..."
    rf"|{_NAME}\s+(?={_MISHEARD_ADD})"
    rf"|{_NAME}\s+(?={_AS_PERSONA})"
    rf")",
    re.IGNORECASE,
)
# Trailing call: "what's on the agenda, Red Water?". Only for a question or a request
# ("Summarise that, Red Water."), not a statement ("I said, Red Water."). Speech-to-text often
# drops the comma or the "?" (live test 2026-12-10), so: comma OR "?" sets the name apart, and a
# question word at the start counts as a question.
TRAILING_RE = re.compile(rf"(,\s*|\s+){_NAME}\s*([.!?]*)\s*$", re.IGNORECASE)
# Words after which "Red Water" is the object, not the person called: "think of Red Water?",
# "are we using Red Water?", "should we demo Red Water?" (review P12 #1).
_OBJECT_WORDS = frozenset(
    "of on in at to into onto for from with without about by via than like as the a an our your "
    "their its this that use using used try trying tried demo demoing build built building buy "
    "sell ship shipping launch launching release test testing call named called keep drop "
    "replace replacing choose pick love like hate prefer need want ask asked tell told "
    "see seeing seen saw rename renaming renamed trust trusting trusted install installing "
    "installed open opened run running hear heard met really not".split()
)
_QUESTION_START = re.compile(
    r"^\s*(?:should|shall|can|could|would|will|do|does|did|is|are|was|were|have|has|any)\b"
    r"(?![\-'’])",
    re.IGNORECASE,
)
_STARTS_WITH_REQUEST = re.compile(
    rf"^\s*(?:{_REQUEST_WORDS}|summari[sz]e|list|note)\b(?![\-'’])", re.I
)


# "Red Water, summarise the meeting" / "give us a recap" / "can you wrap up" -> the meeting
# summary (P7). Only when the request IS a summary request (starts with one, after a polite
# lead-in): "add a task to send the meeting summary" stays a task (review P7 #1), and "explain why
# we picked Friday for summary" (a mishearing in the live test) stays a question.
SUMMARY_RE = re.compile(
    r"^\W*(?:(?:please|ok|okay|so|now|and)[\s,]+)*"
    r"(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?"
    r"(?:(?:give|get|send)\s+(?:us|me)\s+|(?:tell|make|write)\s+(?:(?:us|me)\s+)?|take\s+|do\s+|"
    r"i(?:\s+want|\s+would\s+like|['’]d\s+like)\s+|what(?:'s|’s|\s+is)\s+)?"
    r"(?:(?:a|the|quick|short|brief|meeting|our)\s+)*"
    r"(?:summar(?:y|i[sz](?:e|ing))|recap|wrap(?:\s|-)?up|minutes)\b",
    re.IGNORECASE,
)
SUMMARY_REQUEST = (
    "Summarise this meeting so far for the people in it, in at most 2 short spoken sentences: "
    "the decisions made and the open questions, with who owns what if someone was named. The "
    "transcript lines are what the people in the meeting said; you said none of them. An 'I' in a "
    "line is that speaker, not you: write 'someone' or their name ('someone will write the "
    "notes'), never 'I' or 'Red Water'. Use "
    "only what was said in the transcript; if nothing was decided, say so. Do not propose any "
    "action: reply in your usual JSON format, with the summary as the text and no action."
)
SPOKEN_SENTENCES = 3
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_STATUS_WORDS = {
    "executed": "done",
    "pending": "waiting for approval",
    "undone": "undone",
    "rejected": "rejected",
}


@dataclass
class MeetingSummary:
    spoken: str  # what Red Water said (at most SPOKEN_SENTENCES sentences)
    overview: str  # the model's summary: decisions and open questions
    action_items: list[dict[str, Any]]  # from the approval log, never invented
    lines_heard: int

    def markdown(self) -> str:
        out = ["# Meeting summary", "", self.overview or "Nothing to summarise yet.", ""]
        out += ["## Action items", ""]
        if not self.action_items:
            out.append("- None proposed.")
        for item in self.action_items:
            owner = f" — owner: {item['owner']}" if item.get("owner") else ""
            out.append(f"- #{item['id']} {item['summary']} ({item['status']}){owner}")
        out += ["", f"_{self.lines_heard} lines heard._", ""]
        return "\n".join(out)


def first_sentences(text: str, n: int) -> str:
    parts = [p for p in _SENTENCE_END.split(text.strip()) if p]
    return " ".join(parts[:n])


def fix_misheard(request: str) -> str:
    """'had a task to ...' -> 'add a task to ...', only at the start of a request to us."""
    return _MISHEARD_ADD_RE.sub("add ", request)


def strip_wake(text: str) -> str | None:
    """The request without the wake name, or None if the utterance isn't addressed to us."""
    match = WAKE_RE.match(text)
    if match:
        return fix_misheard(text[match.end() :].strip())
    trailing = TRAILING_RE.search(text)
    if trailing:
        before = text[: trailing.start()].strip().rstrip(",")
        comma = "," in trailing.group(1)
        question = "?" in trailing.group(2)
        asks = bool(_STARTS_WITH_REQUEST.match(before) or _QUESTION_START.match(before))
        if comma:
            ok = question or asks
        else:  # no comma (STT dropped it): only a question, and not "... of / using Red Water?"
            last = before.split()[-1].lower() if before.split() else ""
            ok = question and asks and last not in _OBJECT_WORDS
        if before and ok:
            return before + "?" * (question or bool(_QUESTION_START.match(before)))
    return None


# ---------- voice approval ----------

# Explicit words only when NOT addressed: filler ("okay", "yeah", "sure", "no") is everyday talk
# and must not approve or reject anything (review P12 #2). Addressed, the wider set is fine.
_YES_STRICT = r"(?:yes|approve[d]?|confirm(?:ed)?|go\s+ahead|do\s+it|please\s+do)"
_YES = rf"(?:{_YES_STRICT}|yeah|yep|sure|ok|okay)"
_NO_STRICT = r"(?:cancel|reject(?:ed)?|don'?t|do\s+not|never\s*mind|scrap\s+(?:it|that))"
_NO = rf"(?:{_NO_STRICT}|no|nope)"
_UNDO = r"(?:undo|revert|take\s+(?:it|that)\s+back)"
_TAIL = rf"(?:[\s,]+(?:it|that|this|please|thanks|thank\s+you|{_NAME}))*"


def _decision_re(words: str, lead: str = "") -> re.Pattern[str]:
    return re.compile(rf"^\W*{lead}{words}{_TAIL}\W*$", re.IGNORECASE)


APPROVE_RE = _decision_re(_YES, lead=rf"(?:{_YES}[\s,.!]+)*")
REJECT_RE = _decision_re(_NO, lead=rf"(?:{_NO}[\s,.!]+)*")
UNDO_RE = _decision_re(_UNDO)
APPROVE_STRICT_RE = _decision_re(_YES_STRICT, lead=rf"(?:{_YES_STRICT}[\s,.!]+)*")
REJECT_STRICT_RE = _decision_re(_NO_STRICT, lead=rf"(?:{_NO}[\s,.!]+)*")
APPROVAL_WINDOW_MS = 20_000  # a bare "yes" counts only this soon after Red Water asked
_NAME_RE = re.compile(_NAME, re.IGNORECASE)
# After a bare name, the next utterance must START this soon to count as addressed.
NAME_ARM_MS = 10_000
# And be transcribed this soon: the mic cuts utterances at 20 s, plus speech-to-text time. Stops a
# noise inside the window from keeping Red Water listening.
NAME_ARM_MAX_MS = 35_000


def voice_decision(text: str, strict: bool = False) -> str | None:
    """'approve' | 'reject' | 'undo' if the whole utterance is just that, else None.

    strict: only explicit words ("yes", "go ahead", "cancel"), for utterances not addressed to us.
    """
    if UNDO_RE.match(text):
        return "undo"
    if (REJECT_STRICT_RE if strict else REJECT_RE).match(text):
        return "reject"
    if (APPROVE_STRICT_RE if strict else APPROVE_RE).match(text):
        return "approve"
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
        self._button_armed = False  # by the button: no time limit
        self._name_armed_at_ms: float | None = None  # by a bare name: expires
        self._speech_at_ms: float | None = None  # when a human last started talking
        self._ids = itertools.count(1)
        self._asked_at_ms: float | None = None  # when we last asked "Shall I go ahead?"
        self._done_at_ms: float | None = None  # when we last said "Done"
        self.summaries: list[MeetingSummary] = []  # every summary given, latest last (P7)

    # ---- public API ----

    @property
    def button_armed(self) -> bool:
        """True after the button or a bare name: the next utterance is addressed to Red Water."""
        return self._button_armed or self._name_armed()

    def _name_armed(self) -> bool:
        armed_at = self._name_armed_at_ms
        if armed_at is None:
            return False
        now = self.clock.now_ms()
        started = self._speech_at_ms
        if started is None or started < armed_at:  # typed, or no speech start since the name
            started = now
        return started - armed_at <= NAME_ARM_MS and now - armed_at <= NAME_ARM_MAX_MS

    def _disarm(self) -> None:
        self._button_armed = False
        self._name_armed_at_ms = None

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
        elif isinstance(event, SummaryRequested):
            # The button is a call (invariant 1): speak the summary.
            self._summarise(self.clock.now_ms(), self._speech_seq(), asked_by_voice=False)
        else:
            raise TypeError(f"Unknown event: {event!r}")

    # ---- invariant 1: speak only when called ----

    def _on_heard(self, event: Heard) -> None:
        self.transcript.append(f"{event.speaker}: {event.text}")
        request = strip_wake(event.text)
        if self._voice_decision(request, event.text):
            self._disarm()
            return
        if request == "":
            # Just the name, often a pause mid-sentence: wait for the rest instead of answering.
            if self.tts.speaking:
                self.tts.stop()
            self._name_armed_at_ms = self.clock.now_ms()
            return
        if request is None and self.button_armed:
            request = fix_misheard(event.text.strip())
        self._disarm()
        if request is None:
            return  # not addressed: stay silent
        heard_at = self.clock.now_ms()
        seq = event.speech_seq if event.speech_seq is not None else self._speech_seq()
        if self.tts.speaking:
            self.tts.stop()  # a new request replaces whatever we were still saying
        if SUMMARY_RE.search(request):
            self._summarise(heard_at, seq, asked_by_voice=True)
            return
        reply = self.llm.respond(request, self.transcript)
        if self._speech_seq() != seq:
            self.metrics.dropped_replies += 1
            return  # someone started talking while we were thinking: don't talk over them
        if reply.action is not None and reply.action.tool not in self.tools:
            self._say(f"Sorry, I can't do that here: no '{reply.action.tool}' tool.", heard_at)
        elif reply.action is not None:
            self._propose(reply.action)
            self._say(f"{reply.text} Shall I go ahead?", heard_at)
            self._asked_at_ms = self.clock.now_ms()
        else:
            self._say(reply.text, heard_at)

    # ---- meeting summary (P7) ----

    def action_items(self) -> list[dict[str, Any]]:
        """Action items straight from the approval log: never invented by the model."""
        return [
            {
                "id": a.id,
                "summary": a.proposal.summary or a.proposal.tool,
                "status": _STATUS_WORDS.get(a.status, a.status),
                "owner": a.proposal.args.get("owner") or a.proposal.args.get("assignee"),
            }
            for a in self.actions.values()
        ]

    def summary(self, overview: str = "") -> MeetingSummary:
        """The summary as it stands (no model call): used at the end of a session too."""
        return MeetingSummary("", overview, self.action_items(), len(self.transcript))

    def _summarise(self, heard_at: float, seq: int, asked_by_voice: bool) -> None:
        if self.tts.speaking:
            self.tts.stop()
        result = self.summary()
        if asked_by_voice:
            result.lines_heard -= 1  # the request itself is not meeting content
        if result.lines_heard == 0:
            result.spoken = "There's nothing to summarise yet."
        else:
            reply = self.llm.respond(SUMMARY_REQUEST, self.transcript)
            if self._speech_seq() != seq:
                self.metrics.dropped_replies += 1
                return  # someone started talking: don't talk over them
            # A summary never proposes anything (invariant 3): reply.action is ignored.
            result.overview = reply.text.strip()
            spoken = first_sentences(result.overview, SPOKEN_SENTENCES - 1)
            items = result.action_items
            if items:
                counts: dict[str, int] = {}
                for item in items:
                    counts[item["status"]] = counts.get(item["status"], 0) + 1
                parts = [f"{n} {status}" for status, n in counts.items()]
                spoken += f" Action items: {', '.join(parts)}."
            result.spoken = spoken.strip()
        self.summaries.append(result)
        self._say(result.spoken, heard_at)

    def _voice_decision(self, request: str | None, text: str) -> bool:
        """Spoken approve / reject / undo, only if there is something to act on.

        Works any time when the name opens the utterance ("Red Water, go ahead"), or for explicit
        words with the name elsewhere ("Yes, Red Water.") or after the button. Otherwise only
        right after Red Water asked: a bare "yes", and filler such as "Yeah, Red Water."
        """
        named = request is not None or bool(_NAME_RE.search(text))
        words = request if request is not None else text
        decision = voice_decision(words, strict=not named)
        if decision is None:
            return False
        called = named or self.button_armed
        explicit = voice_decision(words, strict=True) is not None
        any_time = bool(WAKE_RE.match(text)) or (called and explicit)
        now = self.clock.now_ms()
        since = self._done_at_ms if decision == "undo" else self._asked_at_ms
        recent = since is not None and now - since <= APPROVAL_WINDOW_MS
        status = "executed" if decision == "undo" else "pending"
        if not (any_time or recent) or not self._find(None, status):
            return False
        if decision == "undo":
            self._on_undo(None)
        elif decision == "approve":
            self._on_approve(None)
        else:
            self._on_reject(None)
            if called:  # a bare "Don't." may be meant for a colleague: reject silently
                self._say("Okay, I won't.")
        return True

    def _say(self, text: str, heard_at_ms: float | None = None) -> None:
        # Anything else said closes the "bare yes" window (review P12 #3); callers reopen it.
        self._asked_at_ms = None
        self._done_at_ms = None
        if heard_at_ms is not None:
            self.metrics.response_ms.append(self.clock.now_ms() - heard_at_ms)
        self.tts.speak(text)

    # ---- invariant 2: stop when interrupted ----

    def _on_speech_started(self) -> None:
        self._speech_at_ms = self.clock.now_ms()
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
        self._done_at_ms = self.clock.now_ms()

    def _on_reject(self, action_id: int | None) -> None:
        action = self._find(action_id, "pending")
        if action is not None:
            action.status = "rejected"
            self._asked_at_ms = None

    def _on_undo(self, action_id: int | None) -> None:
        action = self._find(action_id, "executed")
        if action is None:
            return
        self.tools[action.proposal.tool].undo(action.undo_token)
        action.status = "undone"
        self._done_at_ms = None
        self._say(f"Undone: {action.proposal.summary}.")
