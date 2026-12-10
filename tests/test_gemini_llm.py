"""GeminiLLM against an injected fake client: offline, no API key."""

import json
import threading
from types import SimpleNamespace

import pytest
from google.genai import types

from redwater import gemini_llm
from redwater.core import Approve, Assistant, Heard
from redwater.fakes import FakeClock, FakeTTS
from redwater.gemini_llm import (
    ERROR_TEXT,
    NO_ANSWER_TEXT,
    NOT_DONE_TEXT,
    NOTED_TEXT,
    TIMEOUT_TEXT,
    GeminiLLM,
)
from redwater.personas import PM, SECRETARY
from redwater.speech_guard import claims_completion
from redwater.tools import MockTaskTool


class FakeClient:
    """Stands in for `genai.Client`: records requests and returns scripted text."""

    def __init__(self, text=None, error=None, clock=None, latency_ms=0.0, block=None):
        self.models = self
        self.text = text
        self.error = error
        self.clock = clock
        self.latency_ms = latency_ms
        self.block: threading.Event | None = block
        self.requests: list[dict] = []

    def generate_content(self, *, model, contents, config):
        self.requests.append({"model": model, "contents": contents, "config": config})
        if self.clock:
            self.clock.advance(self.latency_ms)
        if self.block:
            self.block.wait(timeout=5)
        if self.error:
            raise self.error
        return SimpleNamespace(text=self.text)


def answer(spoken="Sure.", task_title=""):
    return json.dumps({"spoken": spoken, "task_title": task_title})


ASKED_ONCE = "I can create a task: Book the room. Shall I go ahead?"


def asked_aloud(spoken):
    """The spoken proposal, without the action number core may append."""
    return spoken.removesuffix(" (action #1)")


def test_secretary_request_uses_fast_model_and_minimal_thinking():
    client = FakeClient(answer("We meet Monday."))
    llm = GeminiLLM(client, fast_model="fast-m", deep_model="deep-m")

    reply = llm.respond("when do we meet?", ["alice: we meet Monday"])

    assert (reply.text, reply.persona, reply.action) == ("We meet Monday.", "secretary", None)
    request = client.requests[0]
    config = request["config"]
    assert request["model"] == "fast-m"
    assert config.system_instruction == SECRETARY.system_prompt
    assert config.thinking_config.thinking_level == types.ThinkingLevel.MINIMAL
    assert config.response_mime_type == "application/json"
    assert set(config.response_json_schema["properties"]) == {"spoken", "task_title"}
    assert config.http_options.timeout >= 10_000
    assert "alice: we meet Monday" in request["contents"]
    assert "when do we meet?" in request["contents"]


def test_pm_request_uses_deep_model_and_more_thinking():
    client = FakeClient(answer("I recommend option A."))
    llm = GeminiLLM(client, fast_model="fast-m", deep_model="deep-m")

    reply = llm.respond("should we ship on Friday?", [])

    assert reply.persona == "pm"
    assert client.requests[0]["model"] == "deep-m"
    config = client.requests[0]["config"]
    assert config.system_instruction == PM.system_prompt
    assert config.thinking_config.thinking_level == types.ThinkingLevel.MEDIUM


def test_only_recent_transcript_is_sent():
    client = FakeClient(answer())
    transcript = [f"alice: line {i:03}" for i in range(100)]

    GeminiLLM(client).respond("recap", transcript)

    contents = client.requests[0]["contents"]
    assert "line 099" in contents and "line 080" in contents
    assert "line 079" not in contents


def test_task_title_becomes_a_proposal():
    client = FakeClient(answer("I can add that.", "  Book the room "))

    reply = GeminiLLM(client).respond("create a task to book the room", [])

    assert reply.action is not None
    assert reply.action.tool == "create_task"
    assert reply.action.args == {"title": "Book the room"}
    assert reply.action.summary == "Create task 'Book the room'"
    assert reply.text == "I can create a task: Book the room."


@pytest.mark.parametrize("title", ["Book the room", "Book the room."])
def test_proposal_without_words_still_says_something(title):
    reply = GeminiLLM(FakeClient(answer("", title))).respond("add a task", [])

    assert reply.text == "I can create a task: Book the room."


@pytest.mark.parametrize(
    "model_words",
    [
        "Done, task created.",
        "I have noted that down and set up a task to book the room.",  # seen live
        "I've added it.",
    ],
)
def test_invariant_proposed_action_runs_only_after_approval(model_words):
    clock = FakeClock()
    tool = MockTaskTool()
    tts = FakeTTS(clock)
    llm = GeminiLLM(FakeClient(answer(model_words, "Book the room")), clock=clock)
    assistant = Assistant(llm, tts, {tool.name: tool}, clock)

    assistant.handle(Heard("alice", "Red Water, create a task to book the room"))

    assert len(tts.spoken) == 1
    assert not claims_completion(tts.spoken[0])
    assert tts.spoken[0] == "I can create a task: Book the room. Shall I go ahead?"
    assert tool.tasks == {}
    assert [a.status for a in assistant.actions.values()] == ["pending"]
    assistant.handle(Approve())
    assert list(tool.tasks.values()) == ["Book the room"]


ADVICE = "Friday is risky. We could ship Monday instead. I recommend Monday."


def test_pm_keeps_its_recommendation_alongside_a_requested_task():
    client = FakeClient(answer(ADVICE, "Review the release"))

    reply = GeminiLLM(client).respond("should we ship Friday? add a task to review it", [])

    assert reply.persona == "pm" and reply.action is not None
    assert reply.text == f"{ADVICE} I can create a task: Review the release."


def test_only_the_completion_sentence_is_removed_next_to_a_proposal():
    spoken = "I recommend Monday. I've scheduled a review. Friday leaves no buffer"

    reply = GeminiLLM(FakeClient(answer(spoken, "Review"))).respond("follow up on this", [])

    assert reply.text == "I recommend Monday. Friday leaves no buffer. I can create a task: Review."


@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("I've added that task.", NOT_DONE_TEXT),
        ("Done! The task has been created.", NOT_DONE_TEXT),
        ("I recommend Monday. I've scheduled a review.", "I recommend Monday."),
    ],
)
def test_invariant_false_completion_claim_without_a_proposal_is_not_spoken(spoken, expected):
    clock = FakeClock()
    tts = FakeTTS(clock)
    llm = GeminiLLM(FakeClient(answer(spoken)), clock=clock)
    assistant = Assistant(llm, tts, {}, clock)

    assistant.handle(Heard("alice", "Red Water, add a task to book the room"))

    assert tts.spoken == [expected]
    assert assistant.actions == {}


@pytest.mark.parametrize(
    "request_text",
    ["should we ship on Friday?", "what are we going to do about the release?"],
)
def test_invariant_unrequested_proposal_is_dropped_and_the_answer_kept(request_text):
    clock = FakeClock()
    tool = MockTaskTool()
    tts = FakeTTS(clock)
    llm = GeminiLLM(FakeClient(answer(ADVICE, "Schedule a review")), clock=clock)
    assistant = Assistant(llm, tts, {tool.name: tool}, clock)

    assistant.handle(Heard("alice", f"Red Water, {request_text}"))
    assistant.handle(Approve())

    assert tts.spoken == [ADVICE]
    assert assistant.actions == {} and tool.tasks == {}


@pytest.mark.parametrize("spoken", ["Noted.", "I'll note that.", "We've recorded it."])
def test_note_request_gets_a_neutral_reply(spoken):
    clock = FakeClock()
    tts = FakeTTS(clock)
    llm = GeminiLLM(FakeClient(answer(spoken)), clock=clock)
    assistant = Assistant(llm, tts, {}, clock)

    assistant.handle(Heard("alice", "Red Water, note that Bob owns the budget"))

    assert tts.spoken == [NOTED_TEXT]
    assert not claims_completion(NOTED_TEXT)
    assert assistant.actions == {}


@pytest.mark.parametrize(
    "request_text", ["jot down that Bob owns the budget", "remember that we meet Monday"]
)
def test_other_note_wordings_get_the_note_reply(request_text):
    reply = GeminiLLM(FakeClient(answer("Noted."))).respond(request_text, [])

    assert (reply.text, reply.action) == (NOTED_TEXT, None)


@pytest.mark.parametrize(
    ("request_text", "spoken"),
    [
        ("what's the biggest risk for Friday?", "I'll note one risk: there is no test buffer."),
        ("should we ship Friday?", "I'll remind everyone that Friday is tight."),
        ("how risky is Friday?", "I'll mark this as high risk because testing is not done."),
        ("can we ship Friday?", "I'll follow up on that question: the answer is no."),
    ],
)
def test_answer_introduced_by_a_speech_verb_is_kept(request_text, spoken):
    reply = GeminiLLM(FakeClient(answer(spoken))).respond(request_text, [])

    assert (reply.text, reply.action) == (spoken, None)


@pytest.mark.parametrize("spoken", ["I've booked it.", "I'll add that now."])
def test_invariant_claim_without_a_task_request_gets_a_neutral_reply(spoken):
    reply = GeminiLLM(FakeClient(answer(spoken))).respond("book the room", [])

    assert (reply.text, reply.action) == (NO_ANSWER_TEXT, None)
    assert not claims_completion(NO_ANSWER_TEXT)


@pytest.mark.parametrize(
    "model_words", ["Shall I go ahead?", "I can add that, shall I go ahead?", "Should I proceed?"]
)
def test_invariant_approval_is_asked_once_and_still_required(model_words):
    clock = FakeClock()
    tool = MockTaskTool()
    tts = FakeTTS(clock)
    llm = GeminiLLM(FakeClient(answer(model_words, "Book the room")), clock=clock)
    assistant = Assistant(llm, tts, {tool.name: tool}, clock)

    assistant.handle(Heard("alice", "Red Water, create a task to book the room"))

    assert [asked_aloud(t) for t in tts.spoken] == [ASKED_ONCE]
    assert tool.tasks == {}
    assistant.handle(Approve())
    assert list(tool.tasks.values()) == ["Book the room"]


@pytest.mark.parametrize("spoken", ["I'll add that now.", "We've added it."])
def test_invariant_promise_without_a_proposal_is_not_spoken(spoken):
    reply = GeminiLLM(FakeClient(answer(spoken))).respond("add a task to book the room", [])

    assert (reply.text, reply.action) == (NOT_DONE_TEXT, None)


@pytest.mark.parametrize(
    "request_text",
    ["track the room booking", "track this as an action", "keep track of the room booking"],
)
def test_invariant_track_request_proposes_and_waits_for_approval(request_text):
    clock = FakeClock()
    tool = MockTaskTool()
    tts = FakeTTS(clock)
    llm = GeminiLLM(FakeClient(answer("I can track that.", "Book the room")), clock=clock)
    assistant = Assistant(llm, tts, {tool.name: tool}, clock)

    assistant.handle(Heard("alice", f"Red Water, {request_text}"))

    assert [asked_aloud(t) for t in tts.spoken] == [ASKED_ONCE]
    assert tool.tasks == {}
    assistant.handle(Approve())
    assert list(tool.tasks.values()) == ["Book the room"]


def test_invariant_model_is_not_called_unless_red_water_is():
    clock = FakeClock()
    client = FakeClient(answer())
    tts = FakeTTS(clock)
    assistant = Assistant(GeminiLLM(client, clock=clock), tts, {}, clock)

    assistant.handle(Heard("alice", "we should analyse the risks"))

    assert client.requests == [] and tts.spoken == []


@pytest.mark.parametrize(
    "client",
    [
        FakeClient(error=RuntimeError("503 unavailable")),
        FakeClient(error=ConnectionError("offline")),
        FakeClient(text=None),  # e.g. blocked response
        FakeClient(text="not json"),
        FakeClient(text="[1, 2]"),
        FakeClient(text='{"task_title": "x"}'),
        FakeClient(text='{"spoken": "ok", "task_title": 7}'),
        FakeClient(text=answer("   ")),
    ],
)
def test_failures_become_a_spoken_fallback_without_action(client):
    llm = GeminiLLM(client)

    reply = llm.respond("what are the risks?", [])

    assert (reply.text, reply.action, reply.persona) == (ERROR_TEXT, None, "pm")
    assert [c.ok for c in llm.calls] == [False]


def test_slow_call_times_out_and_the_next_call_still_works():
    release = threading.Event()
    client = FakeClient(answer("late"), block=release)
    llm = GeminiLLM(client, fast_timeout_s=0.05)

    reply = llm.respond("hello", [])

    assert (reply.text, reply.action) == (TIMEOUT_TEXT, None)
    assert llm.calls[0].ok is False
    release.set()
    client.block, client.text = None, answer("back")
    assert llm.respond("hello again", []).text == "back"


def test_client_creation_failure_does_not_crash(monkeypatch):
    def boom(**_kwargs):
        raise ValueError("Missing key inputs argument")

    monkeypatch.setattr(gemini_llm.genai, "Client", boom)

    assert GeminiLLM().respond("hello", []).text == ERROR_TEXT


def test_latency_is_recorded_per_call():
    clock = FakeClock()
    llm = GeminiLLM(
        FakeClient(answer(), clock=clock, latency_ms=420),
        fast_model="fast-m",
        deep_model="deep-m",
        clock=clock,
    )

    llm.respond("hello", [])
    llm.respond("compare A and B", [])

    assert [(c.persona, c.model, c.latency_ms, c.ok) for c in llm.calls] == [
        ("secretary", "fast-m", 420, True),
        ("pm", "deep-m", 420, True),
    ]


@pytest.fixture
def no_dotenv(monkeypatch):
    """Keep a developer's real .env out of these tests."""
    monkeypatch.setattr(gemini_llm, "load_dotenv", lambda: None)


def test_models_come_from_env(no_dotenv, monkeypatch):
    monkeypatch.setenv("REDWATER_FAST_MODEL", "env-fast")
    monkeypatch.setenv("REDWATER_DEEP_MODEL", "env-deep")

    llm = GeminiLLM.from_env(FakeClient(answer()))

    assert (llm.fast_model, llm.deep_model) == ("env-fast", "env-deep")


def test_empty_or_missing_model_env_uses_default(no_dotenv, monkeypatch):
    monkeypatch.setenv("REDWATER_FAST_MODEL", "")
    monkeypatch.delenv("REDWATER_DEEP_MODEL", raising=False)

    llm = GeminiLLM.from_env(FakeClient(answer()))

    assert llm.fast_model == llm.deep_model == "gemini-3.5-flash-lite"


class BusyOnceClient(FakeClient):
    """First call fails like the live 503 'model overloaded' error, then succeeds."""

    def __init__(self, text, error):
        super().__init__(text)
        self.first_error = error

    def generate_content(self, *, model, contents, config):
        self.requests.append({"model": model})
        if self.first_error is not None:
            error, self.first_error = self.first_error, None
            raise error
        return SimpleNamespace(text=self.text)


def test_busy_service_is_retried_once(monkeypatch):
    monkeypatch.setattr("redwater.gemini_llm.RETRY_DELAY_S", 0)
    client = BusyOnceClient(answer("We meet Monday."), RuntimeError("503 UNAVAILABLE high demand"))
    llm = GeminiLLM(client)
    reply = llm.respond("when do we meet?", [])
    assert reply.text == "We meet Monday."
    assert len(client.requests) == 2 and llm.calls[-1].attempts == 2 and llm.calls[-1].ok


def test_other_errors_are_not_retried(monkeypatch):
    monkeypatch.setattr("redwater.gemini_llm.RETRY_DELAY_S", 0)
    client = BusyOnceClient(answer("x"), ValueError("400 INVALID_ARGUMENT"))
    llm = GeminiLLM(client)
    llm.respond("when do we meet?", [])
    assert len(client.requests) == 1 and not llm.calls[-1].ok


def test_retry_stays_within_the_time_limit(monkeypatch):
    """Review P2 #3: the retry only gets the time that is left."""
    from redwater.fakes import FakeClock

    monkeypatch.setattr("redwater.gemini_llm.RETRY_DELAY_S", 0)
    clock = FakeClock()

    class SlowBusy(BusyOnceClient):
        def generate_content(self, *, model, contents, config):
            clock.advance(5500)  # the busy answer took 5.5 s of a 6 s budget
            return super().generate_content(model=model, contents=contents, config=config)

    client = SlowBusy(answer("x"), RuntimeError("503 UNAVAILABLE"))
    llm = GeminiLLM(client, clock=clock, fast_timeout_s=6.0)
    llm.respond("when do we meet?", [])
    assert len(client.requests) == 1  # < 1 s left: no retry
