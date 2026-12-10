#!/usr/bin/env python3
"""Manual check for P1: print speech events from the Mac's microphone. Ctrl-C to stop.

uv run python scripts/listen.py            # uses REDWATER_STT_MODEL (default: small.en)
uv run python scripts/listen.py --seconds 20
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from redwater.audio_in import (
    Microphone,
    RecordingTranscriber,
    Segmenter,
    SileroVAD,
    WhisperTranscriber,
)
from redwater.core import Heard, SpeechStarted, strip_wake


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--seconds", type=float, default=0, help="stop after N seconds (0 = Ctrl-C)"
    )
    parser.add_argument("--save", help="folder to save each utterance as WAV (for comparisons)")
    args = parser.parse_args()

    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    transcriber = WhisperTranscriber()
    print(
        f"Loading speech model '{transcriber.model_size}' on {transcriber.device} ...", flush=True
    )
    transcriber.load()
    live_log = Path(__file__).resolve().parents[1] / "reports" / "asr-live.jsonl"
    live_log.parent.mkdir(exist_ok=True)
    t0 = time.perf_counter()

    def emit(event) -> None:
        stamp = f"{time.perf_counter() - t0:6.1f}s"
        if isinstance(event, SpeechStarted):
            print(f"{stamp}  🟢 speech started", flush=True)
        elif isinstance(event, Heard):
            stt = f"{segmenter.stt_ms[-1]:.0f} ms" if segmenter.stt_ms else "?"
            called = strip_wake(event.text) is not None
            tag = "📣 CALLED" if called else "📝 heard "
            print(f"{stamp}  {tag}: {event.text}   (speech-to-text {stt})", flush=True)
            record = {
                "at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "asr": transcriber.name,
                "stt_ms": round(segmenter.stt_ms[-1]) if segmenter.stt_ms else None,
                "called": called,
                "text": event.text,
            }
            with live_log.open("a") as f:
                f.write(json.dumps(record) + "\n")

    stt = RecordingTranscriber(transcriber, args.save) if args.save else transcriber
    segmenter = Segmenter(SileroVAD(), stt, emit)
    mic = Microphone(segmenter)
    mic.start()
    print("Listening — speak now. Say 'Red Water, ...' to see a call. Ctrl-C to stop.", flush=True)
    try:
        if args.seconds:
            time.sleep(args.seconds)
        else:
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        mic.stop()
    if segmenter.stt_ms:
        avg = sum(segmenter.stt_ms) / len(segmenter.stt_ms)
        print(f"\n{len(segmenter.stt_ms)} utterances, average speech-to-text {avg:.0f} ms")


if __name__ == "__main__":
    main()
