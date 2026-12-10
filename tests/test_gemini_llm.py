"""GeminiLLM against an injected fake client: offline, no API key."""

import json
import re
import threading
from types import SimpleNamespace

import pytest
from google.genai import types

from redwater import gemini_llm
from redwater.core import Approve, Assistant, Heard
from redwater.fakes import FakeClock, FakeTTS
from redwater.gemini_llm import ERROR_TEXT, TIMEOUT_TEXT, GeminiLLM
from redwater.personas import PM, SECRETARY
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


_COMPLETION_RE = re.compile(
    r"\b(?:done|created|added|set\s+up|noted|booked|scheduled|logged|saved|"
    r"i(?:\s+have|\s+am|['’](?:ve|m)))\b",
    re.IGNORECASE,
)


def claims_completion(text: str, title: str) -> bool:
    """Does the text, apart from the task's own title, say something has already happened?"""
    return _COMPLETION_RE.search(text.replace(title.rstrip(" ."), "")) is not None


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
    assert not claims_completion(tts.spoken[0], "Book the room")
    assert tts.spoken[0] == "I can create a task: Book the room. Shall I go ahead? (action #1)"
    assert tool.tasks == {}
    assert [a.status for a in assistant.actions.values()] == ["pending"]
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
