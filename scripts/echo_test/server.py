"""Browser echo-cancellation test (ADR 0018). Laptop speakers, no earphones.

    uv run python scripts/echo_test/server.py some-speech.wav    # any WAV of Red Water talking
    open http://127.0.0.1:8799 in Chrome -> Start test
    (3 passes: AEC off, AEC on quiet, AEC on + 'Wait')

Saves the mic recordings (float32, 48 kHz) to private/echo-test/{off,quiet,wait}.f32 (gitignored).
"""

import http.server
import pathlib
import sys
import urllib.parse

PAGE = pathlib.Path(__file__).parent / "index.html"
PLAY = pathlib.Path(sys.argv[1])
OUT = pathlib.Path("private/echo-test")


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = PAGE.read_bytes() if self.path == "/" else PLAY.read_bytes()
        kind = "text/html" if self.path == "/" else "audio/wav"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        name = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)["name"][0]
        if name not in ("off", "quiet", "wait"):
            self.send_error(400)
            return
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{name}.f32").write_bytes(self.rfile.read(int(self.headers["Content-Length"])))
        print("saved", OUT / f"{name}.f32", flush=True)
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args: object) -> None:
        pass


if __name__ == "__main__":
    print("Open http://127.0.0.1:8799 in Chrome (laptop speakers, no earphones)")
    http.server.ThreadingHTTPServer(("127.0.0.1", 8799), Handler).serve_forever()
