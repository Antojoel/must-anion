#!/usr/bin/env python3
"""Speak text on this machine's speaker, for a manual check of the voice and of stop().

Usage: uv run python scripts/say.py "text" [--stop-after SECONDS]
Ctrl-C also stops. The voice is downloaded to models/ on first use.
"""

from __future__ import annotations

import argparse
import sys
import threading

from dotenv import load_dotenv

from redwater.tts_piper import PiperTTS, split_sentences


def main() -> int:
    parser = argparse.ArgumentParser(description="Speak text with Red Water's voice.")
    parser.add_argument("text")
    parser.add_argument("--stop-after", type=float, help="call stop() after this many seconds")
    args = parser.parse_args()
    if not split_sentences(args.text):
        parser.error("nothing to say")  # on_finished would never fire
    load_dotenv()

    done = threading.Event()
    tts = PiperTTS(on_finished=done.set)
    tts.speak(args.text)
    try:
        # With --stop-after the timer includes loading (and first-time download) of the voice.
        done.wait(args.stop_after)
    except KeyboardInterrupt:
        pass
    if tts.speaking:
        tts.stop()
        print(f"Stopped in {tts.last_stop_latency_ms:.0f} ms")
    tts.wait_idle(2)
    if tts.last_error is not None:
        print(f"Could not speak: {tts.last_error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
