"""Code-level checks on what Red Water says and proposes, so invariant 3 does not rest on a prompt.

The model has no way to act, so any sentence saying it has acted is false: drop that sentence and
keep the rest. Matching is deliberately about Red Water's own actions, so that recalling or
advising ("Bob booked the room", "ship once testing is done") is left alone.
"""

from __future__ import annotations

import re

# past and "-ing" forms of what Red Water might claim to be doing
_ACTED = (
    r"(?:added|adding|created|creating|set(?:ting)?\s+(?:up|(?:a|the|that)\b)|booked|booking|"
    r"scheduled|scheduling|logged|logging|saved|saving|noted|noting|recorded|recording|"
    r"sent|sending|emailed|emailing|assigned|assigning|updated|updating|filed|filing|"
    r"arranged|arranging|captured|capturing|marked|marking|cancell?ed|cancell?ing|"
    r"(?:put|putting)\s+(?:it|that|this)\b|(?:made|making)\s+(?:a|the)\s+"
    r"(?:note|task|booking|reservation|reminder)|(?:written|wrote|writing|taken|took|taking)\s+"
    r"(?:(?:that|it|this)\s+)?(?:down|care|a\s+note))"
)
_ITEM = r"(?:task|action\s+item|to-?do|reminder)"
_DONE = r"(?:added|created|set(?:\s+up)?|logged|saved|noted|booked|scheduled|recorded)"
_START = r"^\W*(?:(?:ok(?:ay)?|sure|great|alright|yes|yep)\b\W+)?"

_CLAIM_RE = re.compile(
    "|".join(
        (
            # "I've added ...", "I noted ...", "I'm creating ...", "I have gone ahead and ..."
            r"(?<!\bas )\bI(?:['’](?:ve|m)|\s+have|\s+am)?\s+"
            r"(?:(?:just|now|already|also|\w+ly|(?:gone|went)(?:\s+ahead)?\s+and)\s+)*"
            rf"{_ACTED}\b",
            # "I have that noted"
            rf"\bI(?:['’]ve|\s+have)\s+(?:got\s+)?(?:that|it|this)\s+{_DONE}\b",
            # "Task created", "the task has been added", "a reminder is now set"
            rf"\b{_ITEM}\b(?:[^.!?,;]*?\b(?:is|has\s+been|have\s+been)(?:\s+now)?)?\s+{_DONE}\b",
            # "It's been added", "that has been scheduled"
            rf"\b(?:it|that|this)(?:['’]s|\s+has)\s+(?:now\s+)?been\s+{_DONE}\b",
            # "Done.", "All set!", "Added that for you", "Consider it done", "That's done"
            rf"{_START}(?:all\s+)?(?:done|set|sorted)\s*(?:[,.!:;–—-]|$)",
            rf"{_START}{_DONE}\s*(?:[,.!:;]|$|(?:it|that|this|a|an|the|your)\b)",
            rf"{_START}consider\s+it\s+done\b",
            rf"{_START}(?:that|it)(?:['’]s|\s+is)\s+(?:all\s+)?(?:done|sorted|taken\s+care\s+of)\b",
        )
    ),
    re.IGNORECASE,
)

_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+|\n+")

_TASK_INTENT_RE = re.compile(
    r"\b(?:tasks?|action[\s-]?items?|follow(?:s|ed|ing)?[\s-]?ups?|"
    r"remind(?:s|ed|er|ers|ing)?|"
    # plain "to do" is ordinary English ("what are we going to do?")
    r"to-?dos?|(?:a|my|the|our)\s+to\s+dos?|to\s+do\s+list)\b",
    re.IGNORECASE,
)


def claims_completion(sentence: str) -> bool:
    """Does this sentence say Red Water has done (or is doing) something?"""
    return _CLAIM_RE.search(sentence) is not None


def drop_completion_claims(text: str) -> str:
    """The text without the sentences that claim an action; may be empty."""
    sentences = _SENTENCE_END_RE.split(text.strip())
    return " ".join(s for s in sentences if s and not claims_completion(s))


def asks_for_task(request: str) -> bool:
    """Did the request ask for a task? Otherwise a proposed one is unwanted."""
    return _TASK_INTENT_RE.search(request) is not None
