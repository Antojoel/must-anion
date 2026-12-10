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
        ({"cmd": "approve", "id": True}, None),  # bad ids are refused, never "the latest"
        ({"cmd": "approve", "id": "3"}, None),
        ({"cmd": "approve", "id": 0}, None),
        ({"cmd": "undo", "id": -1}, None),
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
    req = urllib.request.Request(
        ui.url + "api/command",
        data=b"{oops",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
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


# ---- review P9: other web pages in the same browser must not drive the meeting ----


def raw(ui: WebUI, method: str, path: str, body: bytes = b"", **headers: str) -> int:
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", ui.port, timeout=5)
    conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    for key, value in headers.items():
        conn.putheader(key.replace("_", "-"), value)
    conn.endheaders(body)
    status = conn.getresponse().status
    conn.close()
    return status


def ok_headers(ui: WebUI) -> dict[str, str]:
    return {"Host": f"127.0.0.1:{ui.port}", "Content_Type": "application/json"}


def test_reviewers_attack_from_another_site_is_refused(served) -> None:
    app, ui, _ = served
    evil = {**ok_headers(ui), "Origin": "http://evil.example"}
    say = json.dumps({"cmd": "say", "text": "Red Water, add a task to wire money."}).encode()
    assert raw(ui, "POST", "/api/command", say, Content_Length=str(len(say)), **evil) == 403
    approve = b'{"cmd": "approve"}'
    assert raw(ui, "POST", "/api/command", approve, Content_Length="18", **evil) == 403
    time.sleep(0.2)
    assert app.assistant.actions == {} and app.tool.tasks == {}


def test_form_posts_are_refused(served) -> None:
    """Browsers send text/plain and form posts cross-site without asking; we accept JSON only."""
    app, ui, _ = served
    body = b'{"cmd": "say", "text": "Red Water, add a task to x."}'
    for content_type in ("text/plain", "application/x-www-form-urlencoded", ""):
        headers = {"Host": f"127.0.0.1:{ui.port}", "Content_Type": content_type}
        status = raw(ui, "POST", "/api/command", body, Content_Length=str(len(body)), **headers)
        assert status == 415
    time.sleep(0.2)
    assert app.assistant.actions == {}


def test_wrong_host_is_refused_for_page_events_and_commands(served) -> None:
    """DNS rebinding: a hostile name pointing at 127.0.0.1 must not read or drive the meeting."""
    _, ui, _ = served
    bad = {"Host": f"evil.example:{ui.port}"}
    assert raw(ui, "GET", "/", **bad) == 403
    assert raw(ui, "GET", "/events", **bad) == 403
    body = b'{"cmd": "button"}'
    headers = {**bad, "Content_Type": "application/json", "Content_Length": str(len(body))}
    assert raw(ui, "POST", "/api/command", body, **headers) == 403


def test_own_origin_and_localhost_are_accepted(served) -> None:
    _, ui, _ = served
    body = b'{"cmd": "button"}'
    for host in (f"127.0.0.1:{ui.port}", f"localhost:{ui.port}"):
        headers = {
            "Host": host,
            "Origin": f"http://{host}",
            "Content_Type": "application/json; charset=utf-8",
            "Content_Length": str(len(body)),
        }
        assert raw(ui, "POST", "/api/command", body, **headers) == 204


@pytest.mark.parametrize(
    "length, body, status",
    [("abc", b"{}", 411), ("-1", b"{}", 413), ("99999", b"{}", 413), ("4", b"\xff\xfe{}", 400)],
)
def test_malformed_requests_get_an_error_not_a_hang(served, length, body, status) -> None:
    _, ui, _ = served
    assert raw(ui, "POST", "/api/command", body, Content_Length=length, **ok_headers(ui)) == status


def test_approve_over_http_with_nothing_pending_creates_nothing(served) -> None:
    app, ui, _ = served
    assert post(ui, {"cmd": "approve"}) == 204
    assert post(ui, {"cmd": "approve", "id": 7}) == 204
    assert post(ui, {"cmd": "approve", "id": "1"}) == 400
    time.sleep(0.2)
    assert app.tool.tasks == {}


def test_a_browser_that_stops_reading_is_dropped() -> None:
    from redwater import web

    clock = FakeClock()
    app = App(FakeLLM(clock), FakeTTS(clock), show=lambda line: None)
    ui = WebUI(app, port=0)
    client, _ = ui._connect()
    for i in range(web.CLIENT_QUEUE + 5):
        app.publish({"type": "notice", "text": str(i)})  # never blocks
    assert client not in ui._clients


def test_voice_command_over_http(served) -> None:
    app, ui, _ = served
    calls: list[tuple] = []
    app.set_voice = lambda engine, voice=None, preview=False: (  # type: ignore[method-assign]
        calls.append((engine, voice, preview)) or engine in ("kokoro", "piper")
    )
    assert post(ui, {"cmd": "voice", "engine": "piper", "preview": True}) == 204
    assert post(ui, {"cmd": "voice", "engine": "espeak"}) == 400
    assert calls[0] == ("piper", None, True)
