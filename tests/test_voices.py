"""Kokoro voice + live voice switching (P17). No model files or sound needed."""

from __future__ import annotations

import time

import numpy as np
import pytest

from redwater.app import App
from redwater.fakes import FakeAudioSink, FakeClock, FakeLLM, FakeSynthesiser
from redwater.tts_kokoro import KokoroSynthesiser
from redwater.tts_piper import PiperTTS
from redwater.voices import VoiceManager
from redwater.web import command_to_event


class FakeKokoroEngine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def create(self, text, voice, speed, lang):
        self.calls.append((text, voice))
        return np.full(2400, 0.5, dtype=np.float32), 24_000


def test_kokoro_returns_int16_at_24k_and_shares_the_model_across_voices() -> None:
    engine = FakeKokoroEngine()
    synth = KokoroSynthesiser("af_heart", engine=engine)
    audio = synth.synthesize("Hello.")
    assert audio.dtype == np.int16 and synth.sample_rate == 24_000
    assert int(audio[0]) == int(0.5 * 32767)
    other = synth.with_voice("bm_george")
    other.synthesize("Hi.")
    assert engine.calls == [("Hello.", "af_heart"), ("Hi.", "bm_george")]
    assert other._engine is synth._engine  # no reload


class Named(FakeSynthesiser):
    def __init__(self, name: str, rate: int) -> None:
        super().__init__(sample_rate=rate)
        self.name = name
        self.loaded = False

    def load(self) -> None:
        self.loaded = True


def manager(applied: list) -> VoiceManager:
    return VoiceManager(
        applied.append,
        factories={
            "kokoro": lambda v: Named(f"kokoro:{v}", 24_000),
            "piper": lambda v: Named(f"piper:{v}", 16_000),
        },
        voices={"kokoro": {"af_heart": "Heart", "bm_george": "George"}, "piper": {"lessac": "x"}},
    )


def test_voice_manager_selects_loads_caches_and_validates() -> None:
    applied: list = []
    vm = manager(applied)
    a = vm.select("kokoro", None)  # default = first voice
    assert (vm.engine, vm.voice, a.name, a.loaded) == (
        "kokoro",
        "af_heart",
        "kokoro:af_heart",
        True,
    )
    vm.select("piper")
    again = vm.select("kokoro", "af_heart")
    assert again is a  # cached
    assert [s.name for s in applied] == ["kokoro:af_heart", "piper:lessac", "kokoro:af_heart"]
    for engine, voice in [("espeak", None), ("kokoro", "nope"), ("kokoro", 3), (None, None)]:
        assert not vm.valid(engine, voice)
        with pytest.raises(ValueError):
            vm.select(engine, voice)  # type: ignore[arg-type]
    opts = vm.options()
    assert opts["engine"] == "kokoro" and {e["id"] for e in opts["engines"]} == {"kokoro", "piper"}


def test_switch_applies_from_the_next_utterance_and_uses_its_rate() -> None:
    sinks: list[FakeAudioSink] = []

    def sink_factory(rate: int) -> FakeAudioSink:
        sinks.append(FakeAudioSink(rate))
        return sinks[-1]

    kokoro, piper = Named("k", 24_000), Named("p", 16_000)
    tts = PiperTTS(synthesiser=kokoro, sink_factory=sink_factory)
    tts.speak("One.")
    tts.set_synthesiser(piper)  # mid-meeting switch
    assert tts.wait_idle(5)
    tts.speak("Two.")
    assert tts.wait_idle(5)
    assert [s.sample_rate for s in sinks] == [24_000, 16_000]


def test_app_switches_voice_from_the_ui_and_previews(tmp_path) -> None:
    clock = FakeClock()
    applied: list = []
    spoken: list[str] = []

    class TTS:
        speaking = False

        def speak(self, text: str) -> None:
            spoken.append(text)

        def stop(self) -> None:
            pass

    app = App(FakeLLM(clock), TTS(), show=lambda line: None)
    app.voices = manager(applied)
    app.voices.select("kokoro")
    got: list[dict] = []
    app.subscribe(got.append)
    assert app.set_voice("piper", None, preview=True)
    assert not app.set_voice("espeak", None)
    deadline = time.monotonic() + 5
    while not spoken and time.monotonic() < deadline:
        app.drain()
        time.sleep(0.01)
    assert app.voices.engine == "piper"
    assert spoken == [App.PREVIEW]
    assert any(m["type"] == "voice" and m["engine"] == "piper" for m in got)
    assert app.latest_snapshot["voice"]["engine"] == "piper"


def test_voice_is_not_a_meeting_event() -> None:
    assert command_to_event({"cmd": "voice", "engine": "kokoro"}) is None
