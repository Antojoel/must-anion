"""`make run` / `uv run python -m redwater`: Red Water live in a meeting.

uv run python -m redwater              # mic + voice + Gemini (use headphones)
uv run python -m redwater --text       # no mic: type the meeting lines (demo fallback)
uv run python -m redwater --mute       # no voice: replies only on screen
uv run python -m redwater --offline    # scripted model instead of Gemini (no network)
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


def build_llm(offline: bool):
    if not offline and os.getenv("GEMINI_API_KEY"):
        from redwater.gemini_llm import GeminiLLM

        llm = GeminiLLM.from_env()
        return llm, f"Gemini {llm.fast_model}"
    from redwater.fakes import FakeClock, FakeLLM

    why = "--offline" if offline else "no GEMINI_API_KEY in .env"
    return FakeLLM(FakeClock(), latency_ms=0), f"scripted offline model ({why})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="redwater", description="Red Water meeting assistant")
    parser.add_argument("--text", action="store_true", help="no microphone: type the meeting")
    parser.add_argument("--mute", action="store_true", help="no voice output: text only")
    parser.add_argument("--offline", action="store_true", help="scripted model, no network")
    parser.add_argument("--no-web", action="store_true", help="no web page (terminal only)")
    parser.add_argument("--port", type=int, default=8765, help="web page port (default 8765)")
    parser.add_argument("--no-browser", action="store_true", help="don't open the web page")
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass

    print(f"Red Water {__version__}", flush=True)
    llm, llm_name = build_llm(args.offline)

    if args.mute:
        tts = TextOnlyTTS()
    else:
        from redwater.tts_piper import PiperTTS

        tts = PiperTTS()
    log_path = session_log_path(ROOT)
    app = App(llm, tts, log_path=log_path)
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

    if not args.mute:
        print("Loading voice ...", flush=True)
        tts.synthesiser.synthesize("Ready.")  # load the voice before the meeting starts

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
    print(f"Model: {llm_name} · Mic: {mode} · Voice: {'off' if args.mute else 'on'}")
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
        print(f"Log: {log_path.relative_to(ROOT)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
