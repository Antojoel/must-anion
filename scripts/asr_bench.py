#!/usr/bin/env python3
"""`make asr`: rank speech-to-text candidates on saved voice clips.

    uv run python scripts/asr_bench.py [--clips private/stt-clips] [--candidates ...]

Clips come from `scripts/listen.py --save private/stt-clips` (never committed);
optional `expected.txt` holds one reference line per clip. Writes reports/asr-latest.{md,json}.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from redwater.asr_bench import DEFAULT_CANDIDATES, benchmark

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    default_clips = os.environ.get("REDWATER_ASR_CLIPS", str(ROOT / "private" / "stt-clips"))
    parser.add_argument("--clips", default=default_clips)
    parser.add_argument("--candidates", nargs="+", default=DEFAULT_CANDIDATES)
    args = parser.parse_args()
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    folder = Path(args.clips)
    if not list(folder.glob("utt-*.wav")):
        print(f"No clips in {folder}. Record some: uv run python scripts/listen.py --save {folder}")
        return 0
    results = benchmark(folder, args.candidates, ROOT / "reports")
    print((ROOT / "reports" / "asr-latest.md").read_text().split("## Transcripts")[0])
    best = next((r for r in results if r.ok), None)
    if best:
        print(f"Best: {best.spec}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
