"""Tests for the mic → VAD → STT pipeline without a microphone (task P1)."""

from __future__ import annotations

import numpy as np
import pytest

from redwater.audio_in import FRAME, FRAME_MS, Segmenter, SileroVAD
from redwater.core import Heard, SpeechStarted


class ScriptedVAD:
    """Returns the next probability from a script for each frame."""

    def __init__(self, probs: list[float]) -> None:
        self.probs = iter(probs)

    def __call__(self, frame: np.ndarray) -> float:
        return next(self.probs)


class FakeTranscriber:
    def __init__(self, text: str = "red water, what's next?") -> None:
        self.text = text
        self.calls: list[int] = []  # samples per call

    def transcribe(self, audio: np.ndarray) -> str:
        self.calls.append(len(audio))
        return self.text


def frames(n: int) -> list[np.ndarray]:
    return [np.full(FRAME, i, dtype=np.float32) for i in range(n)]


def ms(n: float) -> int:
    return round(n / FRAME_MS)


def run(probs: list[float], transcriber: FakeTranscriber | None = None, **kw):
    events: list = []
    tr = transcriber or FakeTranscriber()
    seg = Segmenter(ScriptedVAD(probs), tr, events.append, **kw)
    for f in frames(len(probs)):
        seg.push(f)
    return events, tr, seg


def test_utterance_gives_speech_started_then_heard() -> None:
    probs = [0.0] * 10 + [0.9] * ms(1000) + [0.0] * ms(700)
    events, tr, seg = run(probs)
    assert events == [SpeechStarted("room"), Heard("room", "red water, what's next?")]
    assert len(tr.calls) == 1 and len(seg.stt_ms) == 1


def test_speech_started_fires_early_for_barge_in() -> None:
    probs = [0.9] * ms(200)  # still talking: no end of speech yet
    events, tr, _ = run(probs)
    assert events == [SpeechStarted("room")]
    assert tr.calls == []


def test_short_click_is_not_speech() -> None:
    probs = [0.0] * 5 + [0.9] * 2 + [0.0] * 30  # 64 ms blip
    events, tr, _ = run(probs)
    assert events == [] and tr.calls == []


def test_cough_starts_but_is_not_transcribed() -> None:
    probs = [0.9] * ms(160) + [0.0] * ms(700)  # long enough to start, too short to keep
    events, tr, _ = run(probs)
    assert events == [SpeechStarted("room")]
    assert tr.calls == []


def test_short_pause_does_not_split_an_utterance() -> None:
    probs = [0.9] * ms(500) + [0.0] * ms(300) + [0.9] * ms(500) + [0.0] * ms(700)
    events, tr, _ = run(probs)
    assert [type(e) for e in events] == [SpeechStarted, Heard]
    assert len(tr.calls) == 1


def test_pre_roll_keeps_the_first_words() -> None:
    probs = [0.0] * 20 + [0.9] * ms(500) + [0.0] * ms(700)
    _, tr, _ = run(probs)
    speech_and_tail = (ms(500) + ms(700)) * FRAME
    assert tr.calls[0] > speech_and_tail  # includes audio from before the trigger


def test_empty_transcription_emits_nothing() -> None:
    probs = [0.9] * ms(600) + [0.0] * ms(700)
    events, _, _ = run(probs, FakeTranscriber(text=""))
    assert events == [SpeechStarted("room")]


def test_long_monologue_is_cut_at_max_length() -> None:
    probs = [0.9] * ms(3000)
    events, tr, _ = run(probs, max_utterance_s=1)
    assert sum(isinstance(e, Heard) for e in events) >= 2
    assert all(n <= ms(1000) * FRAME + ms(320) * FRAME for n in tr.calls)


def test_flush_finishes_an_open_utterance() -> None:
    events, tr, seg = run([0.9] * ms(600))
    seg.flush()
    assert isinstance(events[-1], Heard) and len(tr.calls) == 1


def test_two_utterances_two_events_each() -> None:
    one = [0.9] * ms(500) + [0.0] * ms(700)
    events, _, _ = run(one + one)
    assert [type(e) for e in events] == [SpeechStarted, Heard, SpeechStarted, Heard]


def test_real_silero_hears_no_speech_in_silence_or_hum() -> None:
    vad = SileroVAD()
    t = np.arange(FRAME * 30) / 16_000
    silence = np.zeros(FRAME * 30, dtype=np.float32)
    hum = (0.05 * np.sin(2 * np.pi * 50 * t)).astype(np.float32)
    for audio in (silence, hum):
        vad.reset()
        probs = [vad(audio[i : i + FRAME]) for i in range(0, len(audio), FRAME)]
        assert max(probs) < 0.5


def test_silero_rejects_wrong_frame_size() -> None:
    with pytest.raises(ValueError):
        SileroVAD()(np.zeros(100, dtype=np.float32))


def test_wav_round_trip_and_recording_wrapper(tmp_path) -> None:
    from redwater.audio_in import RecordingTranscriber, load_wav, save_wav

    audio = (0.3 * np.sin(np.linspace(0, 100, 16_000))).astype(np.float32)
    save_wav(tmp_path / "a.wav", audio)
    assert np.allclose(load_wav(tmp_path / "a.wav"), audio, atol=1e-4)

    rec = RecordingTranscriber(FakeTranscriber("hi"), tmp_path / "clips")
    assert rec.transcribe(audio) == "hi"
    assert (tmp_path / "clips" / "utt-01.wav").exists()


def test_background_stt_does_not_delay_the_next_speech_start() -> None:
    """Review P1 #6: a slow transcription must not hold back barge-in detection."""
    import threading

    from redwater.audio_in import FRAME, Segmenter
    from redwater.core import Heard, SpeechStarted

    release = threading.Event()
    events: list[object] = []

    class SlowTranscriber:
        def transcribe(self, audio):
            release.wait(5)
            return "Red Water, hello."

    probs = iter([1.0] * 20 + [0.0] * 30 + [1.0] * 5)  # 2nd: too short to transcribe
    seg = Segmenter(lambda f: next(probs), SlowTranscriber(), events.append, background_stt=True)
    frame = np.zeros(FRAME, dtype=np.float32)
    for _ in range(55):
        seg.push(frame)  # returns at once even though transcription is blocked
    assert [type(e) for e in events] == [SpeechStarted, SpeechStarted]
    release.set()
    seg.close()
    assert [type(e) for e in events] == [SpeechStarted, SpeechStarted, Heard]
