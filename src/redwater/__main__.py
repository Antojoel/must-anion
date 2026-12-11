"""`make run` / `uv run python -m redwater`: Red Water live in a meeting.

uv run python -m redwater              # mic + voice + model (use headphones)
uv run python -m redwater --text       # no mic: type the meeting lines (demo fallback)
uv run python -m redwater --mute       # no voice: replies only on screen
uv run python -m redwater --offline    # scripted model, no network
uv run python -m redwater --model qwen3.5:4b    # another local (Ollama) model
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from redwater import __version__
from redwater.app import HELP, App, TextOnlyTTS, parse_command, session_log_path
from redwater.core import PlaybackFinished

ROOT = Path(__file__).resolve().parents[2]


def build_llm(offline: bool, model: str | None = None):
    """The model for this meeting and its name: local first, Gemini as fallback (ADR 0013)."""
    from redwater.fakes import FakeClock, FakeLLM

    def scripted(why: str):
        return FakeLLM(FakeClock(), latency_ms=0), f"scripted offline model ({why})"

    if offline:
        return scripted("--offline")

    from redwater.ollama_llm import OllamaLLM

    local = OllamaLLM.from_env(model)
    gemini = None
    if os.getenv("GEMINI_API_KEY"):
        from redwater.gemini_llm import GeminiLLM

        gemini = GeminiLLM.from_env()

    reason = local.unavailable_reason()
    if reason is not None:
        print(f"Local model not used: {reason}", flush=True)
        if gemini is None:
            return scripted("no local model and no GEMINI_API_KEY in .env")
        return gemini, f"Gemini {gemini.fast_model}"

    names = " + ".join(local.models)
    print(f"Loading local model {names} ...", flush=True)
    if not local.warm_up():
        print("Local model did not load; the first reply may be slow or fail.", flush=True)
    if gemini is None:
        return local, f"local {names} (no fallback: no GEMINI_API_KEY in .env)"
    from redwater.llm_common import FallbackLLM

    return FallbackLLM(local, gemini), f"local {names} (fallback: Gemini {gemini.fast_model})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="redwater", description="Red Water meeting assistant")
    parser.add_argument("--text", action="store_true", help="no microphone: type the meeting")
    parser.add_argument("--mute", action="store_true", help="no voice output: text only")
    parser.add_argument("--offline", action="store_true", help="scripted model, no network")
    parser.add_argument("--model", help="local Ollama model (default: REDWATER_LOCAL_MODEL)")
    parser.add_argument("--no-web", action="store_true", help="no web page (terminal only)")
    parser.add_argument("--port", type=int, default=8765, help="web page port (default 8765)")
    parser.add_argument("--no-browser", action="store_true", help="don't open the web page")
    parser.add_argument("--mic", help="input device (part of its name); default: the system's")
    parser.add_argument("--speaker", help="output device (part of its name); default: the system's")
    parser.add_argument(
        "--speaker-mode",
        choices=("auto", "on", "off"),
        help="echo guard for playing through loudspeakers (default auto: on for laptop speakers)",
    )
    parser.add_argument(
        "--voice",
        choices=["kokoro", "piper"],
        help="voice engine (default REDWATER_TTS_ENGINE or kokoro); switchable in the web page",
    )
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass

    print(f"Red Water {__version__}", flush=True)
    llm, llm_name = build_llm(args.offline, args.model)
    speaker_mode = False
    if not args.text and not args.mute:
        speaker_mode = pick_devices(args.mic, args.speaker, args.speaker_mode)

    # Speaker mode through the browser (ADR 0018): the web page is the mic + speaker, so the
    # browser's echo canceller removes Red Water's own voice. Off with REDWATER_BROWSER_AUDIO=0
    # (then the P19 echo guard alone, on the Mac's mic and speaker).
    page_audio = None
    if speaker_mode and not args.no_web and os.getenv("REDWATER_BROWSER_AUDIO", "1") != "0":
        from redwater.browser_audio import BrowserAudio

        page_audio = BrowserAudio()

    voices = None
    if args.mute:
        tts = TextOnlyTTS()
    else:
        from redwater.tts_piper import PiperTTS
        from redwater.voices import VoiceManager

        if page_audio is not None:
            from redwater.tts_piper import SoundDeviceSink

            link = page_audio

            def sink_factory(rate: int):
                # The page plays it when it is connected; else the Mac's speaker, so a reply
                # is never lost before someone clicks "Use this page as mic + speaker".
                return link.sink(rate) if link.connected else SoundDeviceSink(rate)

            tts = PiperTTS(synthesiser=_NoVoiceYet(), sink_factory=sink_factory)
        else:
            tts = PiperTTS(synthesiser=_NoVoiceYet())
        voices = VoiceManager(tts.set_synthesiser)
    log_path = session_log_path(ROOT)
    app = App(llm, tts, log_path=log_path)
    app.voices = voices
    if not args.mute:
        tts.on_finished = lambda: app.submit(PlaybackFinished())

    mic = None
    if not args.text:
        from redwater.audio_in import Microphone, Segmenter, SileroVAD, WhisperTranscriber

        stt = WhisperTranscriber()
        print(f"Loading speech-to-text '{stt.model_size}' on {stt.device} ...", flush=True)
        stt.load()
        gate = None
        if speaker_mode and not args.mute:
            from redwater.echo import EchoGuard, ratio_from_env

            guard = EchoGuard(ratio=ratio_from_env())
            app.enable_speaker_mode(guard)
            tts.on_block = guard.note_playback
            # With the page as mic, the browser has already removed the echo: the loudness gate
            # would compare a cleaned mic with the raw playback and block real people (live
            # test 2026-12-11). Only the own-voice transcript filter stays as a second layer.
            gate = None if page_audio is not None else guard.allows
        segmenter = Segmenter(SileroVAD(), stt, app.submit, background_stt=True, gate=gate)
        if page_audio is not None:
            from redwater.browser_audio import BrowserMic

            mic = BrowserMic(page_audio, segmenter)
        else:
            mic = Microphone(segmenter)

    if voices is not None:
        engine = args.voice or os.getenv("REDWATER_TTS_ENGINE") or "kokoro"
        print(f"Loading voice ({engine}) ...", flush=True)
        try:
            voices.select(engine, None)
        except Exception as err:  # e.g. Kokoro files missing offline: fall back to Piper
            print(f"Voice {engine} unavailable ({err}); using piper", flush=True)
            voices.select("piper", None)
        tts.synthesiser.synthesize("Ready.")  # warm up: the first reply is not slower
        app.latest_snapshot = app.snapshot()

    app.start()
    web = None
    if not args.no_web:
        from redwater.web import WebUI

        web = WebUI(app, port=args.port, audio=page_audio)
        web.start()
        if not args.no_browser:
            import webbrowser

            webbrowser.open(web.url)
    if mic is not None:
        mic.start()
    if args.text:
        mode = "typing only"
    elif page_audio is not None:
        mode = (
            "speaker mode · the web page is the mic + speaker: click 🎙 in the page "
            "(until then: Mac speaker, no mic — only the Stop button / key S interrupt)"
        )
    elif speaker_mode:
        mode = "listening · speaker mode (echo guard on)"
    else:
        mode = "listening (headphones)"
    voice_name = f"{voices.engine} {voices.voice}" if voices is not None else "off"
    print(f"Model: {llm_name} · Mic: {mode} · Voice: {voice_name}")
    print(HELP)
    print(f"Session log: {log_path.relative_to(ROOT)}", flush=True)
    if web is not None:
        print(f"Web page: {web.url}  (open it in a browser)", flush=True)
    print(flush=True)

    try:
        for line in sys.stdin:
            command = parse_command(line)
            if command is None:
                continue
            if command == "quit":
                break
            if command == "status":
                for status_line in app.status_lines():
                    print(status_line, flush=True)
            elif command == "help":
                print(HELP, flush=True)
            else:
                app.submit(command)
    except KeyboardInterrupt:
        pass
    finally:
        if mic is not None:
            mic.stop()
        if web is not None:
            web.stop()
        app.close()
        tts.stop()
        print("\n— Session summary —")
        for status_line in app.status_lines():
            print(status_line)
        summary_path = app.write_summary()  # decisions (if asked for) + the action items
        print(f"Log: {log_path.relative_to(ROOT)}", flush=True)
        if summary_path is not None:
            print(f"Meeting summary: {summary_path.relative_to(ROOT)}", flush=True)
    return 0


def pick_devices(mic: str | None, speaker: str | None, setting: str | None) -> bool:
    """Choose the mic and speaker (by name, else the system defaults), print them, and say
    whether speaker mode is on. The device list is read once here: plug headphones in first."""
    import sounddevice as sd

    from redwater.echo import speaker_mode_for

    def find(name: str | None, kind: str) -> int | None:
        if not name:
            return None
        hits = [
            i
            for i, d in enumerate(sd.query_devices())
            if name.lower() in d["name"].lower() and d[f"max_{kind}_channels"] > 0
        ]
        if not hits:
            raise SystemExit(f"No {kind} device matching '{name}'. Devices:\n{sd.query_devices()}")
        if len(hits) > 1:
            names = ", ".join(sd.query_devices(i)["name"] for i in hits)
            print(f"'{name}' matches several {kind} devices ({names}); using the first", flush=True)
        return hits[0]

    sd.default.device = (find(mic, "input"), find(speaker, "output"))
    try:
        out_name = sd.query_devices(kind="output")["name"]
        in_name = sd.query_devices(kind="input")["name"]
    except sd.PortAudioError as err:  # e.g. a headless Pi, or a Bluetooth device just gone
        raise SystemExit(
            f"No default audio device ({err}). Pick one with --mic / --speaker. Devices:\n"
            f"{sd.query_devices()}"
        ) from err
    on = speaker_mode_for(out_name, setting or os.getenv("REDWATER_SPEAKER_MODE") or "auto")
    print(
        f"Speaker: {out_name} · Mic: {in_name} · speaker mode: {'on' if on else 'off'}", flush=True
    )
    return on


class _NoVoiceYet:
    """Placeholder until the VoiceManager picks a voice (before anything can be said)."""

    sample_rate = 16_000

    def synthesize(self, sentence: str):
        raise RuntimeError("no voice selected yet")


if __name__ == "__main__":
    raise SystemExit(main())
