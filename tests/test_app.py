"""The live app's wiring (P2/P4/P6), end to end with offline fakes: no mic, network or sound."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from redwater.app import App, parse_command
from redwater.core import (
    Approve,
    ButtonPressed,
    Heard,
    PlaybackFinished,
    Reject,
    SpeechStarted,
    Undo,
    strip_wake,
)
from redwater.fakes import FakeClock, FakeLLM, FakeTTS


def make_app(tmp_path: Path | None = None) -> tuple[App, FakeTTS, FakeLLM, list[str]]:
    clock = FakeClock()
    llm, tts, shown = FakeLLM(clock, latency_ms=0), FakeTTS(clock), []
    app = App(llm, tts, show=shown.append, log_path=tmp_path / "s.jsonl" if tmp_path else None)
    return app, tts, llm, shown


def run(app: App, *events) -> None:
    for e in events:
        app.submit(e)
    app.drain()


# ---- invariant 1: speaks only when called ----


def test_chatter_is_shown_but_not_answered() -> None:
    app, tts, llm, shown = make_app()
    run(app, Heard("room", "I think the budget is fine."), Heard("room", "Red Water's notes."))
    assert tts.spoken == [] and llm.calls == []
    assert any("I think the budget is fine." in line for line in shown)


def test_called_by_name_answers_and_shows_the_reply() -> None:
    app, tts, llm, shown = make_app()
    run(app, Heard("room", "Red Water, what is next?"))
    assert tts.spoken == ["Answer to: what is next?"]
    assert any("🔴 Red Water: Answer to: what is next?" in line for line in shown)


def test_button_addresses_the_next_line_only() -> None:
    app, tts, _, _ = make_app()
    run(app, ButtonPressed(), Heard("you", "list the risks please"), Heard("you", "thanks"))
    assert tts.spoken == ["Answer to: list the risks please"]


# ---- invariant 2: stops when interrupted ----


def test_human_speech_stops_playback() -> None:
    app, tts, _, shown = make_app()
    run(app, Heard("room", "Red Water, what is next?"))
    assert tts.speaking
    run(app, SpeechStarted("room"))
    assert not tts.speaking and app.assistant.metrics.interruptions == 1
    assert any("stopped" in line for line in shown)


def test_reply_is_dropped_if_someone_starts_talking_while_the_model_thinks() -> None:
    app, tts, llm, shown = make_app()
    llm.during_next_call = lambda: app.submit(SpeechStarted("room"))  # mic thread, mid-call
    run(app, Heard("room", "Red Water, add a task to book the room."))
    assert tts.spoken == [] and app.assistant.actions == {}
    assert app.assistant.metrics.dropped_replies == 1
    assert any("reply dropped" in line for line in shown)


def test_playback_finished_is_not_an_interruption() -> None:
    app, tts, _, _ = make_app()
    run(app, Heard("room", "Red Water, hi?"))
    tts.finish()
    run(app, PlaybackFinished(), SpeechStarted("room"))
    assert app.assistant.metrics.interruptions == 0


# ---- invariant 3: asks before acting ----


def test_proposal_waits_for_approval_then_undo() -> None:
    app, tts, _, shown = make_app()
    run(app, Heard("room", "Red Water, add a task to book the room."))
    assert app.tool.tasks == {}
    assert tts.spoken[-1].endswith("Shall I go ahead?")
    assert "#" not in tts.spoken[-1]  # ids are shown on screen, not read aloud
    assert any("❓ action #1 pending" in line for line in shown)

    run(app, Approve())
    assert list(app.tool.tasks.values()) == ["book the room"]
    assert any("✅ action #1 executed" in line for line in shown)

    run(app, Undo())
    assert app.tool.tasks == {}
    assert any("↩️  action #1 undone" in line for line in shown)


def test_reject_never_executes() -> None:
    app, _, _, shown = make_app()
    run(app, Heard("room", "Red Water, add a task to book the room."), Reject(), Approve())
    assert app.tool.tasks == {}
    assert any("action #1 rejected" in line for line in shown)


# ---- plumbing ----


@pytest.mark.parametrize(
    "line, expected",
    [
        ("Red Water, hi", Heard("you", "Red Water, hi")),
        ("/a", Approve(None)),
        ("/a 2", Approve(2)),
        ("/approve #3", Approve(3)),
        ("/r", Reject(None)),
        ("/u 1", Undo(1)),
        ("/b", ButtonPressed()),
        ("/q", "quit"),
        ("/s", "status"),
        ("/nonsense", "help"),
        ("   ", None),
    ],
)
def test_parse_command(line: str, expected: object) -> None:
    assert parse_command(line) == expected


def test_a_failing_model_does_not_end_the_meeting() -> None:
    app, tts, llm, shown = make_app()

    def boom(request, transcript):
        raise RuntimeError("network down")

    llm.respond = boom  # type: ignore[method-assign]
    run(app, Heard("room", "Red Water, hi?"))
    run(app, Heard("room", "still here"))
    assert any("error handling Heard" in line for line in shown)
    assert any("still here" in line for line in shown)


def test_session_log_and_status(tmp_path: Path) -> None:
    app, _, _, _ = make_app(tmp_path)
    run(app, Heard("room", "Red Water, add a task to book the room."), Approve())
    records = [json.loads(x) for x in (tmp_path / "s.jsonl").read_text().splitlines()]
    assert [r["event"] for r in records] == ["Heard", "Approve"]
    assert records[0]["text"] == "Red Water, add a task to book the room."
    status = "\n".join(app.status_lines())
    assert "book the room" in status and "Response time" in status


def test_background_thread_handles_events() -> None:
    app, tts, _, _ = make_app()
    app.start()
    app.submit(Heard("room", "Red Water, what is next?"))
    app.close(timeout=5)
    assert tts.spoken == ["Answer to: what is next?"]


def test_mic_to_core_with_background_stt() -> None:
    """Segmenter (VAD + STT on its own thread) -> app queue -> core."""
    from redwater.audio_in import FRAME, Segmenter

    app, tts, _, _ = make_app()

    class Scripted:
        def transcribe(self, audio):
            return "Red Water, what is next?"

    probs = iter([1.0] * 20 + [0.0] * 30)
    seg = Segmenter(lambda f: next(probs), Scripted(), app.submit, background_stt=True)
    for _ in range(50):
        seg.push(np.zeros(FRAME, dtype=np.float32))
    seg.close()
    app.drain()
    assert tts.spoken == ["Answer to: what is next?"]


# ---- wake rule additions (P2) ----


@pytest.mark.parametrize(
    "text, expected",
    [
        ("What's on the agenda, Red Water?", "What's on the agenda?"),
        ("Summarise that for us, Red Water.", "Summarise that for us"),
        ("I already told Red Water.", None),
        (", Red Water", None),
        ("Red Water add-on is broken", None),
        ("Red Water how-to is outdated", None),
        ("Red Water add a task to call Bob", "add a task to call Bob"),
        # statements that end with the name are not calls (review P2 #4)
        ("We should keep the old one, not the new one, Red Water.", None),
        ("I said, hey Red Water.", None),
        ("Okay, Red Water.", ""),  # greeting + name is a call (E5 rule)
    ],
)
def test_wake_rule_p2_additions(text: str, expected: str | None) -> None:
    assert strip_wake(text) == expected


def test_approve_or_undo_with_nothing_to_act_on_says_so() -> None:
    app, _, _, shown = make_app()
    run(app, Approve(), Undo())
    assert any("nothing pending" in line for line in shown)
    assert any("nothing to undo" in line for line in shown)


# ---- review P2 fixes ----


def test_barge_in_does_not_wait_for_the_core_thread() -> None:
    """Review P2 #1: the voice stops inside submit(), even if the core thread is busy."""
    app, tts, _, _ = make_app()
    run(app, Heard("room", "Red Water, what is next?"))
    assert tts.speaking
    app.submit(SpeechStarted("room"))  # no drain: the core thread is 'stuck' on a model call
    assert not tts.speaking
    assert app.assistant.metrics.interruptions == 1
    app.drain()
    assert app.assistant.metrics.interruptions == 1  # not counted twice


def test_speech_during_transcription_makes_the_reply_stale() -> None:
    """Review P2 #2: someone starts talking after the utterance ended but before it is handled."""
    import time

    app, tts, _, _ = make_app()
    app.submit(SpeechStarted("room"))  # the caller's own speech start
    ended = time.monotonic()
    time.sleep(0.01)
    app.submit(SpeechStarted("room"))  # someone else, while speech-to-text was still running
    app.submit(Heard("room", "Red Water, what is next?", ended_at=ended))
    app.drain()
    assert tts.spoken == [] and app.assistant.metrics.dropped_replies == 1


def test_own_speech_start_does_not_make_the_reply_stale() -> None:
    import time

    app, tts, _, _ = make_app()
    app.submit(SpeechStarted("room"))
    time.sleep(0.01)
    app.submit(Heard("room", "Red Water, what is next?", ended_at=time.monotonic()))
    app.drain()
    assert tts.spoken == ["Answer to: what is next?"]


def test_typed_request_replaces_what_red_water_was_saying() -> None:
    app, tts, _, _ = make_app()
    run(app, Heard("you", "Red Water, what is next?"))
    run(app, Heard("you", "Red Water, and then?"))
    assert tts.spoken == ["Answer to: what is next?", "Answer to: and then?"]
    assert len(tts.stopped_at_ms) == 1


# ---- P12: from the lead's live test ----


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Should we ship on Friday Redwater?", "Should we ship on Friday?"),
        ("should be shipped on Friday, Redwater.", "should be shipped on Friday?"),
        ("Should be shift on Friday, red water.", "Should be shift on Friday?"),
        ("What's next Red Water?", "What's next?"),
        ("I saw it on Red Water.", None),
        ("I saw it on Red Water", None),
        ("Did the team like Red Water", None),  # no comma, no "?": not set apart
    ],
)
def test_live_trailing_calls(text: str, expected: str | None) -> None:
    assert strip_wake(text) == expected


@pytest.mark.parametrize(
    "text, decision",
    [
        ("Yes.", "approve"),
        ("Yes, go ahead.", "approve"),
        ("Okay do it", "approve"),
        ("go ahead please", "approve"),
        ("No.", "reject"),
        ("Cancel that.", "reject"),
        ("Never mind.", "reject"),
        ("Undo that.", "undo"),
        ("Take it back.", "undo"),
        ("Yes, I think the budget is fine.", None),
        ("No idea what you mean.", None),
        ("Undo the last three commits on main", None),
    ],
)
def test_voice_decision(text: str, decision: str | None) -> None:
    from redwater.core import voice_decision

    assert voice_decision(text) == decision


def test_voice_yes_through_the_app() -> None:
    app, tts, _, shown = make_app()
    run(app, Heard("room", "Red Water, add a task to book the room."), Heard("room", "Yes."))
    assert list(app.tool.tasks.values()) == ["book the room"]
    assert any("✅ action #1 executed" in line for line in shown)


# ---- review P12: negatives ----


@pytest.mark.parametrize(
    "text",
    [
        "What do you think of Red Water?",
        "Should we demo Red Water?",
        "Are we still using Red Water?",
        "Who built Red Water?",
        "Let's go with red water?",
        "Do people like Red Water?",
        "Is anyone testing Red Water?",
    ],
)
def test_questions_about_red_water_are_not_calls(text: str) -> None:
    assert strip_wake(text) is None


@pytest.mark.parametrize(
    "text", ["Okay.", "Yeah.", "Sure.", "Yeah, yeah.", "Okay thanks.", "No.", "Nope."]
)
def test_filler_never_approves_or_rejects(text: str) -> None:
    app, _, _, _ = make_app()
    run(app, Heard("alice", "Red Water, add a task to book the room."), Heard("bob", text))
    assert app.tool.tasks == {}
    assert [a.status for a in app.assistant.actions.values()] == ["pending"]


def test_bare_yes_after_red_water_said_something_else_does_nothing() -> None:
    app, _, _, _ = make_app()
    run(
        app,
        Heard("alice", "Red Water, add a task to book the room."),
        Heard("alice", "Red Water, what is next?"),
        Heard("alice", "Yes."),
    )
    assert app.tool.tasks == {}


@pytest.mark.parametrize(
    "text", ["Go ahead, Red Water.", "Yes, Red Water.", "Okay Red Water, do it"]
)
def test_addressed_approval_with_name_at_the_end(text: str) -> None:
    app, _, _, _ = make_app()
    run(app, Heard("alice", "Red Water, add a task to book the room."))
    run(app, Heard("alice", "Red Water, what is next?"))  # window closed: must be addressed
    run(app, Heard("alice", text))
    assert list(app.tool.tasks.values()) == ["book the room"]


def test_addressed_no_rejects() -> None:
    app, _, _, _ = make_app()
    run(
        app,
        Heard("alice", "Red Water, add a task to book the room."),
        Heard("alice", "No, Red Water."),
    )
    assert [a.status for a in app.assistant.actions.values()] == ["rejected"]


# ---- P9: live messages for the web UI ----


def test_app_publishes_meeting_messages() -> None:
    app, tts, _, _ = make_app()
    got: list[dict] = []
    app.subscribe(got.append)
    run(app, Heard("room", "chatter"), Heard("room", "Red Water, add a task to book the room."))
    run(app, SpeechStarted("room"))
    types = [m["type"] for m in got]
    assert {"heard", "said", "action", "state", "metrics", "speech", "stopped"} <= set(types)
    action = next(m for m in got if m["type"] == "action")
    assert action == {**action, "id": 1, "status": "pending"}
    assert [m["called"] for m in got if m["type"] == "heard"] == [False, True]
    assert app.snapshot()["metrics"]["interruptions"] == 1


def test_a_broken_listener_does_not_hurt_the_meeting() -> None:
    app, tts, _, _ = make_app()

    def broken(message: dict) -> None:
        raise RuntimeError("browser went away")

    app.subscribe(broken)
    run(app, Heard("room", "Red Water, what is next?"))
    assert tts.spoken == ["Answer to: what is next?"]
