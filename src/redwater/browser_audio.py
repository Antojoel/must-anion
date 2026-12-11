"""Speaker mode through the browser (ADR 0018): the web page is Red Water's mic and speaker.

On laptop speakers Red Water's own voice reaches the mic about as loud as a person, so only an
echo canceller can tell them apart. The browser has a good one (WebRTC, as in Meet), but it can
only cancel what the same page plays. So in speaker mode:

- the page opens the mic with `echoCancellation: true` and POSTs 16 kHz int16 PCM to `/api/mic`;
  `BrowserMic` cuts it into 32 ms frames for the same Segmenter (VAD + STT) the Mac mic feeds;
- every TTS block goes to the page (`/audio`, Server-Sent Events) through `BrowserSink`, which
  has the same interface as the sound-device sink, so `PiperTTS` (Kokoro and Piper) is unchanged;
- a stop (barge-in, Stop button) mutes the sink, which tells the page to drop what it queued.

The sink paces itself in real time, at most `LEAD_S` ahead of the page, so a stop never has more
than that much audio queued in the browser and the TTS knows when the reply really ended.

Standard library + numpy only (Pi-friendly: Chromium has the same echo canceller).
"""

from __future__ import annotations

import base64
import itertools
import queue
import threading
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from redwater.audio_in import FRAME

LEAD_S = 0.25  # how far ahead of real time audio is sent to the page
STOP_S = 0.03  # page drops its queue on the next message: ~ one event-loop turn
MAX_MIC_BYTES = 32_768  # one POST: up to ~1 s of 16 kHz int16
MIC_IDLE_S = 2.0  # no mic data for this long: the page is gone (closed, reloaded, muted)
CLIENT_QUEUE = 400  # audio messages; a page that stops reading is dropped


class BrowserAudio:
    """The link to the one page that is the audio device. Thread-safe."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self._lock = threading.Lock()
        self._client: queue.Queue[dict[str, Any] | None] | None = None
        self._last_mic: float | None = None
        self.mic: BrowserMic | None = None
        self._ids = itertools.count(1)

    # ----- page -> server

    def connect(self) -> queue.Queue[dict[str, Any] | None]:
        """The page opened `/audio`. A newer page replaces an older one (e.g. after a reload)."""
        client: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=CLIENT_QUEUE)
        with self._lock:
            old, self._client = self._client, client
        if old is not None:
            old.put(None)
        return client

    def disconnect(self, client: queue.Queue[dict[str, Any] | None]) -> None:
        with self._lock:
            if self._client is client:
                self._client = None

    def feed_mic(self, pcm: bytes) -> None:
        """16 kHz mono int16 from the page (echo already cancelled)."""
        with self._lock:
            self._last_mic = self.clock()
        if self.mic is not None:
            self.mic.feed(pcm)

    @property
    def connected(self) -> bool:
        """A page is listening for audio and sent mic data recently."""
        with self._lock:
            fresh = self._last_mic is not None and self.clock() - self._last_mic < MIC_IDLE_S
            return self._client is not None and fresh

    # ----- server -> page

    def send(self, message: dict[str, Any]) -> bool:
        with self._lock:
            client = self._client
        if client is None:
            return False
        try:
            client.put_nowait(message)
            return True
        except queue.Full:  # the page stopped reading: drop it, never block the meeting
            self.disconnect(client)
            return False

    def sink(self, sample_rate: int) -> BrowserSink:
        return BrowserSink(self, sample_rate, next(self._ids))


class BrowserSink:
    """`AudioSink` that plays on the page (see tts_piper.SoundDeviceSink for the interface)."""

    def __init__(self, link: BrowserAudio, sample_rate: int, utterance_id: int) -> None:
        self.link = link
        self.rate = sample_rate
        self.id = utterance_id
        self._sent = 0  # samples sent
        self._started: float | None = None
        self._muted = threading.Event()

    @property
    def latency_s(self) -> float:
        return LEAD_S  # what may still be queued in the page after the last write

    def _ahead_s(self) -> float:
        if self._started is None:
            return 0.0
        return self._sent / self.rate - (self.link.clock() - self._started)

    def write(self, block: np.ndarray) -> None:
        if self._muted.is_set():
            return
        if self._started is None:
            self._started = self.link.clock()
        pcm = np.asarray(block)
        if pcm.dtype != np.int16:
            pcm = (np.clip(pcm.astype(np.float32), -1, 1) * 32767).astype(np.int16)
        self.link.send(
            {
                "type": "play",
                "id": self.id,
                "rate": self.rate,
                "pcm": base64.b64encode(pcm.tobytes()).decode("ascii"),
            }
        )
        self._sent += len(pcm)
        # Real-time pacing: never more than LEAD_S ahead of the page. Waiting on the mute event
        # means a stop wakes the TTS thread at once.
        wait = self._ahead_s() - LEAD_S
        if wait > 0:
            self._muted.wait(wait)

    def mute(self) -> float:
        if not self._muted.is_set():
            self._muted.set()
            self.link.send({"type": "stop", "id": self.id})
        return STOP_S

    def close(self) -> None:
        """Let the queued tail play out (stoppable), then tell the page the utterance ended."""
        rest = self._ahead_s()
        if rest > 0:
            self._muted.wait(rest)
        self.link.send({"type": "end", "id": self.id})

    def abort(self) -> None:
        self.mute()


class BrowserMic:
    """Feeds a Segmenter from the page's mic, like audio_in.Microphone does from the device."""

    def __init__(self, link: BrowserAudio, segmenter: Any) -> None:
        self.link = link
        self.segmenter = segmenter
        self._rest = np.zeros(0, dtype=np.float32)
        self._frames: queue.Queue[np.ndarray] = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        link.mic = self

    def feed(self, pcm: bytes) -> None:
        samples = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768
        with self._lock:  # frames leave in the order they arrived (review P20 #4)
            audio = np.concatenate((self._rest, samples))
            whole = len(audio) // FRAME * FRAME
            self._rest = audio[whole:]
            for start in range(0, whole, FRAME):
                self._frames.put(audio[start : start + FRAME])

    def _worker(self) -> None:
        while not self._stop.is_set():
            try:
                frame = self._frames.get(timeout=0.1)
            except queue.Empty:
                continue
            self.segmenter.push(frame)
        self.segmenter.close()

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._worker, name="redwater-page-mic", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
