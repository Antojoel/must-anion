"""PiperTTS with a fake synthesiser and fake audio sink: no speaker, model or network."""

import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from redwater.core import Assistant, Heard, PlaybackFinished, SpeechStarted
from redwater.fakes import FakeAudioSink, FakeClock, FakeLLM, FakeSynthesiser
from redwater.tts_piper import (
    BLOCK_MS,
    PiperSynthesiser,
    PiperTTS,
    SoundDeviceSink,
    split_sentences,
)


class Rig:
    def __init__(self, seconds: float = 0.09, realtime: bool = False) -> None:
        self.synth = FakeSynthesiser(seconds)
        self.sinks: list[FakeAudioSink] = []
        self.opened = threading.Event()
        self.finished = threading.Semaphore(0)
        self.finish_count = 0
        self.realtime = realtime
        self.tts = PiperTTS(self.synth, self._sink, self._on_finished)

    def _sink(self, sample_rate: int) -> FakeAudioSink:
        sink = FakeAudioSink(sample_rate, self.realtime)
        self.sinks.append(sink)
        self.opened.set()
        return sink

    def _on_finished(self) -> None:
        self.finish_count += 1
        self.finished.release()

    def wait_audio(self) -> FakeAudioSink:
        assert self.opened.wait(2)
        assert self.sinks[-1].started.wait(2)
        return self.sinks[-1]

    def wait_finished(self) -> None:
        assert self.finished.acquire(timeout=2)


def test_split_sentences() -> None:
    assert split_sentences("One. Two? Three!\nFour") == ["One.", "Two?", "Three!", "Four"]
    assert split_sentences('He said "no." Then left.') == ['He said "no."', "Then left."]
    assert split_sentences("Use version 3.5, e.g. today.") == ["Use version 3.5, e.g. today."]
    assert split_sentences("  \n ") == []


def test_plays_in_short_blocks_then_calls_on_finished() -> None:
    rig = Rig(seconds=0.1)
    rig.tts.speak("Hello there. Goodbye.")
    rig.wait_finished()
    sink = rig.sinks[0]
    assert len(rig.sinks) == 1
    assert max(sink.blocks) == 16_000 * BLOCK_MS // 1000
    assert sum(sink.blocks) == 2 * 1600  # nothing lost or repeated
    assert sink.closed and not sink.aborted
    assert not rig.tts.speaking
    assert rig.finish_count == 1
    assert rig.tts.last_stop_latency_ms is None


def test_first_sentence_plays_while_the_next_is_still_being_synthesised() -> None:
    rig = Rig()
    gate = rig.synth.gates["Second."] = threading.Event()
    rig.tts.speak("First. Second.")
    sink = rig.wait_audio()  # audio is out although "Second." is not ready
    assert rig.tts.speaking and rig.finish_count == 0
    gate.set()
    rig.wait_finished()
    assert rig.synth.sentences == ["First.", "Second."]
    assert sum(sink.blocks) == 2 * 1440


def test_stop_mid_speech_halts_quickly_and_records_latency() -> None:
    rig = Rig(seconds=3.0, realtime=True)
    rig.tts.speak("A long answer. And more of it.")
    sink = rig.wait_audio()
    before = time.perf_counter()
    rig.tts.stop()
    assert time.perf_counter() - before < 0.1
    assert sink.muted and not rig.tts.speaking  # silent as soon as stop() returns
    assert rig.tts.wait_idle(2)
    assert sink.aborted and not sink.closed
    assert rig.tts.last_stop_latency_ms is not None
    assert 0 <= rig.tts.last_stop_latency_ms < 100
    written = len(sink.blocks)
    time.sleep(3 * BLOCK_MS / 1000)
    assert len(sink.blocks) == written  # silent after stop
    assert rig.finish_count == 0


def test_stop_does_not_wait_for_synthesis() -> None:
    rig = Rig()
    gate = rig.synth.gates["Slow."] = threading.Event()
    rig.tts.speak("Slow. Never reached.")
    before = time.perf_counter()
    rig.tts.stop()
    assert time.perf_counter() - before < 0.1
    assert rig.tts.wait_idle(2)  # released although synthesis is still running
    gate.set()
    time.sleep(0.05)
    assert rig.sinks == []  # the late audio is never played
    assert rig.synth.sentences == ["Slow."]
    assert rig.finish_count == 0


def test_stop_while_the_buffered_tail_is_still_playing() -> None:
    rig = Rig()

    class LaggingSink(FakeAudioSink):
        latency_s = 5.0

    sinks: list[LaggingSink] = []
    rig.tts.sink_factory = lambda rate: sinks.append(LaggingSink(rate)) or sinks[-1]
    rig.tts.speak("Short.")
    time.sleep(0.05)
    assert rig.tts.speaking
    rig.tts.stop()
    assert rig.tts.wait_idle(1)  # well before the 5 s tail would have ended
    assert sinks[0].aborted and rig.finish_count == 0


def test_stop_when_silent_does_nothing() -> None:
    rig = Rig()
    rig.tts.stop()
    rig.tts.speak("   ")
    assert not rig.tts.speaking
    assert rig.tts.last_stop_latency_ms is None
    assert rig.sinks == [] and rig.finish_count == 0


def test_new_speech_replaces_the_old_without_overlap() -> None:
    rig = Rig(seconds=3.0, realtime=True)
    rig.tts.speak("Old.")
    old = rig.wait_audio()
    rig.synth.seconds = 0.06
    rig.tts.speak("New.")
    rig.wait_finished()
    assert old.aborted
    assert len(rig.sinks) == 2 and rig.sinks[1].closed
    assert rig.finish_count == 1  # only the new one finished
    assert rig.tts.last_stop_latency_ms is None  # a replacement is not a stop


@pytest.mark.parametrize("broken", ["synthesiser", "sink"])
def test_errors_end_the_utterance_without_crashing(broken: str) -> None:
    rig = Rig()

    def fail(*_: object) -> None:
        raise OSError("no device or model")

    if broken == "synthesiser":
        rig.synth.synthesize = fail
    else:
        rig.tts.sink_factory = fail
    rig.tts.speak("Hello.")
    rig.wait_finished()
    assert not rig.tts.speaking
    assert isinstance(rig.tts.last_error, OSError)


def test_human_speech_stops_the_real_adapter() -> None:
    """Invariant 2 (stops when interrupted) with PiperTTS wired to the core."""
    rig = Rig(seconds=3.0, realtime=True)
    clock = FakeClock()
    assistant = Assistant(FakeLLM(clock), rig.tts, {}, clock)
    rig.tts.on_finished = lambda: assistant.handle(PlaybackFinished())

    assistant.handle(Heard("ana", "We should ship on Friday."))
    assert not rig.tts.speaking and rig.synth.sentences == []  # invariant 1: not called

    assistant.handle(Heard("ana", "Red Water, what's next?"))
    sink = rig.wait_audio()
    assistant.handle(SpeechStarted("ben"))
    assert sink.muted and not rig.tts.speaking
    assert assistant.metrics.interruptions == 1
    assert rig.tts.wait_idle(2)


class FakeStream:
    latency = 0.02

    def __init__(self, callback, **_: object) -> None:
        self.callback = callback
        self.calls: list[str] = []

    def pull(self, frames: int = 160) -> np.ndarray:
        """What the device would play next."""
        out = np.empty((frames, 1), dtype=np.int16)
        times = SimpleNamespace(currentTime=1.0, outputBufferDacTime=1.009)
        self.callback(out, frames, times, None)
        return out[:, 0]

    def start(self) -> None:
        self.calls.append("start")

    def stop(self) -> None:
        self.calls.append("stop")

    def abort(self) -> None:
        self.calls.append("abort")

    def close(self) -> None:
        self.calls.append("close")


def test_device_sink_is_silent_from_the_next_callback_after_mute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(OutputStream=FakeStream))
    sink = SoundDeviceSink(16_000)
    sink.write(np.full(480, 7, dtype=np.int16))
    assert (sink._stream.pull() == 7).all()
    assert sink.mute() == pytest.approx(0.019)  # one callback + reported DAC delay
    assert (sink._stream.pull() == 0).all()  # the 320 buffered samples are dropped
    sink.write(np.full(480, 7, dtype=np.int16))
    assert (sink._stream.pull() == 0).all()  # and nothing more gets in
    sink.abort()
    assert sink._stream.calls == ["start", "abort", "close"]


def test_say_script_rejects_blank_text_instead_of_waiting_forever() -> None:
    script = Path(__file__).resolve().parents[1] / "scripts" / "say.py"
    result = subprocess.run(
        [sys.executable, str(script), "  "], capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 2
    assert "nothing to say" in result.stderr


def test_voice_comes_from_env(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("REDWATER_TTS_VOICE", "en_GB-alan-low")
    assert PiperSynthesiser(models_dir=tmp_path).voice == "en_GB-alan-low"
    monkeypatch.setenv("REDWATER_TTS_VOICE", "")
    assert PiperSynthesiser(models_dir=tmp_path).voice == "en_US-lessac-low"
    assert list(tmp_path.iterdir()) == []  # nothing downloaded until first use
