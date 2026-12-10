"""Meeting summary (P7): decisions from the model, action items from the approval log."""

from __future__ import annotations

import json

from redwater.app import App, parse_command
from redwater.core import (
    SUMMARY_RE,
    Approve,
    Assistant,
    Heard,
    SpeechStarted,
    SummaryRequested,
    Undo,
    first_sentences,
)
from redwater.fakes import FakeClock, FakeLLM, FakeTTS
from redwater.interfaces import ActionProposal, Reply
from redwater.tools import MockTaskTool
from redwater.web import command_to_event


class SummaryLLM(FakeLLM):
    """FakeLLM that gives a scripted summary, and tries (wrongly) to propose an action with it."""

    TEXT = "We decided to ship on Friday. Open question: who books the venue. Bob owns the deck."

    def respond(self, request: str, transcript: list[str]) -> Reply:
        if request.startswith("Summarise this meeting"):
            self.calls.append(request)
            self.last_transcript = list(transcript)
            return Reply(self.TEXT, action=ActionProposal("create_task", {"title": "sneaky"}, "x"))
        return super().respond(request, transcript)


def make(llm_cls=SummaryLLM):
    clock = FakeClock()
    llm = llm_cls(clock)
    tts = FakeTTS(clock)
    tool = MockTaskTool()
    return Assistant(llm, tts, {tool.name: tool}, clock), llm, tts, tool


def test_called_summary_speaks_at_most_three_sentences_with_action_counts() -> None:
    a, llm, tts, _ = make()
    a.handle(Heard("alice", "We agreed to ship on Friday."))
    a.handle(Heard("bob", "Red Water, add a task to book the venue."))
    a.handle(Approve())
    a.handle(Heard("alice", "Red Water, create a task to send the deck."))
    a.handle(Heard("bob", "Red Water, summarise the meeting."))
    said = tts.spoken[-1]
    assert said.startswith("We decided to ship on Friday. Open question: who books the venue.")
    assert "Bob owns the deck" not in said  # cut to 2 model sentences + the action line
    assert said.endswith("Action items: 1 done, 1 waiting for approval.")
    assert len([s for s in said.split(". ") if s]) <= 3


def test_summary_never_proposes_or_runs_anything() -> None:
    a, _, _, tool = make()
    a.handle(Heard("alice", "We should ship on Friday."))
    a.handle(SummaryRequested())
    assert a.actions == {} and tool.tasks == {}


def test_action_items_come_from_the_log_with_status_and_owner() -> None:
    a, _, _, _ = make()
    a.handle(Heard("bob", "Red Water, add a task to book the venue."))
    a.handle(Approve())
    a.handle(Undo())
    a.actions[1].proposal.args["owner"] = "Bob"
    a.handle(Heard("bob", "Red Water, add a task to call the caterer."))
    a.handle(SummaryRequested())
    md = a.summaries[-1].markdown()
    assert "## Action items" in md
    assert "#1 Create task 'book the venue' (undone) — owner: Bob" in md
    assert "#2 Create task 'call the caterer' (waiting for approval)" in md
    assert SummaryLLM.TEXT in md


def test_nothing_said_yet_means_no_model_call_and_no_invention() -> None:
    a, llm, tts, _ = make()
    a.handle(SummaryRequested())
    assert llm.calls == [] and tts.spoken == ["There's nothing to summarise yet."]


def test_talking_over_the_thinking_drops_the_summary() -> None:
    clock = FakeClock()
    seq = {"n": 0}
    llm = SummaryLLM(clock)
    tts = FakeTTS(clock)
    a = Assistant(llm, tts, {}, clock, speech_seq=lambda: seq["n"])
    a.handle(Heard("alice", "We agreed on Friday."))
    llm.during_next_call = lambda: seq.__setitem__("n", 1)
    llm.respond = _with_hook(llm)
    a.handle(SummaryRequested())
    assert tts.spoken == [] and a.metrics.dropped_replies == 1


def _with_hook(llm):
    original = SummaryLLM.respond

    def respond(request, transcript):
        hook, llm.during_next_call = llm.during_next_call, None
        if hook:
            hook()
        return original(llm, request, transcript)

    return respond


def test_interrupting_the_summary_stops_it() -> None:
    a, _, tts, _ = make()
    a.handle(Heard("alice", "We agreed on Friday."))
    a.handle(SummaryRequested())
    assert tts.speaking
    a.handle(SpeechStarted("alice"))
    assert not tts.speaking and a.metrics.interruptions == 1


def test_summary_words_only_count_when_called() -> None:
    a, llm, tts, _ = make()
    a.handle(Heard("alice", "I'll send the summary after the meeting."))
    assert llm.calls == [] and tts.spoken == []
    for phrase in (
        "summarise the meeting",
        "give us a recap",
        "can you wrap up",
        "take the meeting minutes",
        "can you give us a quick recap",
        "what's the summary so far",
        "okay, wrap up",
        "summary please",
        "summarize that",
    ):
        assert SUMMARY_RE.search(phrase), phrase
    for phrase in (
        "what did we decide about hiring?",
        "add a task for Bob to send the meeting summary",
        "add a task to wrap up the docs",
        "create a task to recap with the client",
        "explain why we picked Friday for summary",
        "remind us in 10 minutes",
        "what's next on the list",
    ):
        assert not SUMMARY_RE.search(phrase), phrase


def test_first_sentences() -> None:
    assert first_sentences("A. B? C! D.", 2) == "A. B?"
    assert first_sentences("No end", 3) == "No end"


def test_summary_is_published_snapshotted_and_written_next_to_the_session_log(tmp_path) -> None:
    clock = FakeClock()
    log = tmp_path / "sessions" / "20261210-1200.jsonl"
    app = App(SummaryLLM(clock), FakeTTS(clock), show=lambda line: None, log_path=log)
    got: list[dict] = []
    app.subscribe(got.append)
    app.step(Heard("alice", "We agreed to ship on Friday."))
    app.step(Heard("bob", "Red Water, add a task to book the venue."))
    app.step(Approve())
    app.step(SummaryRequested())
    summary = [m for m in got if m["type"] == "summary"]
    assert len(summary) == 1 and "book the venue" in summary[0]["markdown"]
    assert app.latest_snapshot["summary"] == summary[0]["markdown"]
    path = tmp_path / "sessions" / "20261210-1200-summary.md"
    assert path.read_text() == summary[0]["markdown"]
    json.dumps(app.latest_snapshot)  # stays serialisable for the web page


def test_end_of_session_file_exists_even_without_asking(tmp_path) -> None:
    clock = FakeClock()
    log = tmp_path / "s.jsonl"
    app = App(SummaryLLM(clock), FakeTTS(clock), show=lambda line: None, log_path=log)
    app.step(Heard("bob", "Red Water, add a task to book the venue."))
    path = app.write_summary()
    text = path.read_text()
    assert "Create task 'book the venue' (waiting for approval)" in text
    assert "Nothing to summarise yet." in text  # no model summary was asked for: none invented


def test_commands() -> None:
    assert isinstance(parse_command("/m"), SummaryRequested)
    assert isinstance(command_to_event({"cmd": "summary"}), SummaryRequested)


def test_a_task_about_a_summary_is_a_task_not_a_summary() -> None:
    a, llm, tts, _ = make()
    a.handle(Heard("bob", "Red Water, add a task for Bob to send the meeting summary."))
    assert [x.status for x in a.actions.values()] == ["pending"]
    assert a.summaries == [] and "Shall I go ahead?" in tts.spoken[-1]


def test_button_then_spoken_summarise_gives_the_summary() -> None:
    from redwater.core import ButtonPressed

    a, llm, tts, _ = make()
    a.handle(Heard("alice", "We agreed on Friday."))
    a.handle(ButtonPressed())
    a.handle(Heard("alice", "summarise please"))
    assert a.summaries and a.summaries[-1].lines_heard == 1  # the request itself not counted
    assert tts.spoken[-1].startswith("We decided to ship on Friday.")


def test_summary_prompt_keeps_the_people_in_the_third_person() -> None:
    from redwater.core import SUMMARY_REQUEST

    assert "never 'I' or 'Red Water'" in SUMMARY_REQUEST and "no action" in SUMMARY_REQUEST
