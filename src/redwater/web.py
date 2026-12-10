"""Web UI server: one page, live updates over Server-Sent Events, commands over POST.

Standard library only (Pi-friendly). Binds to 127.0.0.1 by default: the page can approve
actions, so it must not be reachable from the network unless the lead chooses to.

    GET  /             the page (web/index.html)
    GET  /events       text/event-stream: snapshot, then live messages (App.publish)
    POST /api/command  {"cmd": "approve"|"reject"|"undo", "id"?: n}
                       {"cmd": "button"} | {"cmd": "say", "text": "..."}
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
from redwater.core import Approve, ButtonPressed, Event, Heard, Reject, Undo

PAGE = Path(__file__).parent / "web" / "index.html"
HISTORY = 300  # messages replayed to a browser that connects mid-meeting
MAX_BODY = 4096


def command_to_event(body: dict[str, Any]) -> Event | None:
    """A UI command -> a core event, or None if it is not valid."""
    cmd = body.get("cmd")
    raw_id = body.get("id")
    action_id = raw_id if isinstance(raw_id, int) and not isinstance(raw_id, bool) else None
    if cmd == "approve":
        return Approve(action_id)
    if cmd == "reject":
        return Reject(action_id)
    if cmd == "undo":
        return Undo(action_id)
    if cmd == "button":
        return ButtonPressed()
    if cmd == "say":
        text = body.get("text")
        if isinstance(text, str) and text.strip():
            return Heard("you", text.strip()[:500])
    return None


class WebUI:
    def __init__(self, app: App, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.app = app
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

    def _on_message(self, message: dict[str, Any]) -> None:
        with self._lock:
            if message.get("type") != "metrics":  # metrics are re-sent; keep history small
                self._history.append(message)
            clients = list(self._clients)
        for client in clients:
            client.put(message)

    def _connect(self) -> tuple[queue.Queue[dict[str, Any] | None], list[dict[str, Any]]]:
        client: queue.Queue[dict[str, Any] | None] = queue.Queue()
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

            def do_GET(self) -> None:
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
                else:
                    self.send_error(404)

            def _stream(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                client, history = ui._connect()
                try:
                    self._send({**ui.app.snapshot(), "history": history})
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

            def _send(self, message: dict[str, Any]) -> None:
                self.wfile.write(f"data: {json.dumps(message)}\n\n".encode())
                self.wfile.flush()

            def do_POST(self) -> None:
                if self.path != "/api/command":
                    self.send_error(404)
                    return
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    self.send_error(413)
                    return
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except json.JSONDecodeError:
                    body = None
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
