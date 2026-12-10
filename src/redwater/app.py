"""The live app: microphone, keyboard and voice wired to the core through one event queue.

    mic --VAD--> SpeechStarted --+
    mic --STT--> Heard ----------+--> queue --> Assistant (core) --> TTS (voice) + console
    keyboard --> Heard / Approve / Reject / Undo / ButtonPressed --+
    TTS finished --> PlaybackFinished -----------------------------+

Every event goes through the queue and is handled on one thread, so the core stays
single-threaded. Two things happen at once on the input thread instead, because the core thread
may be waiting for the model: a human speech start stops the voice immediately (barge-in), and
it is counted (`speech_seq`), so a reply to an earlier utterance is dropped, not spoken over them.
"""

from __future__ import annotations

import bisect
import dataclasses
import itertools
import json
import queue
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from redwater.core import (
    Approve,
    Assistant,
    ButtonPressed,
    Event,
    Heard,
    MeetingSummary,
    PlaybackFinished,
    Reject,
    SpeechStarted,
    SummaryRequested,
    Undo,
    strip_wake,
)
from redwater.interfaces import LLM, TTS
from redwater.tools import MockTaskTool

HELP = """Commands (type and press Enter):
  any text      say it to the meeting as "you" (start with "Red Water, ..." to call it)
  /b            button: your next line is addressed to Red Water
  /a [id]       approve the latest pending action (or #id)
  /r [id]       reject it
  /u [id]       undo the latest done action (or #id)
  /s            status: actions and metrics
  /m            meeting summary (or say "Red Water, summarise the meeting")
  /x            stop Red Water talking now (Stop button, key S in the page)
  /q            quit (prints the session summary)"""


TICK_S = 0.5  # how often an idle core checks whether "listening" has expired


class SystemClock:
    def now_ms(self) -> float:
        return time.monotonic() * 1000


class ShowingTTS:
    """Shows every line Red Water says (console + UI), then hands it to the real voice."""

    def __init__(
        self,
        inner: TTS,
        show: Callable[[str], None],
        publish: Callable[[dict[str, Any]], None] = lambda message: None,
    ) -> None:
        self.inner = inner
        self.show = show
        self.publish = publish
        self.echo: Any = None  # speaker mode: remembers what was said (P19)

    @property
    def speaking(self) -> bool:
        return self.inner.speaking

    def speak(self, text: str) -> None:
        self.show(f"🔴 Red Water: {text}")
        self.publish({"type": "said", "text": text})
        if self.echo is not None:
            self.echo.note_said(text)
        self.inner.speak(text)
        self.publish({"type": "state", "state": "speaking" if self.inner.speaking else "idle"})

    def stop(self) -> None:
        if self.inner.speaking:
            self.show("   ⏹  (stopped: someone is talking)")
            self.inner.stop()
            self.publish({"type": "stopped"})
            self.publish({"type": "state", "state": "idle"})
        else:
            self.inner.stop()


class TextOnlyTTS:
    """No sound: used with --mute. Never 'speaking', so there is nothing to interrupt."""

    speaking = False

    def speak(self, text: str) -> None:
        pass

    def stop(self) -> None:
        pass


def parse_command(line: str, speaker: str = "you") -> Event | str | None:
    """A typed line -> an event, a control word ('quit', 'status', 'help'), or None."""
    line = line.strip()
    if not line:
        return None
    if not line.startswith("/"):
        return Heard(speaker, line)
    cmd, _, arg = line[1:].partition(" ")
    action_id = int(arg.strip().lstrip("#")) if arg.strip().lstrip("#").isdigit() else None
    match cmd.lower():
        case "a" | "approve":
            return Approve(action_id)
        case "r" | "reject":
            return Reject(action_id)
        case "u" | "undo":
            return Undo(action_id)
        case "x" | "stop":  # stop talking now: the same path as a person talking over it
            return SpeechStarted("stop button")
        case "b" | "button":
            return ButtonPressed()
        case "q" | "quit" | "exit":
            return "quit"
        case "s" | "status":
            return "status"
        case "m" | "summary":
            return SummaryRequested()
        case _:
            return "help"


class App:
    def __init__(
        self,
        llm: LLM,
        tts: TTS,
        *,
        show: Callable[[str], None] = print,
        log_path: Path | None = None,
    ) -> None:
        self.tool = MockTaskTool()
        self._print_lock = threading.Lock()
        self._show_raw = show
        self._listeners: list[Callable[[dict[str, Any]], None]] = []
        self.llm = llm
        self.tts = ShowingTTS(tts, self.show, self.publish)
        self._speech_starts = itertools.count(1)
        self.speech_seq = 0
        self._start_times: list[float] = []  # monotonic time of each human speech start
        self._input_lock = threading.Lock()
        self.assistant = Assistant(
            llm,
            self.tts,
            {self.tool.name: self.tool},
            SystemClock(),
            speech_seq=lambda: self.speech_seq,
        )
        self.events: queue.Queue[Event | None] = queue.Queue()
        self.log_path = log_path
        self.started = time.monotonic()
        self._statuses: dict[int, str] = {}
        self._listening = False  # the "listening for you" indicator is on
        self._thread: threading.Thread | None = None
        self.voices: Any = None  # a VoiceManager when the voice can be switched (P17)
        self.echo: Any = None  # an EchoGuard in speaker mode (P19); see enable_speaker_mode
        self._echo_starts: deque[tuple[float, bool]] = deque(maxlen=50)
        self._voice_request = 0
        # Rebuilt by the core thread after every event; other threads read only this copy.
        self.latest_snapshot: dict[str, Any] = self.snapshot()

    # ---- live updates for the web UI (any thread) ----

    def subscribe(self, listener: Callable[[dict[str, Any]], None]) -> None:
        self._listeners.append(listener)

    def publish(self, message: dict[str, Any]) -> None:
        message = {"t": round(time.monotonic() - self.started, 2), **message}
        for listener in list(self._listeners):
            try:
                listener(message)
            except Exception:  # a broken browser connection must not hurt the meeting
                pass

    def snapshot(self) -> dict[str, Any]:
        """Actions and metrics now. Call on the core thread; others use `latest_snapshot`."""
        m = self.assistant.metrics
        ordered = sorted(m.response_ms)
        llm_calls = list(getattr(self.llm, "calls", []))
        ok = sum(1 for c in llm_calls if getattr(c, "ok", True))
        return {
            "type": "snapshot",
            "actions": [
                {"id": a.id, "status": a.status, "summary": a.proposal.summary}
                for a in self.assistant.actions.values()
            ],
            "tasks": list(self.tool.tasks.values()),
            "metrics": {
                "replies": len(ordered),
                "p50_ms": round(ordered[len(ordered) // 2]) if ordered else None,
                "max_ms": round(ordered[-1]) if ordered else None,
                "interruptions": m.interruptions,
                "last_stop_ms": _round(getattr(self.tts.inner, "last_stop_latency_ms", None)),
                "dropped": m.dropped_replies,
                "llm_calls": len(llm_calls),
                "llm_ok": ok,
            },
            "speaking": self.tts.speaking,
            "voice": self.voices.options() if self.voices is not None else None,
            "summary": (
                self.assistant.summaries[-1].markdown() if self.assistant.summaries else None
            ),
        }

    # ---- voice switching (P17): any thread ----

    PREVIEW = "Hi, I'm Red Water. I only speak when you call me."

    def set_voice(self, engine: str, voice: str | None = None, preview: bool = False) -> bool:
        """Switch voice in the background (loading can take a moment). False if invalid."""
        if self.voices is None or not self.voices.valid(engine, voice):
            return False
        with self._input_lock:
            self._voice_request += 1
            request = self._voice_request  # only the newest request may take effect (review P17)

        def work() -> None:
            self.publish({"type": "notice", "text": f"Loading voice {engine} {voice or ''}…"})
            try:
                synth, chosen = self.voices.prepare(engine, voice)
            except Exception as err:
                self.publish({"type": "notice", "text": f"Voice failed: {err}"})
                return
            with self._input_lock:
                if request != self._voice_request:
                    return  # a newer switch was asked for meanwhile: it wins
                self.voices.activate(synth, engine, chosen)
            self.show(f"🔊 voice: {engine} {chosen}")
            self.events.put(_Call(self._after_voice_change, preview, request))

        threading.Thread(target=work, name="redwater-voice", daemon=True).start()
        return True

    def _after_voice_change(self, preview: bool, request: int) -> None:
        self.latest_snapshot = self.snapshot()
        self.publish({"type": "voice", **self.voices.options()})
        # Preview only for the newest request, only on a button press (invariant 1), and never
        # over a reply that is still playing (that would cut it off).
        if preview and request == self._voice_request and not self.tts.speaking:
            self.tts.speak(self.PREVIEW)

    # ---- input side: any thread ----

    def _started_while_playing(self, ended_at: float) -> bool:
        """Did the utterance that ended at `ended_at` start while Red Water was playing?"""
        starts = [playing for t, playing in self._echo_starts if t <= ended_at]
        return starts[-1] if starts else False

    def enable_speaker_mode(self, guard: Any) -> None:
        """No headphones: the echo guard learns what Red Water says and plays (P19)."""
        self.echo = guard
        self.tts.echo = guard

    def submit(self, event: Event) -> None:
        """Called from any thread (mic, speech-to-text, keyboard, voice)."""
        if (
            isinstance(event, Heard)
            and event.ended_at is not None  # spoken, not typed
            and self.echo is not None
            # Only utterances that STARTED while Red Water played can be its echo; those are
            # filtered even if they look like a call or a "go ahead": an echoed "Shall I go
            # ahead?" must never approve its own proposal (review P19 round 3, B). A person's
            # answer starts after playback and is never filtered.
            and self.echo.is_own_voice(event.text, self._started_while_playing(event.ended_at))
        ):
            self.show(f"   🔇 ignored my own voice: {event.text}")
            self.publish({"type": "notice", "text": f"Ignored my own voice: “{event.text}”"})
            return
        if isinstance(event, SpeechStarted):
            if self.echo is not None:
                self._echo_starts.append((time.monotonic(), self.echo.playing()))
            with self._input_lock:
                self.speech_seq = next(self._speech_starts)  # counted now, not when dequeued
                self._start_times.append(time.monotonic())
                # Barge-in happens here, on the input thread: the core thread may be busy
                # waiting for the model, and the voice must not wait for it (review P2 #1).
                if self.tts.speaking:
                    before = getattr(self.tts.inner, "last_stop_latency_ms", None)
                    self.tts.stop()
                    self.assistant.metrics.interruptions += 1
                    after = getattr(self.tts.inner, "last_stop_latency_ms", None)
                    if after is not before:  # a new measurement, not an earlier stop's
                        event = dataclasses.replace(event, stop_ms=_round(after))
            self.publish({"type": "speech"})
        elif isinstance(event, Heard) and event.speech_seq is None:
            with self._input_lock:
                if event.ended_at is None:  # typed: now
                    seq = self.speech_seq
                else:  # spoken: speech starts up to the moment the utterance ended
                    seq = bisect.bisect_right(self._start_times, event.ended_at)
            event = dataclasses.replace(event, speech_seq=seq)
        self.events.put(event)

    # ---- the one thread that runs the core ----

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="redwater-core", daemon=True)
        self._thread.start()

    def close(self, timeout: float = 30) -> None:
        self.events.put(None)
        if self._thread is not None:
            self._thread.join(timeout)

    def _loop(self) -> None:
        while True:
            try:
                event = self.events.get(timeout=TICK_S)
            except queue.Empty:
                self.tick()
                continue
            if event is None:
                return
            if isinstance(event, _Call):
                event.run()
            else:
                self.step(event)

    def drain(self) -> None:
        """Handle everything queued, on the calling thread (tests)."""
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                return
            if isinstance(event, _Call):
                event.run()
            elif event is not None:
                self.step(event)

    def tick(self) -> None:
        """Core thread: turn the "listening" indicator off once a bare-name call has expired."""
        if self._listening and not self.assistant.button_armed:
            self._listening = False
            self.show("🔘 stopped listening: call me again")
            self.publish({"type": "disarmed"})

    def step(self, event: Event) -> None:
        calls_before = len(getattr(self.llm, "calls", []))
        if isinstance(event, Heard):
            self.show(f"💬 {event.speaker}: {event.text}")
            called = strip_wake(event.text) is not None or self.assistant.button_armed
            self.publish(
                {"type": "heard", "speaker": event.speaker, "text": event.text, "called": called}
            )
            self._listening = False  # the page clears it on every heard line
            if called and strip_wake(event.text) != "":  # just the name: nothing to think about
                self.publish({"type": "state", "state": "thinking"})
        elif isinstance(event, ButtonPressed):
            self.show("🔘 button: next line goes to Red Water")
            self._listening = True
            self.publish({"type": "button"})
        elif isinstance(event, PlaybackFinished):
            self.publish({"type": "state", "state": "idle"})
        elif isinstance(event, SummaryRequested):
            self.show("📝 summary requested")
            self.publish({"type": "state", "state": "thinking"})
        summaries = len(self.assistant.summaries)
        dropped = self.assistant.metrics.dropped_replies
        try:
            self.assistant.handle(event)
        except Exception as err:  # never end the meeting on one bad event
            self.show(f"⚠️  error handling {type(event).__name__}: {err}")
            self.publish({"type": "notice", "text": f"Error: {err}"})
        if isinstance(event, Heard) and self.assistant.button_armed:  # just the name was said
            self.show("🔘 listening: next line goes to Red Water")
            self._listening = True
            self.publish({"type": "button"})
        self.tick()
        if self.assistant.metrics.dropped_replies > dropped:
            self.show("   🤐 (reply dropped: someone started talking while I was thinking)")
            self.publish({"type": "notice", "text": "Reply dropped: someone started talking"})
        if len(self.assistant.summaries) > summaries:
            self._publish_summary(self.assistant.summaries[-1])
        changed = self._show_action_changes()
        if isinstance(event, Approve | Reject) and not changed:
            self.show("   (nothing pending to approve or reject)")
            self.publish({"type": "notice", "text": "Nothing pending to approve or reject"})
        elif isinstance(event, Undo) and not changed:
            self.show("   (nothing to undo)")
            self.publish({"type": "notice", "text": "Nothing to undo"})
        calls = getattr(self.llm, "calls", [])
        if len(calls) > calls_before:
            c = calls[-1]
            self.publish(
                {
                    "type": "model",
                    "persona": getattr(c, "persona", None),
                    "model": getattr(c, "model", None),
                    "latency_ms": _round(getattr(c, "latency_ms", None)),
                    "ok": getattr(c, "ok", True),
                }
            )
        if not self.tts.speaking:
            self.publish({"type": "state", "state": "idle"})
        self.latest_snapshot = self.snapshot()
        self.publish({**self.latest_snapshot, "type": "metrics"})
        self._log(event)

    # ---- output ----

    def show(self, line: str) -> None:
        stamp = f"{time.monotonic() - self.started:7.1f}s"
        with self._print_lock:
            self._show_raw(f"{stamp}  {line}")

    def _show_action_changes(self) -> bool:
        changed = False
        for action in self.assistant.actions.values():
            if self._statuses.get(action.id) == action.status:
                continue
            self._statuses[action.id] = action.status
            changed = True
            icon = {"pending": "❓", "executed": "✅", "rejected": "✖️ ", "undone": "↩️ "}
            hint = "   → /a approve · /r reject" if action.status == "pending" else ""
            if action.status == "executed":
                hint = "   → /u undo"
            self.show(
                f"{icon.get(action.status, '•')} action #{action.id} {action.status}: "
                f"{action.proposal.summary}{hint}"
            )
            self.publish(
                {
                    "type": "action",
                    "id": action.id,
                    "status": action.status,
                    "summary": action.proposal.summary,
                }
            )
        return changed

    def status_lines(self) -> list[str]:
        m = self.assistant.metrics
        lines = [f"Tasks (mock tool): {list(self.tool.tasks.values()) or 'none'}"]
        for a in self.assistant.actions.values():
            lines.append(f"  #{a.id} {a.status}: {a.proposal.summary}")
        if m.response_ms:
            ordered = sorted(m.response_ms)
            p50 = ordered[len(ordered) // 2]
            lines.append(
                f"Response time (heard → starts speaking): p50 {p50:.0f} ms, "
                f"max {ordered[-1]:.0f} ms over {len(ordered)} replies"
            )
        stop = getattr(self.tts.inner, "last_stop_latency_ms", None)
        stop_text = f", last stop {stop:.0f} ms" if stop is not None else ""
        lines.append(
            f"Interruptions: {m.interruptions}{stop_text} · dropped late replies: "
            f"{m.dropped_replies}"
        )
        return lines

    def _publish_summary(self, summary: MeetingSummary) -> None:
        markdown = summary.markdown()
        self.publish({"type": "summary", "markdown": markdown, "spoken": summary.spoken})
        self.write_summary(summary)

    def summary_path(self) -> Path | None:
        if self.log_path is None:
            return None
        return self.log_path.with_name(self.log_path.stem + "-summary.md")

    def write_summary(self, summary: MeetingSummary | None = None) -> Path | None:
        """Write the latest summary (or the action log, if none was asked for) next to the
        session log: reports/sessions/<id>-summary.md."""
        path = self.summary_path()
        if path is None:
            return None
        if summary is None:
            latest = self.assistant.summaries[-1] if self.assistant.summaries else None
            summary = self.assistant.summary(latest.overview if latest else "")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(summary.markdown(), encoding="utf-8")
        return path

    def _log(self, event: Event) -> None:
        if self.log_path is None:
            return
        record: dict[str, Any] = {
            "t_s": round(time.monotonic() - self.started, 3),
            "event": type(event).__name__,
        }
        if is_dataclass(event):
            record.update(asdict(event))
        m = self.assistant.metrics
        record["response_ms"] = round(m.response_ms[-1]) if m.response_ms else None
        record["replies"] = len(m.response_ms)  # tells a new response_ms from a repeated one
        record["interruptions"] = m.interruptions
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a") as f:
            f.write(json.dumps(record) + "\n")


class _Call:
    """Work queued for the core thread that is not a meeting event (e.g. a voice preview)."""

    def __init__(self, fn: Callable[..., None], *args: Any) -> None:
        self.fn, self.args = fn, args

    def run(self) -> None:
        try:
            self.fn(*self.args)
        except Exception:  # never end the meeting on a UI action, but say what went wrong
            import logging

            logging.getLogger(__name__).exception("core-thread task failed")


def _round(value: float | None) -> int | None:
    return None if value is None else round(value)


def session_log_path(root: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return root / "reports" / "sessions" / f"{stamp}.jsonl"


def make_playback_finished(app: App) -> Callable[[], None]:
    return lambda: app.submit(PlaybackFinished())
