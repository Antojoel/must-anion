"""ASR benchmark: replay saved utterances through candidate engines and rank them.

Ranking: correct call detection first (Red Water must never miss or invent a call),
then word error rate, then latency.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from redwater.audio_in import Transcriber, WhisperTranscriber, load_wav
from redwater.core import strip_wake

DEFAULT_CANDIDATES = [
    "whisper:base:cpu",
    "whisper:base.en:cpu",
    "whisper:small.en:cpu",
    "whisper:small.en:mps",
    "whisper:small.en:mps+hot",
    "gemini:gemini-3.5-flash-lite",
]


def words(text: str) -> list[str]:
    text = text.lower().replace("redwater", "red water").replace("red-water", "red water")
    return re.sub(r"[^a-z0-9' ]", " ", text).split()


def wer(ref: str, hyp: str) -> float:
    """Word error rate (edit distance over reference words)."""
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / max(1, len(r))


def make_transcriber(spec: str) -> Transcriber:
    """'whisper:<size>:<device>[+hot]' or 'gemini:<model>'."""
    engine, _, rest = spec.partition(":")
    if engine == "whisper":
        hot = rest.endswith("+hot")
        size, _, device = rest.removesuffix("+hot").partition(":")
        return WhisperTranscriber(size, hotwords="Red Water" if hot else "", device=device or "cpu")
    if engine == "gemini":
        from redwater.asr_gemini import GeminiTranscriber

        return GeminiTranscriber(rest or None)
    raise ValueError(f"unknown ASR candidate: {spec!r}")


@dataclass
class CandidateResult:
    spec: str
    ok: bool
    error: str = ""
    avg_ms: float = 0.0
    wer_pct: float = 0.0
    calls_right: int = 0
    clips: int = 0
    transcripts: list[str] = field(default_factory=list)


def run_candidate(
    spec: str, clips: list[Path], expected: list[str], factory: Callable[[str], Transcriber]
) -> CandidateResult:
    result = CandidateResult(spec=spec, ok=True, clips=len(clips))
    try:
        tr = factory(spec)
        if hasattr(tr, "load"):
            tr.load()
        if clips:
            tr.transcribe(load_wav(clips[0]))  # warm-up, not timed
        times, errors = [], []
        for i, clip in enumerate(clips):
            start = time.perf_counter()
            text = tr.transcribe(load_wav(clip))
            times.append((time.perf_counter() - start) * 1000)
            result.transcripts.append(text)
            ref = expected[i] if i < len(expected) else ""
            if ref:
                errors.append(wer(ref, text))
                result.calls_right += (strip_wake(text) is not None) == (
                    strip_wake(ref) is not None
                )
        result.avg_ms = sum(times) / len(times) if times else 0.0
        result.wer_pct = 100 * sum(errors) / len(errors) if errors else 0.0
    except Exception as err:  # a missing key or backend must not stop the benchmark
        result.ok = False
        result.error = f"{type(err).__name__}: {err}"[:200]
    return result


def rank(results: list[CandidateResult]) -> list[CandidateResult]:
    ok = [r for r in results if r.ok]
    failed = [r for r in results if not r.ok]
    return sorted(ok, key=lambda r: (-r.calls_right, r.wer_pct, r.avg_ms)) + failed


def render(results: list[CandidateResult], clips: list[Path], expected: list[str]) -> str:
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    lines = [
        "# ASR benchmark",
        "",
        f"- **When:** {stamp} · **Clips:** {len(clips)} · **With reference text:** "
        f"{min(len(clips), len(expected))}",
        "- **Ranking:** calls detected correctly, then word error rate, then latency.",
        "",
        "| Rank | Candidate | Calls right | WER | Avg latency |",
        "|---|---|---|---|---|",
    ]
    for i, r in enumerate(results, 1):
        if r.ok:
            lines.append(
                f"| {i} | `{r.spec}` | {r.calls_right}/{min(r.clips, len(expected))} "
                f"| {r.wer_pct:.0f}% | {r.avg_ms:.0f} ms |"
            )
        else:
            lines.append(f"| – | `{r.spec}` | failed: {r.error} | | |")
    lines += ["", "## Transcripts", ""]
    for i, clip in enumerate(clips):
        ref = expected[i] if i < len(expected) else "(no reference)"
        lines.append(f"**{clip.name}** — reference: _{ref}_")
        for r in results:
            if r.ok and i < len(r.transcripts):
                lines.append(f"- `{r.spec}`: {r.transcripts[i]}")
        lines.append("")
    return "\n".join(lines)


def benchmark(
    folder: Path,
    candidates: list[str],
    report_dir: Path,
    factory: Callable[[str], Transcriber] = make_transcriber,
) -> list[CandidateResult]:
    clips = sorted(folder.glob("utt-*.wav"))
    expected_file = folder / "expected.txt"
    expected = expected_file.read_text().splitlines() if expected_file.exists() else []
    results = rank([run_candidate(c, clips, expected, factory) for c in candidates])
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "asr-latest.md").write_text(render(results, clips, expected))
    (report_dir / "asr-latest.json").write_text(
        json.dumps([asdict(r) for r in results], indent=2) + "\n"
    )
    return results
