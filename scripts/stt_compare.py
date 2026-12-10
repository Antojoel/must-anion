#!/usr/bin/env python3
"""Compare speech-to-text settings on saved utterances (from `listen.py --save DIR`).

    uv run python scripts/stt_compare.py DIR [--models base base.en small.en]

If DIR/expected.txt exists (one line per utterance, in order), word error rate is reported.
"""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

from redwater.audio_in import WhisperTranscriber, load_wav
from redwater.core import strip_wake


def words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("redwater", "red water")).split()


def wer(ref: str, hyp: str) -> float:
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / max(1, len(r))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    parser.add_argument("--models", nargs="+", default=["base", "base.en", "small.en"])
    args = parser.parse_args()
    folder = Path(args.folder)
    clips = sorted(folder.glob("utt-*.wav"))
    expected_file = folder / "expected.txt"
    expected = expected_file.read_text().splitlines() if expected_file.exists() else []

    for model in args.models:
        for hot in ("", "Red Water"):
            tr = WhisperTranscriber(model, hotwords=hot)
            tr.load()
            times, errors, calls_ok, rows = [], [], 0, []
            for i, clip in enumerate(clips):
                start = time.perf_counter()
                text = tr.transcribe(load_wav(clip))
                times.append((time.perf_counter() - start) * 1000)
                ref = expected[i] if i < len(expected) else ""
                if ref:
                    errors.append(wer(ref, text))
                    calls_ok += (strip_wake(text) is not None) == (strip_wake(ref) is not None)
                rows.append(f"    {clip.name}: {text}")
            label = f"{model} {'+hotword' if hot else '         '}"
            stats = f"avg {sum(times) / len(times):.0f} ms"
            if errors:
                avg_wer = 100 * sum(errors) / len(errors)
                stats += f" | WER {avg_wer:.0f}% | calls right {calls_ok}/{len(errors)}"
            print(f"== {label} | {stats}")
            print("\n".join(rows))


if __name__ == "__main__":
    main()
