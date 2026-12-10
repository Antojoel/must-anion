"""Code-level checks on what Red Water says and proposes, so invariant 3 does not rest on a prompt.

The model has no way to act, so any sentence saying it has acted, or promising that it will, is
false: drop that sentence and keep the rest. Matching is deliberately about Red Water's own actions
("I ...", "we ..."), so that recalling or advising ("Bob booked the room", "I noted earlier that
Bob owns it", "ship once testing is done") is left alone.
"""

from __future__ import annotations

import re

# past and "-ing" forms of what Red Water might claim to be doing
_ACTED = (
    r"(?:added|adding|created|creating|set(?:ting)?\s+(?:up|(?:a|the|that)\b)|booked|booking|"
    r"scheduled|scheduling|logged|logging|saved|saving|noted|noting|recorded|recording|"
    r"sent|sending|emailed|emailing|assigned|assigning|updated|updating|filed|filing|"
    r"arranged|arranging|captured|capturing|marked|marking|cancell?ed|cancell?ing|"
    r"tracked|tracking|done\s+(?:it|that|this)\b|"
    r"(?:put|putting)\s+(?:it|that|this)\b|(?:made|making)\s+(?:a|the)\s+"
    r"(?:note|task|booking|reservation|reminder)|(?:written|wrote|writing|taken|took|taking)\s+"
    r"(?:(?:that|it|this)\s+)?(?:down|care|a\s+note))"
)
# base forms, for promises ("I'll add that")
_ACT = (
    r"(?:add|create|set\s+(?:up|a|an|the|that|this|it)|book|schedule|log|save|note|record|send|"
    r"email|assign|update|file|arrange|capture|mark|cancel|track|remind|follow\s+up|"
    r"do\s+(?:it|that|this)|put\s+(?:it|that|this)|make\s+(?:a|the|that)\s+"
    r"(?:note|task|booking|reservation|reminder)|(?:write|take|jot)\s+"
    r"(?:(?:that|it|this)\s+)?(?:down|care|a\s+note))"
)
_ADVERBS = r"(?:(?:just|now|then|already|also|\w+ly|(?:gone|went|go)(?:\s+ahead)?\s+and)\s+)*"
_FUTURE = r"(?:['’]ll|\s+will|\s+shall|(?:['’]m|\s+am|['’]re|\s+are)\s+going\s+to)"
# "we" is often the team, not Red Water: only count it when what is acted on is something
# Red Water could claim ("we've added it", not "we have recorded two incidents")
_OWN_OBJECT = (
    r"(?=[^.!?,;:]{0,40}?\b(?:it|that|this|them|task|action\s+item|to-?do|reminder|note|"
    r"follow[\s-]?up|ticket|room|meeting|invite)\b)"
)
# "once we've booked the room, ..." is a condition, not a claim
_NOT_CONDITIONAL = r"(?<!\bas )(?<!\bonce )(?<!\bafter )(?<!\bif )(?<!\bwhen )(?<!\buntil )"
_ITEM = r"(?:task|action\s+item|to-?do|reminder)"
_DONE = r"(?:added|created|set(?:\s+up)?|logged|saved|noted|booked|scheduled|recorded)"
_START = r"^\W*(?:(?:ok(?:ay)?|sure|great|alright|yes|yep)\b\W+)?"

_CLAIM_RE = re.compile(
    "|".join(
        (
            # "I've added ...", "I noted ...", "I'm creating ...", "I have gone ahead and ..."
            rf"(?<!\bas )\bI(?:['’](?:ve|m)|\s+have|\s+am)?\s+{_ADVERBS}{_ACTED}\b",
            # "I'll add it", "I am going to book the room", "I'll be sending that"
            rf"\bI{_FUTURE}\s+{_ADVERBS}(?:{_ACT}|be\s+{_ACTED})\b",
            # "We've added it", "we're creating a task", "we'll book the room"
            rf"{_NOT_CONDITIONAL}\bwe(?:['’](?:ve|re)|\s+have|\s+are)?\s+{_ADVERBS}"
            rf"{_OWN_OBJECT}{_ACTED}\b",
            rf"{_NOT_CONDITIONAL}\bwe{_FUTURE}\s+{_ADVERBS}{_OWN_OBJECT}(?:{_ACT}|be\s+{_ACTED})\b",
            # "It will be added", "the task'll be created"
            rf"\b(?:it|that|this|{_ITEM})(?:['’]ll|\s+will)\s+(?:now\s+)?be\s+{_DONE}\b",
            # "I have that noted"
            rf"\b(?:I|we)(?:['’]ve|\s+have)\s+(?:got\s+)?(?:that|it|this)\s+{_DONE}\b",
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

# "I'll note one risk: ..." only introduces an answer. These narrow forms are not promises; only
# the opening is ignored, so a claim later in the sentence still counts. Anything else is a promise.
_SPEECH_VERB = r"(?:note|remind|mark|follow\s+up|update)"
# before a colon, these show something is really being acted on ("I'll note the action: ...")
_ACTED_ON = (
    r"(?:tasks?|actions?|to-?dos?|reminders?|follow[\s-]?ups?|tickets?|invites?|calendar|list|"
    r"board|minutes|notes|plan|doc(?:ument)?|down|later|tomorrow|done|completed?|with)"
)
# "and send the invite" after the introduction is still a promise
_NO_SECOND_ACT = rf"(?![^.!?]*\b(?:and|then)\s+(?:(?:also|then)\s+)*{_ACT}\b)"
# "that" must start a clause: "I'll note that Friday is tight", not "I'll note that one."
_THAT_CLAUSE = (
    r"that\s+(?:(?=(?:we|you|they|he|she|there)\b)|"
    r"(?!(?:in|on|for|as|to|one|down)\b)(?![^.!?]*\bdown\s*(?:[.!?,]|$))"
    r"(?=[^.!?]*?(?:n['’]t\b|\b(?:is|are|was|were|has|have|had|will|can|cannot|could|should|"
    r"would|may|might|must|needs?|owns?|leaves?|depends?|remains?)\b)))"
)
_INTRO_RE = re.compile(
    rf"\b(?:I|we){_FUTURE}\s+{_ADVERBS}(?:"
    # "I'll note one risk: there is no buffer"
    rf"{_SPEECH_VERB}\b(?![^:.!?]*\b{_ACTED_ON}\b)[^:.!?]{{0,60}}:(?=\s*\w)|"
    # "I'll remind everyone that Friday is tight"
    rf"{_NO_SECOND_ACT}(?:note|(?:remind|update)\s+(?:you|everyone|everybody|us|the\s+team))\s+"
    rf"{_THAT_CLAUSE}|"
    # "I'll mark this as high risk because ..."
    rf"{_NO_SECOND_ACT}mark\s+(?!(?:the\s+)?{_ACTED_ON}\b)(?:[\w'’-]+\s+){{1,3}}as\s+(?:an?\s+)?"
    r"(?:(?:high|medium|low|major|minor|big|serious|key|real)[\s-]+)?"
    r"(?:risk|risky|concern|blocker)\b(?=\s*:|,?\s+(?:because|since)\b)"
    r")",
    re.IGNORECASE,
)

# Honest recall of what was said: only note-taking verbs with a clear "back then"
_PAST = (
    r"(?:earlier|previously|yesterday|last\s+(?:week|time|meeting)|"
    r"before(?=\s+that\b|\s*(?:[.,!?]|$)))"
)
_NOTED = r"\b(?:I|we)(?:['’]ve|\s+have)?\s+(?:noted|recorded)"
_RECALL_RE = re.compile(
    rf"{_NOTED}\s+(?:(?:that|this|it)\s+)?{_PAST}|"
    rf"\b(?:earlier|previously|yesterday|last\s+(?:week|time|meeting))\b,?\s+{_NOTED}\b",
    re.IGNORECASE,
)

# A whole sentence that only offers what the code-written proposal sentence is about to offer.
# Anything more ("I can add that, but Friday is risky") is kept.
_THING = r"(?:task|action\s+item|to-?do|reminder|follow[\s-]?up)"
_OFFER_RE = re.compile(
    rf"{_START}(?:I\s+(?:can|could)|(?:shall|should|can)\s+I|"
    r"(?:would\s+you\s+like|do\s+you\s+want)\s+me\s+to)\s+(?:also\s+)?"
    r"(?:add|create|set\s+up|log|track|make|note|record|put|propose)\s+"
    rf"(?:(?:it|that|this|them)(?:\s+{_THING})?|(?:(?:a|an|the)\s+)?(?:new\s+)?{_THING})"
    r"(?:\s+(?:up|down))?"
    r"(?:\s*:[^.!?]*|\s+(?:for|to|called|named|if|now|as)\b(?:(?!\bbut\b)[^,;:.!?])*)?"
    r"\s*[.!?]*$",
    re.IGNORECASE,
)

# The approval question, which core adds itself. `lead` is whatever the model said before it.
_APPROVAL_RE = re.compile(
    r"^(?P<lead>.*?)(?:^\W*|\s*[,;:–—]\s*|\s+-\s+)(?:(?:so|and|ok(?:ay)?)\b,?\s*)?"
    r"(?:(?:shall|should|can|may)\s+I|(?:would\s+you\s+like|do\s+you\s+want)\s+me\s+to)\s+"
    r"(?:go\s+ahead|proceed)(?:\s+(?:with|and)\b[^,;.!?]*)?(?:\s+now)?\s*[.!?]*$",
    re.IGNORECASE,
)
_CONDITION_RE = re.compile(r"^\W*(?:if|unless|once|when|before|after)\b", re.IGNORECASE)

_NOTE_REQUEST_RE = re.compile(
    r"^\W*(?:(?:please|also|and|(?:can|could|would|will)\s+you|as\s+(?:the\s+)?secretary)\b\W*)*"
    r"(?:note|(?:make|take)\s+a\s+note|jot\s+down\s+that|remember\s+that)\b",
    re.IGNORECASE,
)

_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+|\n+")

_TASK_INTENT_RE = re.compile(
    r"\b(?:tasks?|action[\s-]?items?|follow(?:s|ed|ing)?[\s-]?ups?|"
    r"remind(?:s|ed|er|ers|ing)?|as\s+an\s+action|"
    # "track this", not "are we on track?" or "our track record"
    r"(?<!on )(?<!off )(?<!fast )(?<!fast-)(?<!right )(?<!the )(?<!a )track(?:ing)?(?!\s+record)|"
    # plain "to do" is ordinary English ("what are we going to do?")
    r"to-?dos?|(?:a|my|the|our)\s+to\s+dos?|to\s+do\s+list)\b",
    re.IGNORECASE,
)


def claims_completion(sentence: str) -> bool:
    """Does this sentence say Red Water has done, is doing or will do something?"""
    rest = _INTRO_RE.sub("", _RECALL_RE.sub("", sentence))
    return _CLAIM_RE.search(rest) is not None


def drop_completion_claims(text: str) -> str:
    """The text without the sentences that claim an action; may be empty."""
    return " ".join(s for s in _sentences(text) if not claims_completion(s))


def drop_offers(text: str) -> str:
    """The text without repeats of the proposal or approval question; may be empty."""
    kept = (_drop_approval_question(s) for s in _sentences(text))
    return " ".join(s for s in kept if s and not _OFFER_RE.search(s))


def _drop_approval_question(sentence: str) -> str:
    match = _APPROVAL_RE.search(sentence)
    if match is None:
        return sentence
    lead = match["lead"].strip()
    return "" if _CONDITION_RE.search(lead) else lead


def is_note_request(request: str) -> bool:
    """Was Red Water asked to note something ("note that ...", "remember that ...")?"""
    return _NOTE_REQUEST_RE.search(request) is not None


def _sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_END_RE.split(text.strip()) if s]


def asks_for_task(request: str) -> bool:
    """Did the request ask for a task? Otherwise a proposed one is unwanted."""
    return _TASK_INTENT_RE.search(request) is not None
