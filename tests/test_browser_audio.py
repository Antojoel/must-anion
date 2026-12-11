"""Speaker mode through the browser (P20, ADR 0018): the page is the mic and the speaker.

No browser here: a fake page reads `/audio` and posts `/api/mic` over real HTTP on localhost.
"""

from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.request

import numpy as np
import pytest

from redwater.app import App
from redwater.audio_in import FRAME
from redwater.browser_audio import LEAD_S, MIC_IDLE_S, BrowserAudio, BrowserMic
from redwater.core import SpeechStarted
from redwater.fakes import FakeClock, FakeLLM, FakeSynthesiser, FakeTTS
from redwater.tts_piper import PiperTTS
from redwater.web import WebUI


class Clock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


class FakeSegmenter:
    def __init__(self) -> None:
        self.frames: list[np.ndarray] = []
        self.closed = False

    def push(self, frame: np.ndarray) -> None:
        self.frames.append(frame)

    def close(self) -> None:
        self.closed = True


def pcm(seconds: float, rate: int = 16_000, level: float = 0.5) -> bytes:
    n = int(seconds * rate)
    return (np.full(n, level * 32767)).astype("<i2").tobytes()


def messages(client) -> list[dict]:
    out = []
    while not client.empty():
        out.append(client.get_nowait())
    return out


# ---------- mic: page -> Segmenter


def test_page_mic_is_cut_into_32ms_frames_across_posts() -> None:
    link = BrowserAudio()
    seg = FakeSegmenter()
    mic = BrowserMic(link, seg)
    mic.start()
    link.feed_mic(pcm(FRAME * 1.5 / 16_000))  # a frame and a half ...
    link.feed_mic(pcm(FRAME * 0.5 / 16_000))  # ... and the other half
    deadline = time.monotonic() + 2
    while len(seg.frames) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    mic.stop()
    assert [len(f) for f in seg.frames] == [FRAME, FRAME]
    assert seg.frames[0].dtype == np.float32 and abs(float(seg.frames[0][0]) - 0.5) < 0.01
    assert seg.closed


def test_connected_needs_the_audio_stream_and_fresh_mic_data() -> None:
    clock = Clock()
    link = BrowserAudio(clock=clock)
    assert not link.connected
    client = link.connect()
    assert not link.connected  # listening, but no mic yet (permission not given)
    link.feed_mic(pcm(0.064))
    assert link.connected
    clock.t += MIC_IDLE_S + 0.1  # page closed or muted
    assert not link.connected
    link.feed_mic(pcm(0.064))
    link.disconnect(client)
    assert not link.connected


def test_a_reloaded_page_replaces_the_old_one() -> None:
    link = BrowserAudio()
    old = link.connect()
    new = link.connect()
    assert old.get_nowait() is None  # the old stream is told to end
    assert link.send({"type": "x"}) and new.get_nowait() == {"type": "x"}


# ---------- speaker: TTS -> page


def test_sink_sends_int16_blocks_then_end() -> None:
    link = BrowserAudio()
    client = link.connect()
    sink = link.sink(24_000)
    sink.write(np.full(480, 0.25, dtype=np.float32))
    sink.write(np.full(480, 1000, dtype=np.int16))
    sink.close()
    sent = messages(client)
    assert [m["type"] for m in sent] == ["play", "play", "end"]
    assert {m["id"] for m in sent} == {sink.id} and sent[0]["rate"] == 24_000
    first = np.frombuffer(base64.b64decode(sent[0]["pcm"]), dtype=np.int16)
    assert len(first) == 480 and abs(int(first[0]) - 8191) <= 1
    assert np.frombuffer(base64.b64decode(sent[1]["pcm"]), dtype=np.int16)[0] == 1000


def test_sink_paces_itself_in_real_time() -> None:
    link = BrowserAudio()
    link.connect()
    sink = link.sink(16_000)
    started = time.monotonic()
    for _ in range(10):  # 10 x 64 ms = 0.64 s of audio
        sink.write(np.zeros(1024, dtype=np.int16))
    took = time.monotonic() - started
    assert 0.64 - LEAD_S - 0.05 <= took <= 0.64  # never more than LEAD_S ahead of the page


def test_mute_tells_the_page_to_stop_and_wakes_the_writer_at_once() -> None:
    link = BrowserAudio()
    client = link.connect()
    sink = link.sink(16_000)
    sink.write(np.zeros(16_000, dtype=np.int16))  # 1 s: the writer now waits ~0.75 s
    done = threading.Event()

    def write_more() -> None:
        sink.write(np.zeros(16_000, dtype=np.int16))
        done.set()

    threading.Thread(target=write_more, daemon=True).start()
    time.sleep(0.05)
    stopped = time.monotonic()
    assert sink.mute() < 0.1
    assert done.wait(0.2), "a muted sink must not keep the TTS thread waiting"
    assert time.monotonic() - stopped < 0.2
    sink.write(np.zeros(160, dtype=np.int16))  # after the stop: nothing more is sent
    sent = [m["type"] for m in messages(client)]
    assert sent.count("stop") == 1 and sent[-1] == "stop"


def test_a_page_that_stops_reading_is_dropped_not_waited_for() -> None:
    link = BrowserAudio()
    link.connect()
    sink = link.sink(16_000)
    for _ in range(500):  # far beyond the client queue, no one reading
        sink.write(np.zeros(16, dtype=np.int16))
    assert link.send({"type": "x"}) is False


# ---------- with the real TTS and the meeting


def _speaker_rig():
    link = BrowserAudio()
    client = link.connect()
    link.feed_mic(pcm(0.032))
    finished = threading.Event()
    tts = PiperTTS(FakeSynthesiser(0.3), link.sink, finished.set)
    return link, client, tts, finished


def test_tts_reply_plays_on_the_page_and_finishes() -> None:
    link, client, tts, finished = _speaker_rig()
    tts.speak("Hello there. This is Red Water.")
    assert finished.wait(5)
    sent = messages(client)
    assert sent[0]["type"] == "play" and sent[-1]["type"] == "end"
    assert "stop" not in [m["type"] for m in sent]


def test_barge_in_stops_the_page_within_a_frame() -> None:
    link, client, tts, finished = _speaker_rig()
    clock = FakeClock()
    app = App(FakeLLM(clock, latency_ms=0), tts, show=lambda line: None)
    tts.speak("A long answer. " * 20)
    deadline = time.monotonic() + 2
    while client.empty() and time.monotonic() < deadline:
        time.sleep(0.01)
    app.assistant.speaking = True  # what the core believes while the reply plays
    started = time.perf_counter()
    app.submit(SpeechStarted("room"))  # someone talks over it (input thread, as in App)
    assert not tts.speaking
    assert (time.perf_counter() - started) < 0.05
    assert tts.last_stop_latency_ms is not None and tts.last_stop_latency_ms < 100
    deadline = time.monotonic() + 2
    sent: list[str] = []
    while "stop" not in sent and time.monotonic() < deadline:
        sent += [m["type"] for m in messages(client)]
        time.sleep(0.01)
    assert "stop" in sent
    assert not finished.is_set()  # a stopped reply is not "finished"
    app.close(timeout=5)


# ---------- over HTTP, as the page does it


@pytest.fixture
def served():
    clock = FakeClock()
    tts = FakeTTS(clock)
    app = App(FakeLLM(clock, latency_ms=0), tts, show=lambda line: None)
    link = BrowserAudio()
    seg = FakeSegmenter()
    mic = BrowserMic(link, seg)
    mic.start()
    ui = WebUI(app, port=0, audio=link)
    ui.start()
    assert ui._server is not None
    ui.port = ui._server.server_address[1]
    app.start()
    yield ui, link, seg
    ui.stop()
    mic.stop()
    app.close(timeout=5)


def post_mic(ui: WebUI, body: bytes, origin: str | None = "own", ctype="application/octet-stream"):
    headers = {"Content-Type": ctype}
    if origin == "own":
        headers["Origin"] = f"http://127.0.0.1:{ui.port}"
    elif origin is not None:
        headers["Origin"] = origin
    req = urllib.request.Request(ui.url + "api/mic", data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as err:
        return err.code


def test_page_mic_over_http_reaches_the_segmenter(served) -> None:
    ui, link, seg = served
    assert post_mic(ui, pcm(0.064)) == 204
    deadline = time.monotonic() + 2
    while len(seg.frames) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert len(seg.frames) == 2


@pytest.mark.parametrize(
    "origin, ctype, body, status",
    [
        (None, "application/octet-stream", b"\0\0", 403),  # not from a browser page: refused
        ("http://evil.example", "application/octet-stream", b"\0\0", 403),
        ("own", "text/plain", b"\0\0", 415),
        ("own", "application/octet-stream", b"\0" * 40_000, 413),
    ],
)
def test_only_this_page_may_be_the_mic(served, origin, ctype, body, status) -> None:
    ui, link, seg = served
    assert post_mic(ui, body, origin, ctype) == status
    assert seg.frames == []


def test_audio_stream_delivers_play_messages_and_snapshot_says_speaker_mode(served) -> None:
    ui, link, seg = served
    with urllib.request.urlopen(ui.url + "events", timeout=5) as r:
        snapshot = json.loads(r.readline().decode().removeprefix("data: "))
    assert snapshot["browser_audio"] is True
    got: list[dict] = []

    def read() -> None:
        with urllib.request.urlopen(ui.url + "audio", timeout=5) as r:
            for line in r:
                if line.startswith(b"data: "):
                    got.append(json.loads(line[6:]))
                    if got[-1]["type"] == "play":
                        return

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    deadline = time.monotonic() + 2
    while not got and time.monotonic() < deadline:
        time.sleep(0.01)
    link.sink(16_000).write(np.zeros(160, dtype=np.int16))
    reader.join(5)
    assert [m["type"] for m in got] == ["hello", "play"]


def test_without_speaker_mode_there_is_no_page_audio() -> None:
    clock = FakeClock()
    app = App(FakeLLM(clock, latency_ms=0), FakeTTS(clock), show=lambda line: None)
    ui = WebUI(app, port=0)
    ui.start()
    assert ui._server is not None
    ui.port = ui._server.server_address[1]
    try:
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(ui.url + "audio", timeout=5)
        assert err.value.code == 404
        assert post_mic(ui, pcm(0.064)) == 404
    finally:
        ui.stop()
        app.close(timeout=5)


@pytest.mark.parametrize(
    "text, called",
    [
        # live test 2026-12-11: STT drops the comma after the name
        ("Redwater as a PM analyze the risk of shipping the beta on Friday.", True),
        ("red water as PM, give me a recommendation", True),
        ("Redwater analyse the risks of shipping on Friday.", True),
        ("Redwater as a PM, what are the risks?", True),
        ("Redwater as PM analyse the plan", True),
        # talking about Red Water stays silent
        ("Red Water analysis is due Friday.", False),
        ("Red Water listing page is broken.", False),
        ("Red Water as a product is great.", False),
        ("Red Water compared to Zoom is cheaper.", False),
        # review P20 #3: persona or verb-like nouns while talking ABOUT Red Water
        ("Red Water as a PM tool would save us time.", False),
        ("Red Water recap feature is late.", False),
        ("Red Water compare view needs work.", False),
        ("Red Water propose flow is confusing.", False),
    ],
)
def test_name_without_comma_before_a_request(text: str, called: bool) -> None:
    from redwater.core import strip_wake

    assert (strip_wake(text) is not None) is called


@pytest.mark.parametrize(
    "headers",
    [{"Origin": "http://evil.example"}, {"Sec-Fetch-Site": "cross-site"}],
)
def test_another_site_cannot_take_over_the_page_speaker(served, headers) -> None:
    ui, link, seg = served
    req = urllib.request.Request(ui.url + "audio", headers=headers)
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(req, timeout=5)
    assert err.value.code == 403
    own = link.connect()  # our page stays the speaker
    assert link.send({"type": "x"}) and own.get_nowait() == {"type": "x"}


def test_mic_frames_keep_their_order_across_threads() -> None:
    link = BrowserAudio()
    seg = FakeSegmenter()
    mic = BrowserMic(link, seg)
    chunks = [np.full(FRAME, i, dtype="<i2").tobytes() for i in range(200)]
    for chunk in chunks:  # fed one after another, as the page now sends them
        link.feed_mic(chunk)
    mic.start()
    deadline = time.monotonic() + 3
    while len(seg.frames) < 200 and time.monotonic() < deadline:
        time.sleep(0.01)
    mic.stop()
    assert [round(float(f[0]) * 32768) for f in seg.frames] == list(range(200))


@pytest.mark.parametrize(
    "text, called",
    [
        # P21: verb forms STT produced in the P20 acceptance run
        ("Redwater as a PM analyzes risk of shipping the beta on Friday.", True),
        ("Redwater analyses the risks of shipping on Friday", True),
        ("Red Water analysing the plan, please", True),
        ("Red Water analyzed the data yesterday.", False),  # past tense: talk about it
        ("Red Water analysis is due Friday.", False),
        ("Red Water analyst team is busy.", False),
        ("Red Water as a PM tool would save us time.", False),
    ],
)
def test_name_then_analyse_verb_forms(text: str, called: bool) -> None:
    from redwater.core import strip_wake

    assert (strip_wake(text) is not None) is called
