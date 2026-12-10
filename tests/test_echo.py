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
    assert not g.allows(tone(0.045))  # 1.5x the expected echo: still its own voice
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
    assert g.is_own_voice("we picked fried for the beta")  # 'Friday' heard as 'fried'
    assert not g.is_own_voice("fried.")  # 1-2 words: exact only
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


def _speaker_app():
    import time

    clock = FakeClock()
    tts = FakeTTS(clock)
    app = App(FakeLLM(clock), tts, show=lambda line: None)
    t = Clock()
    t.t = time.monotonic()
    guard = EchoGuard(clock=t)
    app.enable_speaker_mode(guard)
    return app, tts, guard, t


def _queued(app) -> list[str]:
    out = []
    while not app.events.empty():
        e = app.events.get_nowait()
        if isinstance(e, Heard):
            out.append(e.text)
    return out


def test_app_drops_its_own_voice_but_never_typed_lines() -> None:
    import time

    app, tts, guard, t = _speaker_app()
    app.step(Heard("you", "Red Water, add a task to book the room."))
    guard.note_playback(playback(0.3))
    app.submit(SpeechStarted("room"))  # a false start during playback (the echo)
    app.submit(Heard("room", "Book the room. Shall I go ahead?", ended_at=time.monotonic()))
    app.submit(Heard("you", "Shall I go ahead?"))  # typed: always a person
    assert _queued(app) == ["Shall I go ahead?"]
    assert guard.dropped == 1


@pytest.mark.parametrize(
    "answer",
    ["Go ahead.", "Yes, go ahead.", "Red Water, book the room", "Book the room.", "Stop."],
)
def test_a_person_answering_after_playback_is_never_dropped(answer) -> None:
    import time

    app, tts, guard, t = _speaker_app()
    guard.note_said("Create task 'Book the room'. Shall I go ahead? I stopped there.")
    guard.note_playback(playback(0.3))
    t.t += 1.0  # playback (and its tail) ended; the person starts answering now
    app.submit(SpeechStarted("room"))
    app.submit(Heard("room", answer, ended_at=time.monotonic()))
    assert _queued(app) == [answer]


@pytest.mark.parametrize("echo", ["Go ahead.", "Shall I go ahead?", "Red Water, how can I help?"])
def test_an_echo_that_looks_like_a_call_or_a_yes_is_still_dropped(echo) -> None:
    import time

    app, tts, guard, t = _speaker_app()
    guard.note_said(f"Create task 'Book the room'. {echo} Shall I go ahead?")
    guard.note_playback(playback(0.3))
    app.submit(SpeechStarted("room"))  # started during playback: could be the echo
    app.submit(Heard("room", echo, ended_at=time.monotonic()))
    assert _queued(app) == []


def test_an_echoed_go_ahead_never_approves_its_own_proposal() -> None:
    import time

    app, tts, guard, t = _speaker_app()
    app.step(Heard("you", "Red Water, add a task to book the room."))
    assert [a.status for a in app.assistant.actions.values()] == ["pending"]
    guard.note_playback(playback(0.3))  # it is saying "... Shall I go ahead?"
    app.submit(SpeechStarted("room"))
    app.submit(Heard("room", "Shall I go ahead?", ended_at=time.monotonic()))
    app.submit(Heard("room", "Go ahead.", ended_at=time.monotonic()))
    app.drain()
    assert [a.status for a in app.assistant.actions.values()] == ["pending"]


@pytest.mark.parametrize("correction", ["No, book the hall.", "Book the hall instead."])
def test_a_person_correcting_it_during_playback_is_kept(correction) -> None:
    g = EchoGuard(clock=Clock())
    g.note_said("Create task 'Book the room'. Shall I go ahead?")
    g.note_playback(playback(0.3))
    assert not g.is_own_voice(correction)


def test_words_out_of_order_are_not_an_echo() -> None:
    g = EchoGuard(clock=Clock())
    g.note_said("Shall I go ahead and book the room?")
    g.note_playback(playback(0.3))
    assert g.is_own_voice("go ahead and book the room")
    assert not g.is_own_voice("the room book ahead go")


def test_a_person_just_under_the_threshold_does_not_raise_it() -> None:
    clock = Clock()
    g = EchoGuard(clock=clock)
    for _ in range(40):  # learn the echo: mic hears 10% of playback
        g.note_playback(playback(0.3))
        g.allows(tone(0.03))
        clock.t += 0.032
    before = g.coupling
    for _ in range(31):  # a person just under the threshold (~1.4x the echo) for 1 s
        g.note_playback(playback(0.3))
        g.allows(tone(0.042))
        clock.t += 0.032
    assert g.coupling <= before * 1.15
    g.note_playback(playback(0.3))
    assert g.allows(tone(0.07))  # ~2.3x: still gets through afterwards


def test_speaker_mode_end_to_end_echo_never_stops_it_a_person_does() -> None:
    """playback -> on_block -> guard; mic frames -> Segmenter(gate) -> App -> TTS stop."""
    app, tts, guard, t = _speaker_app()

    class Txt:
        def transcribe(self, audio):
            return "wait"

    seg = Segmenter(lambda f: 1.0, Txt(), app.submit, gate=guard.allows)
    app.step(Heard("you", "Red Water, tell me about the plan."))
    assert tts.speaking
    for _ in range(60):  # 2 s of Red Water's echo in the mic
        guard.note_playback(playback(0.3))
        seg.push(tone(0.03))
        t.t += 0.032
    assert tts.speaking and app.assistant.metrics.interruptions == 0
    for _ in range(6):  # a person, clearly louder
        guard.note_playback(playback(0.3))
        seg.push(tone(0.2))
        t.t += 0.032
    assert not tts.speaking and app.assistant.metrics.interruptions == 1


def test_ratio_from_env(monkeypatch) -> None:
    from redwater.echo import ratio_from_env

    monkeypatch.setenv("REDWATER_ECHO_RATIO", "2")
    assert ratio_from_env() == 2
    for bad in ("x", "0", "-1"):
        monkeypatch.setenv("REDWATER_ECHO_RATIO", bad)
        assert ratio_from_env() == 1.5


@pytest.mark.parametrize("word", ["Wait!", "Wait what?", "Stop it."])
def test_a_short_barge_in_is_not_mistaken_for_close_words(word) -> None:
    # Live test 2026-12-10: "Wait!" stopped Red Water and was then dropped as its own voice,
    # because 'wait' is close to 'what' in its reply.
    g = EchoGuard(clock=Clock())
    g.note_said("I can take notes, recall what was said, and stopped it.")
    g.note_playback(playback(0.3))
    assert not g.is_own_voice(word)


def test_stop_button_stops_red_water_like_a_person_talking() -> None:
    from redwater.app import parse_command
    from redwater.web import command_to_event

    assert parse_command("/x") == SpeechStarted("stop button")
    assert command_to_event({"cmd": "stop"}) == SpeechStarted("stop button")
    clock = FakeClock()
    tts = FakeTTS(clock)
    app = App(FakeLLM(clock), tts, show=lambda line: None)
    app.step(Heard("you", "Red Water, tell me about the plan."))
    assert tts.speaking
    app.submit(command_to_event({"cmd": "stop"}))
    assert not tts.speaking and app.assistant.metrics.interruptions == 1
