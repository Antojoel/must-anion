"""Local text-to-speech with instant stop: Piper voice, `sounddevice` playback (ADR 0007).

Each utterance uses two threads: one synthesises sentence by sentence, one plays the audio in
short blocks. So the first sentence is heard while later ones are still being synthesised, and
`stop()` never waits for the model. `stop()` mutes the output at once; only the playback thread
opens, writes to and releases the audio device.
"""

from __future__ import annotations

import logging
import os
import queue
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from redwater.interfaces import AudioSink, Synthesiser

log = logging.getLogger(__name__)

DEFAULT_VOICE = "en_US-lessac-low"
MODELS_DIR = Path(__file__).resolve().parents[2] / "models"  # gitignored
BLOCK_MS = 30
_POLL_S = 0.01
_CALLBACK_MS = 10  # how often the device asks for audio, so how fast a mute takes effect
_BUFFER_MS = 90  # queued ahead of the device; discarded on mute
_STALL_TIMEOUT_S = 1.0

_SENTENCE_END = re.compile(r"(?:(?<=[.!?…])|(?<=[.!?…][\"'”’)]))(?<!e\.g\.)(?<!i\.e\.)\s+|\n+")


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_END.split(text) if part.strip()]


class PiperSynthesiser:
    """A Piper voice, downloaded to `models/` and loaded on first use."""

    def __init__(self, voice: str | None = None, models_dir: Path = MODELS_DIR) -> None:
        self.voice = voice or os.environ.get("REDWATER_TTS_VOICE") or DEFAULT_VOICE
        self.models_dir = models_dir
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def sample_rate(self) -> int:
        return self._load().config.sample_rate

    def synthesize(self, sentence: str) -> np.ndarray:
        chunks = [chunk.audio_int16_array for chunk in self._load().synthesize(sentence)]
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.int16)

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                from piper_tts import PiperVoice
                from piper_tts.download_voices import download_voice

                name = self.voice
                path = self.models_dir / f"{name}.onnx"
                if not (path.exists() and Path(f"{path}.json").exists()):
                    self.models_dir.mkdir(parents=True, exist_ok=True)
                    name = download_voice(name, self.models_dir)
                    path = self.models_dir / f"{name}.onnx"
                self._model = PiperVoice.load(path)
            return self._model


class SoundDeviceSink:
    """The default output device through PortAudio (macOS and Linux/Raspberry Pi).

    Uses a callback stream so that `mute` takes effect at the next callback. Aborting the
    stream instead takes over 100 ms on macOS.
    """

    def __init__(self, sample_rate: int) -> None:
        import sounddevice  # needs PortAudio, so imported only when audio is really played

        self._limit = sample_rate * _BUFFER_MS // 1000
        self._buffer = np.zeros(0, dtype=np.int16)
        self._changed = threading.Condition()
        self._muted = False
        self._callback_s = _CALLBACK_MS / 1000
        self._dac_delay_s = 0.0
        self._stream = sounddevice.OutputStream(
            samplerate=sample_rate,
            channels=1,
            dtype="int16",
            latency="low",
            blocksize=sample_rate * _CALLBACK_MS // 1000,
            callback=self._callback,
        )
        self._stream.start()

    @property
    def latency_s(self) -> float:
        return self._stream.latency

    def write(self, block: np.ndarray) -> None:
        with self._changed:
            if not self._changed.wait_for(
                lambda: self._muted or len(self._buffer) < self._limit, _STALL_TIMEOUT_S
            ):
                raise OSError("audio device stopped taking audio")
            if not self._muted:
                self._buffer = np.concatenate((self._buffer, block))

    def mute(self) -> float:
        with self._changed:
            self._muted = True
            self._buffer = self._buffer[:0]
            self._changed.notify_all()
        return self._callback_s + self._dac_delay_s

    def close(self) -> None:
        with self._changed:
            self._changed.wait_for(lambda: len(self._buffer) == 0, _STALL_TIMEOUT_S)
        self._stream.stop()
        self._stream.close()

    def abort(self) -> None:
        self.mute()
        self._stream.abort()
        self._stream.close()

    def _callback(self, out: np.ndarray, frames: int, times: Any, status: Any) -> None:
        with self._changed:
            self._dac_delay_s = max(0.0, times.outputBufferDacTime - times.currentTime)
            ready = min(frames, len(self._buffer))
            out[:ready, 0] = self._buffer[:ready]
            out[ready:] = 0
            self._buffer = self._buffer[ready:]
            self._changed.notify_all()


class _Utterance:
    def __init__(self, previous: _Utterance | None, synthesiser: Synthesiser) -> None:
        self.previous = previous
        self.synthesiser = synthesiser  # fixed per utterance: a voice switch never cuts mid-reply
        self.audio: queue.Queue[np.ndarray | Exception | None] = queue.Queue()
        self.sink: AudioSink | None = None
        self.cancel = threading.Event()
        self.released = threading.Event()  # the audio device is free again

    def silence(self) -> float:
        """Cancel and mute. Returns the seconds until the speaker is silent."""
        self.cancel.set()
        return self.sink.mute() if self.sink is not None else 0.0


class PiperTTS:
    """Implements the `TTS` interface. `speak` returns at once; audio plays in the background.

    `on_finished` is called (from the playback thread) when an utterance ends by itself,
    including after a synthesis or device error (see `last_error`). It is not called when
    the utterance is stopped or replaced by a new `speak`.
    """

    def __init__(
        self,
        synthesiser: Synthesiser | None = None,
        sink_factory: Callable[[int], AudioSink] = SoundDeviceSink,
        on_finished: Callable[[], None] | None = None,
    ) -> None:
        self.synthesiser = synthesiser or PiperSynthesiser()
        self.sink_factory = sink_factory
        self.on_block: Callable[[np.ndarray], None] | None = None  # speaker mode (P19)
        self.on_finished = on_finished
        # stop() call -> speaker silent, using the output delay the device reports
        self.last_stop_latency_ms: float | None = None
        self.last_error: Exception | None = None
        self._current: _Utterance | None = None
        self._last: _Utterance | None = None
        self._lock = threading.Lock()

    @property
    def speaking(self) -> bool:
        return self._current is not None

    def speak(self, text: str) -> None:
        sentences = split_sentences(text)
        if not sentences:
            return
        with self._lock:
            if self._current is not None:
                self._current.silence()
            utterance = _Utterance(previous=self._last, synthesiser=self.synthesiser)
            self._current = self._last = utterance
            self.last_error = None
        threading.Thread(target=self._synthesise, args=(utterance, sentences), daemon=True).start()
        threading.Thread(target=self._play, args=(utterance,), daemon=True).start()

    def set_synthesiser(self, synthesiser: Synthesiser) -> None:
        """Switch voice/engine. Takes effect from the next `speak`; thread-safe."""
        with self._lock:
            self.synthesiser = synthesiser

    def stop(self) -> None:
        """Silence playback now. Does not wait for the device to be released."""
        started = time.perf_counter()
        with self._lock:
            utterance, self._current = self._current, None
            if utterance is None:
                return
            delay = utterance.silence()
            self.last_stop_latency_ms = (time.perf_counter() - started + delay) * 1000

    def wait_idle(self, timeout: float | None = None) -> bool:
        """Wait until the audio device is released, e.g. before the program exits."""
        last = self._last
        return last is None or last.released.wait(timeout)

    def _synthesise(self, utterance: _Utterance, sentences: list[str]) -> None:
        try:
            for sentence in sentences:
                if utterance.cancel.is_set():
                    return
                utterance.audio.put(utterance.synthesiser.synthesize(sentence))
            utterance.audio.put(None)
        except Exception as error:  # hand over to the playback thread
            utterance.audio.put(error)

    def _play(self, utterance: _Utterance) -> None:
        if utterance.previous is not None:
            utterance.previous.released.wait()  # never two streams at once
            utterance.previous = None
        failure: Exception | None = None
        try:
            while not utterance.cancel.is_set():
                try:
                    audio = utterance.audio.get(timeout=_POLL_S)
                except queue.Empty:
                    continue
                if audio is None:
                    break
                if isinstance(audio, Exception):
                    raise audio
                self._write(utterance, audio)
            if utterance.sink is not None:
                # stay stoppable while the buffered tail is still playing
                utterance.cancel.wait(utterance.sink.latency_s)
        except Exception as error:
            failure = error
            log.error("Text-to-speech failed: %s", error)
        self._finish(utterance, failure)

    def _write(self, utterance: _Utterance, audio: np.ndarray) -> None:
        rate = utterance.synthesiser.sample_rate
        if utterance.sink is None:
            sink = self.sink_factory(rate)
            with self._lock:  # so that stop() cannot miss a sink that has just opened
                utterance.sink = sink
        block = rate * BLOCK_MS // 1000
        for start in range(0, len(audio), block):
            if utterance.cancel.is_set():
                return
            chunk = audio[start : start + block]
            if self.on_block is not None:
                self.on_block(chunk)
            utterance.sink.write(chunk)

    def _finish(self, utterance: _Utterance, failure: Exception | None) -> None:
        try:
            if utterance.sink is not None:
                if failure is not None or utterance.cancel.is_set():
                    utterance.sink.abort()
                else:
                    utterance.sink.close()
        except Exception as error:
            failure = failure or error
            log.error("Could not release the audio device: %s", error)
        with self._lock:
            ended_by_itself = not utterance.cancel.is_set()
            if ended_by_itself:
                self._current = None
            if failure is not None and self._last is utterance:
                self.last_error = failure
        utterance.released.set()
        if ended_by_itself and self.on_finished is not None:
            try:
                self.on_finished()
            except Exception:
                log.exception("on_finished callback failed")
