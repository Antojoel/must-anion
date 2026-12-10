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

    voices = None
    if args.mute:
        tts = TextOnlyTTS()
    else:
        from redwater.tts_piper import PiperTTS
        from redwater.voices import VoiceManager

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
        segmenter = Segmenter(SileroVAD(), stt, app.submit, background_stt=True)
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

        web = WebUI(app, port=args.port)
        web.start()
        if not args.no_browser:
            import webbrowser

            webbrowser.open(web.url)
    if mic is not None:
        mic.start()
    mode = "typing only" if args.text else "listening (use headphones)"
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


class _NoVoiceYet:
    """Placeholder until the VoiceManager picks a voice (before anything can be said)."""

    sample_rate = 16_000

    def synthesize(self, sentence: str):
        raise RuntimeError("no voice selected yet")


if __name__ == "__main__":
    raise SystemExit(main())
