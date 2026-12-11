"""Web UI server: one page, live updates over Server-Sent Events, commands over POST.

Standard library only (Pi-friendly). Binds to 127.0.0.1: the page can approve actions, so it
must not be reachable from the network. Other web pages open in the same browser are kept out
too (review P9): every request must name this server as Host (blocks DNS rebinding), a POST from
a browser must come from this page's own Origin, and commands must be JSON.

    GET  /             the page (web/index.html)
    GET  /events       text/event-stream: snapshot, then live messages (App.publish)
    POST /api/command  {"cmd": "approve"|"reject"|"undo", "id"?: n}
                       {"cmd": "button"} | {"cmd": "stop"} | {"cmd": "summary"}
                       {"cmd": "say", "text": "..."}
                       {"cmd": "voice", "engine": "kokoro"|"piper", "voice"?: id, "preview"?: bool}

Speaker mode through the browser (ADR 0018), only when `audio` is given:
    GET  /audio        text/event-stream: TTS blocks to play, stop, end (browser_audio.py)
    POST /api/mic      16 kHz mono int16 PCM from the page (application/octet-stream);
                       needs this page's Origin, like every POST from a browser
"""

from __future__ import annotations

import json
import queue
import threading
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from redwater.app import App
from redwater.browser_audio import MAX_MIC_BYTES, BrowserAudio
from redwater.core import (
    Approve,
    ButtonPressed,
    Event,
    Heard,
    Reject,
    SpeechStarted,
    SummaryRequested,
    Undo,
)

PAGE = Path(__file__).parent / "web" / "index.html"
HISTORY = 300  # messages replayed to a browser that connects mid-meeting
MAX_BODY = 4096


CLIENT_QUEUE = 1000  # a browser that stops reading is dropped after this many messages


def command_to_event(body: dict[str, Any]) -> Event | None:
    """A UI command -> a core event, or None if it is not valid."""
    cmd = body.get("cmd")
    raw_id = body.get("id")
    if raw_id is None:
        action_id = None
    elif isinstance(raw_id, int) and not isinstance(raw_id, bool) and raw_id > 0:
        action_id = raw_id
    else:
        return None  # a bad id must never fall back to "the latest action" (review P9)
    if cmd == "approve":
        return Approve(action_id)
    if cmd == "reject":
        return Reject(action_id)
    if cmd == "undo":
        return Undo(action_id)
    if cmd == "button":
        return ButtonPressed()
    if cmd == "stop":  # same path as a person talking over Red Water (invariant 2)
        return SpeechStarted("stop button")
    if cmd == "summary":
        return SummaryRequested()
    if cmd == "say":
        text = body.get("text")
        if isinstance(text, str) and text.strip():
            return Heard("you", text.strip()[:500])
    return None


class WebUI:
    def __init__(
        self,
        app: App,
        host: str = "127.0.0.1",
        port: int = 8765,
        audio: BrowserAudio | None = None,
    ) -> None:
        self.app = app
        self.audio = audio
        self.host = host
        self.port = port
        self._history: deque[dict[str, Any]] = deque(maxlen=HISTORY)
        self._clients: list[queue.Queue[dict[str, Any] | None]] = []
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        app.subscribe(self._on_message)

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def allowed_hosts(self) -> set[str]:
        return {f"{name}:{self.port}" for name in ("127.0.0.1", "localhost")}

    def allowed_origins(self) -> set[str]:
        return {f"http://{host}" for host in self.allowed_hosts()}

    def _on_message(self, message: dict[str, Any]) -> None:
        with self._lock:
            if message.get("type") != "metrics":  # metrics are re-sent; keep history small
                self._history.append(message)
            clients = list(self._clients)
        for client in clients:
            try:
                client.put_nowait(message)
            except queue.Full:  # this browser stopped reading: drop it, never block the meeting
                self._disconnect(client)

    def _connect(self) -> tuple[queue.Queue[dict[str, Any] | None], list[dict[str, Any]]]:
        client: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=CLIENT_QUEUE)
        with self._lock:
            self._clients.append(client)
            history = list(self._history)
        return client, history

    def _disconnect(self, client: queue.Queue[dict[str, Any] | None]) -> None:
        with self._lock:
            if client in self._clients:
                self._clients.remove(client)

    def start(self) -> None:
        ui = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # keep the console clean
                pass

            def _host_ok(self) -> bool:
                if self.headers.get("Host") in ui.allowed_hosts():
                    return True
                self.send_error(403, "wrong host")
                return False

            def do_GET(self) -> None:
                if not self._host_ok():
                    return
                if self.path in ("/", "/index.html"):
                    body = PAGE.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/events":
                    self._stream()
                elif self.path == "/audio" and ui.audio is not None:
                    self._audio_stream(ui.audio)
                else:
                    self.send_error(404)

            def _stream(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                client, history = ui._connect()
                try:
                    snapshot = ui.app.latest_snapshot  # made on the core thread: no race
                    self._send(
                        {
                            **snapshot,
                            "type": "snapshot",
                            "history": history,
                            "browser_audio": ui.audio is not None,
                        }
                    )
                    while True:
                        try:
                            message = client.get(timeout=15)
                        except queue.Empty:
                            self.wfile.write(b": ping\n\n")  # keeps proxies and browsers awake
                            self.wfile.flush()
                            continue
                        if message is None:
                            return
                        self._send(message)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    ui._disconnect(client)

            def _audio_stream(self, audio: BrowserAudio) -> None:
                # Another site's page could open this stream and take the speaker over from
                # ours (review P20 #2): a same-origin EventSource sends no cross-site markers.
                origin = self.headers.get("Origin")
                cross = self.headers.get("Sec-Fetch-Site") == "cross-site"
                if cross or (origin is not None and origin not in ui.allowed_origins()):
                    self.send_error(403, "wrong origin")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                client = audio.connect()
                try:
                    self._send({"type": "hello"})
                    while True:
                        try:
                            message = client.get(timeout=15)
                        except queue.Empty:
                            self.wfile.write(b": ping\n\n")
                            self.wfile.flush()
                            continue
                        if message is None:
                            return
                        self._send(message)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    audio.disconnect(client)

            def _mic(self, audio: BrowserAudio) -> None:
                if self.headers.get("Origin") not in ui.allowed_origins():
                    self.send_error(403, "wrong origin")  # only this page may be the mic
                    return
                content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip()
                if content_type != "application/octet-stream":
                    self.send_error(415, "send raw PCM")
                    return
                try:
                    length = int(self.headers.get("Content-Length") or "")
                except ValueError:
                    self.send_error(411, "Content-Length required")
                    return
                if not 0 < length <= MAX_MIC_BYTES:
                    self.send_error(413)
                    return
                audio.feed_mic(self.rfile.read(length))
                self.send_response(204)
                self.end_headers()

            def _send(self, message: dict[str, Any]) -> None:
                self.wfile.write(f"data: {json.dumps(message)}\n\n".encode())
                self.wfile.flush()

            def do_POST(self) -> None:
                if not self._host_ok():
                    return
                if self.path == "/api/mic" and ui.audio is not None:
                    self._mic(ui.audio)
                    return
                if self.path != "/api/command":
                    self.send_error(404)
                    return
                origin = self.headers.get("Origin")
                if origin is not None and origin not in ui.allowed_origins():
                    self.send_error(403, "wrong origin")  # another web page in the browser
                    return
                content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip()
                if content_type != "application/json":
                    self.send_error(415, "send JSON")  # forms can be posted cross-site; JSON can't
                    return
                try:
                    length = int(self.headers.get("Content-Length") or "")
                except ValueError:
                    self.send_error(411, "Content-Length required")
                    return
                if not 0 <= length <= MAX_BODY:
                    self.send_error(413)
                    return
                try:
                    body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                except (json.JSONDecodeError, UnicodeDecodeError):
                    body = None
                if isinstance(body, dict) and body.get("cmd") == "voice":
                    ok = ui.app.set_voice(
                        body.get("engine"), body.get("voice"), bool(body.get("preview"))
                    )
                    if not ok:
                        self.send_error(400, "unknown voice")
                        return
                    self.send_response(204)
                    self.end_headers()
                    return
                event = command_to_event(body) if isinstance(body, dict) else None
                if event is None:
                    self.send_error(400, "unknown command")
                    return
                ui.app.submit(event)
                self.send_response(204)
                self.end_headers()

        self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        self._server.daemon_threads = True
        threading.Thread(
            target=self._server.serve_forever, name="redwater-web", daemon=True
        ).start()

    def stop(self) -> None:
        with self._lock:
            clients = list(self._clients)
        for client in clients:
            client.put(None)
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
