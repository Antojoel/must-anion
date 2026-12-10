"""Web UI server (P9): page, live events, commands. Real HTTP on localhost, fakes behind it."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from redwater.app import App
from redwater.core import Approve, ButtonPressed, Heard, Reject, Undo
from redwater.fakes import FakeClock, FakeLLM, FakeTTS
from redwater.web import WebUI, command_to_event


@pytest.mark.parametrize(
    "body, event",
    [
        ({"cmd": "approve"}, Approve(None)),
        ({"cmd": "approve", "id": 2}, Approve(2)),
        ({"cmd": "reject", "id": 1}, Reject(1)),
        ({"cmd": "undo"}, Undo(None)),
        ({"cmd": "button"}, ButtonPressed()),
        ({"cmd": "say", "text": " Red Water, hi "}, Heard("you", "Red Water, hi")),
        ({"cmd": "say", "text": "   "}, None),
        ({"cmd": "approve", "id": True}, Approve(None)),
        ({"cmd": "approve", "id": "1; drop"}, Approve(None)),
        ({"cmd": "delete_everything"}, None),
        ({}, None),
    ],
)
def test_command_to_event(body: dict, event: object) -> None:
    assert command_to_event(body) == event


@pytest.fixture
def served():
    clock = FakeClock()
    tts = FakeTTS(clock)
    app = App(FakeLLM(clock, latency_ms=0), tts, show=lambda line: None)
    ui = WebUI(app, port=0)  # any free port
    ui.start()
    assert ui._server is not None
    ui.port = ui._server.server_address[1]
    app.start()
    yield app, ui, tts
    ui.stop()
    app.close(timeout=5)


def post(ui: WebUI, body: object) -> int:
    req = urllib.request.Request(
        ui.url + "api/command",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as err:
        return err.code


def wait_for(predicate, timeout: float = 5) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_page_is_served(served) -> None:
    _, ui, _ = served
    with urllib.request.urlopen(ui.url, timeout=5) as r:
        html = r.read().decode()
    assert "Red Water" in html and "/events" in html and "/api/command" in html


def test_ui_commands_drive_the_meeting(served) -> None:
    app, ui, tts = served
    assert post(ui, {"cmd": "say", "text": "Red Water, add a task to book the room."}) == 204
    assert wait_for(lambda: len(app.assistant.actions) == 1)
    assert app.tool.tasks == {}  # proposed only
    assert post(ui, {"cmd": "approve", "id": 1}) == 204
    assert wait_for(lambda: list(app.tool.tasks.values()) == ["book the room"])
    assert post(ui, {"cmd": "undo"}) == 204
    assert wait_for(lambda: app.tool.tasks == {})


def test_bad_commands_are_refused(served) -> None:
    _, ui, _ = served
    assert post(ui, {"cmd": "rm -rf"}) == 400
    assert post(ui, ["not", "an", "object"]) == 400
    req = urllib.request.Request(ui.url + "api/command", data=b"{oops", method="POST")
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(req, timeout=5)
    assert err.value.code == 400


def test_event_stream_sends_snapshot_then_live_messages(served) -> None:
    app, ui, _ = served
    app.submit(Heard("room", "I think the budget is fine."))
    assert wait_for(lambda: len(ui._history) >= 1)
    got: list[dict] = []

    def read() -> None:
        with urllib.request.urlopen(ui.url + "events", timeout=5) as r:
            for raw in r:
                line = raw.decode().strip()
                if line.startswith("data: "):
                    got.append(json.loads(line[6:]))
                if any(m.get("type") == "said" for m in got):
                    return

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    assert wait_for(lambda: bool(got))
    first = got[0]
    assert first["type"] == "snapshot"
    assert any(h.get("text") == "I think the budget is fine." for h in first["history"])
    app.submit(Heard("room", "Red Water, what is next?"))
    reader.join(timeout=5)
    types = [m["type"] for m in got]
    assert "heard" in types and "said" in types and "state" in types
    heard = next(m for m in got if m["type"] == "heard")
    assert heard["called"] is True


def test_server_binds_to_localhost_only(served) -> None:
    _, ui, _ = served
    assert ui._server.server_address[0] == "127.0.0.1"
