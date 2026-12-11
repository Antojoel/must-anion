"""Microphone → voice activity → speech-to-text → core events.

Pipeline (all Pi-friendly: sounddevice/PortAudio, onnxruntime, faster-whisper int8 on CPU):

    mic (16 kHz mono, 32 ms frames) → SileroVAD (per-frame probability)
      → Segmenter: emits SpeechStarted at the start of speech (for barge-in),
                   and Heard(text) after end of speech, via a Transcriber.

The Segmenter is pure logic (no audio device), so it is tested with fake VAD/transcriber.
"""

from __future__ import annotations

import os
import queue
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Protocol

import numpy as np

from redwater.core import Heard, SpeechStarted

SAMPLE_RATE = 16_000
FRAME = 512  # samples per frame = 32 ms at 16 kHz (Silero's native frame size)
FRAME_MS = FRAME * 1000 / SAMPLE_RATE

Event = Heard | SpeechStarted


class Transcriber(Protocol):
    def transcribe(self, audio: np.ndarray) -> str: ...


# ---------- voice activity ----------


class SileroVAD:
    """Streaming Silero VAD using the ONNX model bundled with faster-whisper (no torch)."""

    CONTEXT = 64

    def __init__(self) -> None:
        from faster_whisper.vad import get_vad_model

        self._session = get_vad_model().session
        self.reset()

    def reset(self) -> None:
        self._h = np.zeros((1, 1, 128), dtype=np.float32)
        self._c = np.zeros((1, 1, 128), dtype=np.float32)
        self._context = np.zeros(self.CONTEXT, dtype=np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        frame = np.asarray(frame, dtype=np.float32).reshape(-1)
        if frame.shape[0] != FRAME:
            raise ValueError(f"VAD frame must be {FRAME} samples, got {frame.shape[0]}")
        x = np.concatenate([self._context, frame])[None, :]
        out, self._h, self._c = self._session.run(None, {"input": x, "h": self._h, "c": self._c})
        self._context = frame[-self.CONTEXT :]
        return float(np.ravel(out)[0])


# ---------- speech-to-text ----------


DEFAULT_STT_MODEL = "small.en"  # chosen by measurement on real voice (see ADR 0007)


def default_device() -> str:
    """NVIDIA GPU (cuda) when faster-whisper can use one (Linux/Windows), Apple GPU (mps) on Apple
    Silicon Macs, CPU everywhere else (Raspberry Pi, Intel). `REDWATER_STT_DEVICE` overrides."""
    import platform
    import sys

    env = os.environ.get("REDWATER_STT_DEVICE")
    if env:
        return env
    if sys.platform == "darwin":
        return "mps" if platform.machine() == "arm64" else "cpu"
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda"
    except Exception:  # no CUDA build or driver: CPU
        pass
    return "cpu"


class WhisperTranscriber:
    """faster-whisper with int8 weights. Model from REDWATER_STT_MODEL (default small.en)."""

    def __init__(
        self,
        model_size: str | None = None,
        language: str = "en",
        hotwords: str | None = None,
        device: str | None = None,
    ) -> None:
        self.model_size = model_size or os.environ.get("REDWATER_STT_MODEL", DEFAULT_STT_MODEL)
        self.language = language
        # Optional bias toward the wake name. Off by default: `make asr` showed no accuracy gain
        # for small.en (+65 ms) and a loss for base models (ADR 0007).
        default_hot = os.environ.get("REDWATER_STT_HOTWORDS", "")
        self.hotwords = hotwords if hotwords is not None else default_hot
        self.device = device or default_device()
        self.name = f"whisper:{self.model_size}:{self.device}" + ("+hot" if self.hotwords else "")
        self._model = None

    def load(self) -> None:
        if self._model is not None:
            return
        from faster_whisper import WhisperModel

        try:
            self._model = WhisperModel(self.model_size, device=self.device, compute_type="int8")
        except Exception:
            if self.device == "cpu":
                raise
            # GPU backend unavailable (e.g. older CTranslate2): fall back to CPU, keep running.
            import logging

            logging.getLogger(__name__).warning(
                "STT device %r unavailable; falling back to cpu", self.device
            )
            self.device = "cpu"
            self.name = f"whisper:{self.model_size}:cpu" + ("+hot" if self.hotwords else "")
            self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")

    def transcribe(self, audio: np.ndarray) -> str:
        self.load()
        assert self._model is not None
        try:
            return self._run(audio)
        except RuntimeError as err:
            if self.device != "cuda":
                raise
            # CUDA libraries (cuDNN/cuBLAS) often fail only at the first transcription, not at
            # load: fall back to the CPU once instead of losing every utterance (review P23 #4).
            import logging

            logging.getLogger(__name__).warning("STT on cuda failed (%s); using cpu", err)
            from faster_whisper import WhisperModel

            self.device = "cpu"
            self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
            return self._run(audio)

    def _run(self, audio: np.ndarray) -> str:
        assert self._model is not None
        segments, _ = self._model.transcribe(
            audio.astype(np.float32),
            language=self.language,
            beam_size=1,
            condition_on_previous_text=False,
            vad_filter=False,
            hotwords=self.hotwords or None,
        )
        return " ".join(s.text.strip() for s in segments).strip()


class RecordingTranscriber:
    """Wraps a transcriber and saves each utterance as a 16 kHz WAV (for model comparisons)."""

    def __init__(self, inner: Transcriber, folder: str | os.PathLike[str]) -> None:
        from pathlib import Path

        self.inner = inner
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        # Continue after the last saved clip: never overwrite earlier recordings (expected.txt
        # lines refer to clips by order).
        numbers = [
            int(m.group(1))
            for p in self.folder.glob("utt-*.wav")
            if (m := re.fullmatch(r"utt-(\d+)\.wav", p.name))
        ]
        self.count = max(numbers, default=0)

    def transcribe(self, audio: np.ndarray) -> str:
        self.count += 1
        save_wav(self.folder / f"utt-{self.count:02d}.wav", audio)
        return self.inner.transcribe(audio)


def save_wav(path: os.PathLike[str], audio: np.ndarray) -> None:
    import wave

    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes(pcm.tobytes())


def load_wav(path: os.PathLike[str]) -> np.ndarray:
    import wave

    with wave.open(str(path), "rb") as f:
        if f.getframerate() != SAMPLE_RATE or f.getnchannels() != 1 or f.getsampwidth() != 2:
            raise ValueError(f"{path}: need 16 kHz mono 16-bit WAV")
        return np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype(np.float32) / 32767


# ---------- segmentation (pure logic) ----------


class Segmenter:
    """Turns per-frame speech probabilities into SpeechStarted / Heard events."""

    def __init__(
        self,
        vad: Callable[[np.ndarray], float],
        transcriber: Transcriber,
        emit: Callable[[Event], None],
        *,
        speaker: str = "room",
        threshold: float = 0.5,
        start_ms: float = 128,  # speech this long before we call it speech (ignores clicks)
        end_silence_ms: float = 640,  # silence this long ends the utterance
        min_speech_ms: float = 300,  # shorter utterances are not transcribed (coughs, "mm")
        max_utterance_s: float = 20,
        pre_roll_ms: float = 320,  # audio kept from before the start, so first words aren't cut
        background_stt: bool = False,  # transcribe on its own thread (live app), see close()
        gate: Callable[[np.ndarray], bool] | None = None,  # speaker mode: echo guard (P19)
    ) -> None:
        self.vad = vad
        self.transcriber = transcriber
        self.emit = emit
        self.speaker = speaker
        self.gate = gate
        self.threshold = threshold
        self.start_frames = max(1, round(start_ms / FRAME_MS))
        self.end_frames = max(1, round(end_silence_ms / FRAME_MS))
        self.min_speech_frames = max(1, round(min_speech_ms / FRAME_MS))
        self.max_frames = round(max_utterance_s * 1000 / FRAME_MS)
        self._pre_roll: deque[np.ndarray] = deque(maxlen=max(1, round(pre_roll_ms / FRAME_MS)))
        self.stt_ms: list[float] = []  # transcription time per utterance
        # Live: speech-to-text runs on its own thread so a new SpeechStarted (barge-in) is never
        # delayed behind a transcription (review P1 #6). Tests use the simpler inline mode.
        self._stt_queue: queue.Queue[tuple[np.ndarray, float] | None] | None = None
        self._stt_thread: threading.Thread | None = None
        if background_stt:
            self._stt_queue = queue.Queue()
            self._stt_thread = threading.Thread(
                target=self._stt_worker, name="redwater-stt", daemon=True
            )
            self._stt_thread.start()
        self._reset()

    def _reset(self) -> None:
        self.in_speech = False
        self._voiced_run = 0
        self._silent_run = 0
        self._speech_frames = 0
        self._frames: list[np.ndarray] = []

    def push(self, frame: np.ndarray) -> None:
        prob = self.vad(frame)
        voiced = prob >= self.threshold
        if not self.in_speech:
            # Speaker mode: Red Water's own voice in the mic must not start an utterance
            # (no false barge-in), but a person clearly louder than the echo still does.
            if voiced and self.gate is not None and not self.gate(frame):
                voiced = False
            self._pre_roll.append(frame)
            self._voiced_run = self._voiced_run + 1 if voiced else 0
            if self._voiced_run >= self.start_frames:
                self.in_speech = True
                self._frames = list(self._pre_roll)
                self._speech_frames = self._voiced_run
                self._silent_run = 0
                self.emit(SpeechStarted(self.speaker))
            return

        self._frames.append(frame)
        if voiced:
            self._speech_frames += 1
            self._silent_run = 0
        else:
            self._silent_run += 1
        if self._silent_run >= self.end_frames or len(self._frames) >= self.max_frames:
            self._finish()

    def flush(self) -> None:
        """End any utterance in progress (e.g. when the mic stops)."""
        if self.in_speech:
            self._finish()

    def _finish(self) -> None:
        frames, speech_frames = self._frames, self._speech_frames
        self._reset()
        self._pre_roll.clear()
        if speech_frames < self.min_speech_frames:
            return
        audio = np.concatenate(frames)
        ended_at = time.monotonic()
        if self._stt_queue is not None:
            self._stt_queue.put((audio, ended_at))
        else:
            self._transcribe(audio, ended_at)

    def _transcribe(self, audio: np.ndarray, ended_at: float | None = None) -> None:
        start = time.perf_counter()
        text = self.transcriber.transcribe(audio)
        self.stt_ms.append((time.perf_counter() - start) * 1000)
        if text:
            self.emit(Heard(self.speaker, text, ended_at=ended_at))

    def _stt_worker(self) -> None:
        assert self._stt_queue is not None
        while (item := self._stt_queue.get()) is not None:
            try:
                self._transcribe(*item)
            except Exception:  # one bad utterance must not end listening
                import logging

                logging.getLogger(__name__).exception("speech-to-text failed")

    def close(self, timeout: float = 30) -> None:
        """Finish the utterance in progress and wait for pending transcriptions."""
        self.flush()
        if self._stt_queue is not None and self._stt_thread is not None:
            self._stt_queue.put(None)
            self._stt_thread.join(timeout)


# ---------- live microphone ----------


class Microphone:
    """Reads 32 ms frames from the default input device and feeds a Segmenter on a worker thread."""

    def __init__(self, segmenter: Segmenter, device: int | str | None = None) -> None:
        self.segmenter = segmenter
        self.device = device
        self._frames: queue.Queue[np.ndarray] = queue.Queue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._stream = None

    def _callback(self, indata, frames, time_info, status) -> None:  # audio thread: keep it tiny
        self._frames.put(indata[:, 0].copy())

    def _worker(self) -> None:
        while not self._stop.is_set():
            try:
                frame = self._frames.get(timeout=0.1)
            except queue.Empty:
                continue
            self.segmenter.push(frame)
        self.segmenter.close()

    def start(self) -> None:
        import sounddevice as sd

        self._stop.clear()
        self._thread = threading.Thread(target=self._worker, name="redwater-mic", daemon=True)
        self._thread.start()
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=FRAME,
            device=self.device,
            callback=self._callback,
        )
        self._stream.start()

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
