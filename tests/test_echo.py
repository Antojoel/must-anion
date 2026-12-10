"""Speaker mode (P19): Red Water does not hear itself, but a person can still interrupt it."""

from __future__ import annotations

import numpy as np
import pytest

from redwater.app import App
from redwater.audio_in import FRAME, Segmenter
from redwater.core import Heard, SpeechStarted
from redwater.echo import EchoGuard, rms, speaker_mode_for
from redwater.fakes import FakeAudioSink, FakeClock, FakeLLM, FakeSynthesiser, FakeTTS
from redwater.tts_piper import PiperTTS


class Clock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


def tone(level: float, n: int = FRAME) -> np.ndarray:
    return np.full(n, level, dtype=np.float32)


def playback(level: float) -> np.ndarray:
    return np.full(1600, int(level * 32767), dtype=np.int16)


def test_rms() -> None:
    assert rms(tone(0.5)) == pytest.approx(0.5)
    assert rms(playback(0.5)) == pytest.approx(0.5, rel=1e-3)
    assert rms(np.zeros(0, dtype=np.float32)) == 0.0


def test_nothing_playing_lets_everything_through() -> None:
    g = EchoGuard(clock=Clock())
    assert g.allows(tone(0.001)) and g.allows(tone(0.5))


def test_echo_is_learned_and_ignored_but_a_louder_person_gets_through() -> None:
    clock = Clock()
    g = EchoGuard(clock=clock)
    for _ in range(40):  # ~1.3 s of Red Water speaking; the mic hears 10% of it
        g.note_playback(playback(0.3))
        assert not g.allows(tone(0.03))  # its own voice: never a barge-in
        clock.t += 0.032
    assert g.coupling == pytest.approx(0.1, rel=0.2)
    g.note_playback(playback(0.3))
    assert g.allows(tone(0.12))  # a person 4x louder than the echo: barge-in still works
    g.note_playback(playback(0.3))
    assert not g.allows(tone(0.07))  # 2.3x the echo: within the echo's own swings
    assert g.echo_frames == 41


def test_quiet_frames_during_playback_never_count_even_before_learning() -> None:
    g = EchoGuard(clock=Clock())
    g.note_playback(playback(0.3))
    assert not g.allows(tone(0.05))  # starts conservative (coupling 1.0)


def test_after_the_tail_everything_counts_again() -> None:
    clock = Clock()
    g = EchoGuard(clock=clock)
    g.note_playback(playback(0.3))
    clock.t += g.window_s + g.tail_s + 0.01
    assert g.allows(tone(0.01)) and not g.playing()


def test_own_words_are_dropped_only_right_after_playing() -> None:
    clock = Clock()
    g = EchoGuard(clock=clock)
    g.note_said("Done: Create task 'Send deck to client'.")
    g.note_playback(playback(0.3))
    clock.t += 0.5
    assert g.is_own_voice("Done.")
    assert g.is_own_voice("create task send deck to client")
    assert not g.is_own_voice("No, wait, I meant the venue.")
    g.note_said("We picked Friday for the beta.")
    assert g.is_own_voice("fried.")  # live test: 'Friday' came back as 'fried'
    assert not g.is_own_voice("stop")
    clock.t += 10  # long after it stopped playing: a person saying "Done." is a person
    assert not g.is_own_voice("Done.")
    assert g.dropped == 3


@pytest.mark.parametrize(
    ("name", "setting", "on"),
    [
        ("MacBook Pro Speakers", "auto", True),
        ("Built-in Output", "auto", True),
        ("Nirvana Ion ANC", "auto", False),
        ("AirPods Pro", "auto", False),
        ("External Headphones", "auto", False),
        ("Nirvana Ion ANC", "on", True),
        ("MacBook Pro Speakers", "off", False),
    ],
)
def test_speaker_mode_auto(name, setting, on) -> None:
    assert speaker_mode_for(name, setting) is on


def test_segmenter_gate_blocks_the_start_only() -> None:
    events: list = []
    allowed = {"v": False}

    class Txt:
        def transcribe(self, audio):
            return "hello"

    seg = Segmenter(lambda f: 1.0, Txt(), events.append, gate=lambda f: allowed["v"])
    for _ in range(20):
        seg.push(tone(0.1))
    assert events == []  # echo: never starts an utterance
    allowed["v"] = True
    for _ in range(20):
        seg.push(tone(0.1))
    assert isinstance(events[0], SpeechStarted)


def test_tts_reports_each_block_it_plays() -> None:
    blocks: list = []
    tts = PiperTTS(synthesiser=FakeSynthesiser(), sink_factory=lambda rate: FakeAudioSink(rate))
    tts.on_block = blocks.append
    tts.speak("Hello there.")
    assert tts.wait_idle(5) and blocks


def test_app_drops_its_own_voice_but_never_typed_lines() -> None:
    clock = FakeClock()
    tts = FakeTTS(clock)
    app = App(FakeLLM(clock), tts, show=lambda line: None)
    t = Clock()
    guard = EchoGuard(clock=t)
    app.enable_speaker_mode(guard)
    app.step(Heard("you", "Red Water, add a task to book the room."))
    guard.note_playback(playback(0.3))
    app.submit(Heard("room", "Book the room. Shall I go ahead?", ended_at=1.0))
    app.submit(Heard("you", "Shall I go ahead?"))  # typed: always a person
    queued = []
    while not app.events.empty():
        queued.append(app.events.get_nowait())
    assert [e.text for e in queued] == ["Shall I go ahead?"]
    assert guard.dropped == 1


def test_ratio_from_env(monkeypatch) -> None:
    from redwater.echo import ratio_from_env

    monkeypatch.setenv("REDWATER_ECHO_RATIO", "4")
    assert ratio_from_env() == 4
    for bad in ("x", "0", "-1"):
        monkeypatch.setenv("REDWATER_ECHO_RATIO", bad)
        assert ratio_from_env() == 3.0
