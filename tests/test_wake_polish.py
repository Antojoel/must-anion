"""P13: voice, wake and summary polish (follow-ups from the P12 / P7 reviews and the live test)."""

from __future__ import annotations

import threading

import pytest

from redwater.app import App
from redwater.core import (
    APPROVAL_WINDOW_MS,
    NAME_ARM_MAX_MS,
    NAME_ARM_MS,
    SUMMARY_RE,
    ButtonPressed,
    Heard,
    SpeechStarted,
    strip_wake,
)
from redwater.fakes import FakeClock, FakeLLM, FakeTTS

PROPOSE = "Red Water, add a task to book the room."


def make() -> tuple[App, FakeClock, FakeLLM, FakeTTS, list[str]]:
    clock = FakeClock()
    llm, tts, shown = FakeLLM(clock, latency_ms=0), FakeTTS(clock), []
    app = App(llm, tts, show=shown.append)
    app.assistant.clock = clock
    return app, clock, llm, tts, shown


def say(app: App, *lines: str) -> None:
    for line in lines:
        app.submit(Heard("room", line))
    app.drain()


def statuses(app: App) -> list[str]:
    return [a.status for a in app.assistant.actions.values()]


# ---- more object verbs ----


@pytest.mark.parametrize(
    "text",
    [
        "Should we rename Red Water?",
        "Can we trust Red Water?",
        "Did you see Red Water?",
        "Have you seen Red Water?",
        "Did Bob install Red Water?",
        "Are you running Red Water?",
        "Did anyone open Red Water?",
        "Did you hear Red Water?",
        "Have you met Red Water?",
        "Is it really Red Water?",
        "Why not Red Water?",
    ],
)
def test_name_as_object_is_not_a_call(text: str) -> None:
    assert strip_wake(text) is None


# ---- "Yeah, Red Water." respects the window ----


@pytest.mark.parametrize("text", ["Yeah, Red Water.", "Sure, Red Water.", "No, Red Water."])
def test_filler_with_trailing_name_does_nothing_outside_the_window(text: str) -> None:
    app, clock, llm, tts, _ = make()
    say(app, PROPOSE)
    clock.advance(APPROVAL_WINDOW_MS + 1)
    say(app, text)
    assert statuses(app) == ["pending"] and app.tool.tasks == {}
    assert len(tts.spoken) == 1 and len(llm.calls) == 1


def test_yeah_red_water_inside_the_window_approves() -> None:
    app, _, _, _, _ = make()
    say(app, PROPOSE, "Yeah, Red Water.")
    assert statuses(app) == ["executed"]


@pytest.mark.parametrize("text", ["Red Water, yeah.", "Yes, Red Water."])
def test_leading_name_or_explicit_word_works_any_time(text: str) -> None:
    app, clock, _, _, _ = make()
    say(app, PROPOSE)
    clock.advance(APPROVAL_WINDOW_MS + 1)
    say(app, text)
    assert statuses(app) == ["executed"]


# ---- bare "Don't." rejects silently ----


@pytest.mark.parametrize("text", ["Don't.", "Cancel that."])
def test_bare_reject_is_silent_but_shown(text: str) -> None:
    app, _, _, tts, shown = make()
    say(app, PROPOSE, text)
    assert statuses(app) == ["rejected"] and len(tts.spoken) == 1  # only the proposal
    assert any("rejected" in line for line in shown)


def test_addressed_dont_is_answered() -> None:
    app, _, _, tts, _ = make()
    say(app, PROPOSE, "Red Water, don't.")
    assert statuses(app) == ["rejected"] and tts.spoken[-1] == "Okay, I won't."


# ---- summary phrasings ----


@pytest.mark.parametrize(
    "phrase",
    [
        "tell me the summary",
        "make a summary",
        "write a summary",
        "I want a summary",
        "I'd like a recap",
        "I would like the minutes",
        "summarising please",
        "summarizing please",
    ],
)
def test_summary_phrasings(phrase: str) -> None:
    assert SUMMARY_RE.search(phrase)
    app, _, _, _, _ = make()
    say(app, "We ship on Friday.", f"Red Water, {phrase}.")
    assert len(app.assistant.summaries) == 1


@pytest.mark.parametrize(
    "phrase",
    [
        "tell me about the minutes",
        "make a task to send the summary",
        "write a task for the recap",
        "I want a task to wrap up the docs",
    ],
)
def test_new_openers_do_not_take_over_other_requests(phrase: str) -> None:
    assert not SUMMARY_RE.search(phrase)


# ---- misheard "add" ----


@pytest.mark.parametrize(
    "text",
    [
        "Redwater had a task to book the room.",
        "Red Water at a task to book the room.",
        "Red Water, had a task to book the room.",
        "Hey Red Water at a task to book the room.",
    ],
)
def test_misheard_add_is_a_proposal_that_waits_for_approval(text: str) -> None:
    app, _, llm, _, _ = make()
    say(app, text)
    assert llm.calls == ["add a task to book the room."]
    assert statuses(app) == ["pending"] and app.tool.tasks == {}


@pytest.mark.parametrize(
    "text",
    [
        "Red Water had a bug yesterday.",
        "Red Water had a task running all night.",
        "Red Water at lunch was quiet.",
        "We had a task to book the room.",
    ],
)
def test_had_or_at_elsewhere_is_not_a_call(text: str) -> None:
    assert strip_wake(text) is None


# ---- a bare name arms the button ----


@pytest.mark.parametrize("name", ["Red water", "Red Water?", "Redwater.", "Hey Red Water."])
def test_bare_name_waits_for_the_next_utterance(name: str) -> None:
    app, _, llm, tts, shown = make()
    messages: list[dict] = []
    app.subscribe(messages.append)
    say(app, name)
    assert llm.calls == [] and tts.spoken == [] and app.assistant.button_armed
    assert {"button"} <= {m["type"] for m in messages}
    assert "thinking" not in [m.get("state") for m in messages]
    assert any("next line goes to Red Water" in line for line in shown)
    say(app, "what you can do", "and then lunch")
    assert llm.calls == ["what you can do"] and len(tts.spoken) == 1


def test_split_misheard_add_after_bare_name() -> None:
    app, _, llm, _, _ = make()
    say(app, "Red Water.", "had a task to book the room")
    assert llm.calls == ["add a task to book the room"] and statuses(app) == ["pending"]


@pytest.mark.parametrize("arm", [["Red Water."], []])
def test_explicit_approval_after_bare_name_or_button_works_any_time(arm: list[str]) -> None:
    app, clock, _, _, _ = make()
    say(app, PROPOSE)
    clock.advance(APPROVAL_WINDOW_MS + 1)
    if not arm:
        app.submit(ButtonPressed())
    say(app, *arm, "Go ahead.")
    assert statuses(app) == ["executed"]


def test_filler_after_bare_name_never_approves_outside_the_window() -> None:
    app, clock, _, _, _ = make()
    say(app, PROPOSE)
    clock.advance(APPROVAL_WINDOW_MS + 1)
    say(app, "Red Water.", "Okay.")
    assert statuses(app) == ["pending"] and app.tool.tasks == {}


# ---- a bare-name call expires; the button does not ----


def test_talk_after_the_name_window_is_ignored() -> None:
    app, clock, llm, tts, _ = make()
    say(app, "Red Water.")
    clock.advance(NAME_ARM_MS + 1)
    assert not app.assistant.button_armed
    say(app, "We ship on Friday.")
    assert llm.calls == [] and tts.spoken == []


def test_talk_at_the_end_of_the_name_window_is_answered() -> None:
    app, clock, llm, _, _ = make()
    say(app, "Red Water.")
    clock.advance(NAME_ARM_MS)
    say(app, "what you can do")
    assert llm.calls == ["what you can do"]


@pytest.mark.parametrize(
    ("starts_after", "heard_after", "answered"),
    [
        (NAME_ARM_MS, NAME_ARM_MS + 15_000, True),  # long sentence, started in time
        (NAME_ARM_MS + 1, NAME_ARM_MS + 2, False),  # started too late
        (1_000, NAME_ARM_MAX_MS + 1, False),  # a noise in time must not keep it armed
    ],
)
def test_name_window_is_measured_to_the_start_of_speech(
    starts_after: int, heard_after: int, answered: bool
) -> None:
    app, clock, llm, _, _ = make()
    say(app, "Red Water.")
    clock.advance(starts_after)
    app.submit(SpeechStarted("room"))
    app.drain()
    clock.advance(heard_after - starts_after)
    say(app, "what you can do")
    assert bool(llm.calls) is answered


def test_button_does_not_expire_even_with_a_bare_name_after_it() -> None:
    app, clock, llm, _, _ = make()
    app.submit(ButtonPressed())
    say(app, "Red Water.")
    clock.advance(NAME_ARM_MAX_MS * 10)
    app.tick()
    assert app.assistant.button_armed
    say(app, "what you can do")
    assert llm.calls == ["what you can do"]


def test_expiry_clears_the_listening_indicator_once() -> None:
    app, clock, _, _, shown = make()
    messages: list[dict] = []
    app.subscribe(messages.append)
    say(app, "Red Water.")
    app.tick()
    assert "disarmed" not in [m["type"] for m in messages]
    clock.advance(NAME_ARM_MS + 1)
    app.tick()
    app.tick()
    assert [m["type"] for m in messages].count("disarmed") == 1
    assert any("stopped listening" in line for line in shown)


def test_using_the_call_does_not_report_expiry() -> None:
    app, _, _, _, _ = make()
    messages: list[dict] = []
    app.subscribe(messages.append)
    say(app, "Red Water.", "what you can do")
    app.tick()
    assert "disarmed" not in [m["type"] for m in messages]


def test_idle_core_thread_clears_the_indicator() -> None:
    app, clock, _, _, _ = make()
    listening, cleared = threading.Event(), threading.Event()
    events = {"button": listening, "disarmed": cleared}
    app.subscribe(lambda m: events[m["type"]].set() if m["type"] in events else None)
    app.start()
    app.submit(Heard("room", "Red Water."))
    assert listening.wait(5)
    clock.advance(NAME_ARM_MS + 1)
    assert cleared.wait(5)
    app.close()
