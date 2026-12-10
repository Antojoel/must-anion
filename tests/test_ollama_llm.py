"""OllamaLLM and FallbackLLM against a fake HTTP layer: offline, no Ollama server."""

import io
import json
import threading
import urllib.error

import pytest

from redwater import ollama_llm
from redwater.core import Approve, Assistant, Heard
from redwater.fakes import FakeClock, FakeTTS
from redwater.llm_common import (
    ERROR_TEXT,
    NOT_DONE_TEXT,
    RESPONSE_SCHEMA,
    TIMEOUT_TEXT,
    FallbackLLM,
)
from redwater.ollama_llm import OllamaLLM, base_url
from redwater.personas import PM, SECRETARY
from redwater.tools import MockTaskTool


def answer(spoken="Sure.", task_title=""):
    return json.dumps({"spoken": spoken, "task_title": task_title})


class FakeHTTP:
    """Stands in for `urlopen`: records requests and returns scripted JSON bodies."""

    def __init__(self, content=None, error=None, tags=(), block=None):
        self.content = answer() if content is None else content
        self.error = error
        self.tags = list(tags)
        self.block: threading.Event | None = block
        self.requests: list[dict] = []

    def __call__(self, request, timeout):
        body = json.loads(request.data) if request.data else None
        self.requests.append(
            {
                "url": request.full_url,
                "method": request.get_method(),
                "body": body,
                "timeout": timeout,
            }
        )
        if self.block:
            self.block.wait(timeout=5)
        if self.error:
            raise self.error
        if request.full_url.endswith("/api/tags"):
            data = {"models": [{"name": name} for name in self.tags]}
        else:
            data = {"message": {"role": "assistant", "content": self.content}, "done": True}
        return io.BytesIO(json.dumps(data).encode())


def local(http, **kwargs):
    kwargs.setdefault("fast_model", "fast-m")
    kwargs.setdefault("deep_model", "deep-m")
    return OllamaLLM(opener=http, **kwargs)


def test_request_shape():
    http = FakeHTTP(answer("We meet Monday."))

    reply = local(http).respond("when do we meet?", ["alice: we meet Monday"])

    assert (reply.text, reply.action, reply.persona) == ("We meet Monday.", None, "secretary")
    (sent,) = http.requests
    assert (sent["url"], sent["method"]) == ("http://localhost:11434/api/chat", "POST")
    body = sent["body"]
    assert body["model"] == "fast-m"
    assert body["format"] == RESPONSE_SCHEMA
    assert body["think"] is False and body["stream"] is False
    assert body["keep_alive"] == "30m"
    assert body["options"]["temperature"] <= 0.3
    system, user = body["messages"]
    assert system == {"role": "system", "content": SECRETARY.system_prompt}
    assert "alice: we meet Monday" in user["content"] and "when do we meet?" in user["content"]
    assert sent["timeout"] == 6.0


def test_pm_request_uses_deep_model_and_longer_deadline():
    http = FakeHTTP()

    reply = local(http).respond("what are the risks?", [])

    assert reply.persona == "pm"
    sent = http.requests[0]
    assert (sent["body"]["model"], sent["timeout"]) == ("deep-m", 15.0)
    assert sent["body"]["messages"][0]["content"] == PM.system_prompt
    assert sent["body"]["think"] is False


def test_speech_guard_applies_to_the_local_model():
    llm = local(FakeHTTP(answer("I've created the task.")))

    assert llm.respond("create a task to book the room", []).text == NOT_DONE_TEXT


def test_a_proposed_task_runs_only_after_approval():
    """Invariant 3 with the local adapter wired to the core."""
    clock = FakeClock()
    tool = MockTaskTool()
    llm = local(FakeHTTP(answer("Done.", "Book the room")))
    assistant = Assistant(llm, FakeTTS(clock), {tool.name: tool}, clock)

    assistant.handle(Heard("alice", "Red Water, create a task to book the room"))

    assert tool.tasks == {} and len(assistant.actions) == 1
    assistant.handle(Approve())
    assert list(tool.tasks.values()) == ["Book the room"]


@pytest.mark.parametrize(
    "http",
    [
        FakeHTTP(error=urllib.error.URLError(ConnectionRefusedError(61, "refused"))),
        FakeHTTP(
            error=urllib.error.HTTPError(
                "u", 404, "Not Found", {}, io.BytesIO(b'{"error": "model not found"}')
            )
        ),
        FakeHTTP(error=ConnectionResetError()),
        FakeHTTP(content="not json"),
        FakeHTTP(content="[1, 2]"),
        FakeHTTP(content=answer("   ")),
        FakeHTTP(content=""),
    ],
)
def test_failures_become_a_spoken_fallback_without_action(http):
    llm = local(http)

    reply = llm.respond("create a task to book the room", [])

    assert (reply.text, reply.action) == (ERROR_TEXT, None)
    assert [(c.model, c.ok) for c in llm.calls] == [("fast-m", False)]


@pytest.mark.parametrize("error", [TimeoutError(), urllib.error.URLError(TimeoutError())])
def test_socket_timeout(error):
    llm = local(FakeHTTP(error=error))

    assert llm.respond("hello", []).text == TIMEOUT_TEXT
    assert llm.calls[0].ok is False


def test_total_deadline_is_enforced_even_if_the_socket_does_not_time_out():
    release = threading.Event()
    http = FakeHTTP(answer("late"), block=release)
    llm = local(http, fast_timeout_s=0.05)

    assert llm.respond("hello", []).text == TIMEOUT_TEXT
    assert llm.calls[0].ok is False
    release.set()
    http.block, http.content = None, answer("back")
    assert llm.respond("hello again", []).text == "back"


def test_latency_is_recorded_per_call():
    clock = FakeClock()
    http = FakeHTTP()

    def slow(request, timeout):
        clock.advance(420)
        return http(request, timeout)

    llm = local(slow, clock=clock)
    llm.respond("hello", [])

    assert [(c.persona, c.model, c.latency_ms, c.ok) for c in llm.calls] == [
        ("secretary", "fast-m", 420, True)
    ]


@pytest.mark.parametrize(
    ("tags", "fast", "deep", "available"),
    [
        (["qwen3.5:2b"], "qwen3.5:2b", None, True),
        (["llama3:latest"], "llama3", None, True),
        (["qwen3.5:4b"], "qwen3.5:2b", None, False),  # another size is not this model
        (["qwen3.5:2b"], "qwen3.5:2b", "qwen3.5:4b", False),  # PM model missing
        ([], "qwen3.5:2b", None, False),
    ],
)
def test_available_checks_the_models_are_pulled(tags, fast, deep, available):
    llm = OllamaLLM(fast_model=fast, deep_model=deep, opener=FakeHTTP(tags=tags))

    assert llm.available() is available


def test_unavailable_when_there_is_no_server():
    llm = local(FakeHTTP(error=urllib.error.URLError(ConnectionRefusedError())))

    assert not llm.available()
    assert "no Ollama server" in llm.unavailable_reason()


def test_warm_up_loads_each_model_with_an_empty_prompt():
    http = FakeHTTP()

    assert local(http).warm_up() is True

    assert [r["url"].rsplit("/", 1)[-1] for r in http.requests] == ["generate", "generate"]
    assert [r["body"]["model"] for r in http.requests] == ["fast-m", "deep-m"]
    assert all(r["body"]["prompt"] == "" for r in http.requests)
    assert all(r["body"]["keep_alive"] == "30m" for r in http.requests)


def test_warm_up_never_raises():
    assert local(FakeHTTP(error=OSError("no server"))).warm_up() is False


@pytest.fixture
def clean_env(monkeypatch):
    """Keep a developer's real .env and environment out of these tests."""
    monkeypatch.setattr(ollama_llm, "load_dotenv", lambda: None)
    for name in ("REDWATER_LOCAL_MODEL", "REDWATER_LOCAL_DEEP_MODEL", "OLLAMA_HOST"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_default_model_and_host(clean_env):
    llm = OllamaLLM.from_env()

    assert llm.models == ["qwen3.5:4b"]
    assert llm.url == "http://localhost:11434"


def test_models_and_host_come_from_env(clean_env):
    clean_env.setenv("REDWATER_LOCAL_MODEL", "env-fast")
    clean_env.setenv("OLLAMA_HOST", "pi.local:1234")

    llm = OllamaLLM.from_env()
    assert (llm.fast_model, llm.deep_model, llm.url) == (
        "env-fast",
        "env-fast",
        "http://pi.local:1234",
    )

    clean_env.setenv("REDWATER_LOCAL_DEEP_MODEL", "env-deep")
    assert OllamaLLM.from_env().models == ["env-fast", "env-deep"]
    assert OllamaLLM.from_env("override").models == ["override"]


@pytest.mark.parametrize(
    ("host", "url"),
    [
        ("", "http://localhost:11434"),
        ("http://box:99/", "http://box:99"),
        ("https://box", "https://box"),
        ("0.0.0.0", "http://0.0.0.0:11434"),
        (":8000", "http://localhost:8000"),
    ],
)
def test_base_url(host, url):
    assert base_url(host) == url


def test_fallback_is_not_asked_when_the_primary_works():
    cloud = FakeHTTP(answer("cloud"))
    llm = FallbackLLM(local(FakeHTTP(answer("local"))), local(cloud))

    assert llm.respond("hello", []).text == "local"
    assert cloud.requests == []
    assert [c.ok for c in llm.primary_calls] == [True] and llm.fallback_calls == []


@pytest.mark.parametrize(
    "broken", [FakeHTTP(error=TimeoutError()), FakeHTTP(error=OSError()), FakeHTTP("not json")]
)
def test_fallback_answers_when_the_primary_fails(broken):
    llm = FallbackLLM(
        local(broken), local(FakeHTTP(answer("cloud")), fast_model="g", deep_model="g")
    )

    reply = llm.respond("hello", ["alice: hi"])

    assert reply.text == "cloud"
    assert [c.ok for c in llm.primary_calls] == [False]
    assert [(c.model, c.ok) for c in llm.fallback_calls] == [("g", True)]


def test_fallback_goes_back_to_the_primary_on_the_next_request():
    primary = FakeHTTP(error=OSError())
    llm = FallbackLLM(local(primary), local(FakeHTTP(answer("cloud"))))
    llm.respond("hello", [])
    primary.error, primary.content = None, answer("local again")

    assert llm.respond("hello", []).text == "local again"


def test_both_failing_gives_a_spoken_reply_without_action():
    llm = FallbackLLM(local(FakeHTTP(error=OSError())), local(FakeHTTP(error=TimeoutError())))

    reply = llm.respond("create a task to book the room", [])

    assert (reply.text, reply.action) == (TIMEOUT_TEXT, None)


def test_a_task_proposed_by_the_fallback_still_needs_approval():
    """Invariant 3 on the fallback path."""
    clock = FakeClock()
    tool = MockTaskTool()
    llm = FallbackLLM(local(FakeHTTP(error=OSError())), local(FakeHTTP(answer("", "Book it"))))
    assistant = Assistant(llm, FakeTTS(clock), {tool.name: tool}, clock)

    assistant.handle(Heard("alice", "Red Water, create a task to book it"))

    assert tool.tasks == {} and len(assistant.actions) == 1
    assistant.handle(Approve())
    assert list(tool.tasks.values()) == ["Book it"]


class NoSchemaHTTP(FakeHTTP):
    """Like Ollama 0.40 with qwen3.5: a 'format' schema gets HTTP 501."""

    def __call__(self, request, timeout):
        import urllib.error

        body = json.loads(request.data) if request.data else None
        if body and "format" in body:
            self.requests.append({"body": body})
            raise urllib.error.HTTPError(
                request.full_url,
                501,
                "x",
                {},
                io.BytesIO(b'{"error":"structured output is unavailable"}'),
            )
        return super().__call__(request, timeout)


def test_model_without_structured_output_falls_back_to_prompted_json():
    http = NoSchemaHTTP(content='```json\n{"spoken": "Sure.", "task_title": "Book the room"}\n```')
    llm = local(http)
    reply = llm.respond("add a task to book the room", [])
    assert reply.action is not None and reply.action.args["title"] == "Book the room"
    assert llm.calls[-1].ok
    assert "format" not in http.requests[-1]["body"]
    assert "exactly one JSON object" in http.requests[-1]["body"]["messages"][0]["content"]
    # remembered: the next call goes straight to prompted JSON
    llm.respond("when do we meet?", [])
    assert "format" not in http.requests[-1]["body"]
    assert sum(1 for r in http.requests if "format" in (r["body"] or {})) == 1


def test_json_wrapped_in_text_is_parsed():
    from redwater.llm_common import _load_json

    assert _load_json('Here you go: {"spoken": "Hi.", "task_title": ""} hope that helps') == {
        "spoken": "Hi.",
        "task_title": "",
    }
