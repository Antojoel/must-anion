"""Tests for the ASR benchmark and engine selection (task P1)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from redwater import asr_bench
from redwater.audio_in import WhisperTranscriber, default_device, save_wav


class Scripted:
    def __init__(self, outputs: list[str], fail: bool = False) -> None:
        self.outputs = outputs
        self.fail = fail
        self.calls = 0

    def transcribe(self, audio: np.ndarray) -> str:
        if self.fail:
            raise RuntimeError("no key")
        text = self.outputs[max(0, self.calls - 1) % len(self.outputs)]  # call 0 = warm-up
        self.calls += 1
        return text


def make_clips(folder: Path, n: int, expected: list[str]) -> None:
    folder.mkdir(parents=True)
    for i in range(1, n + 1):
        save_wav(folder / f"utt-{i:02d}.wav", np.zeros(8000, dtype=np.float32))
    (folder / "expected.txt").write_text("\n".join(expected) + "\n")


@pytest.mark.parametrize(
    "ref, hyp, expected",
    [
        ("red water what is next", "red water what is next", 0.0),
        ("Red Water, what is next?", "Redwater what is next", 0.0),
        ("a b c d", "a x c", 0.5),
        ("a b", "", 1.0),
    ],
)
def test_wer(ref: str, hyp: str, expected: float) -> None:
    assert asr_bench.wer(ref, hyp) == pytest.approx(expected)


def test_ranking_puts_call_detection_first_and_failures_last(tmp_path: Path) -> None:
    expected = ["Red Water, what is on the agenda?", "I think the budget is fine."]
    make_clips(tmp_path / "clips", 2, expected)
    engines = {
        "perfect-but-slow": Scripted(expected),
        "misses-the-call": Scripted(["Here at water, what is on the agenda?", expected[1]]),
        "broken": Scripted([], fail=True),
    }
    results = asr_bench.benchmark(
        tmp_path / "clips", list(engines), tmp_path / "reports", factory=engines.__getitem__
    )
    assert [r.spec for r in results] == ["perfect-but-slow", "misses-the-call", "broken"]
    assert results[0].calls_right == 2 and results[0].wer_pct == 0
    assert results[1].calls_right == 1
    assert not results[2].ok and "no key" in results[2].error

    md = (tmp_path / "reports" / "asr-latest.md").read_text()
    assert "| 1 | `perfect-but-slow` | 2/2 | 0% |" in md
    assert "failed: RuntimeError: no key" in md
    assert "Here at water" in md  # transcripts are listed for inspection
    data = json.loads((tmp_path / "reports" / "asr-latest.json").read_text())
    assert data[0]["spec"] == "perfect-but-slow"


@pytest.mark.parametrize(
    "spec, size, device, hot",
    [
        ("whisper:small.en:mps", "small.en", "mps", ""),
        ("whisper:base:cpu+hot", "base", "cpu", "Red Water"),
        ("whisper:base.en", "base.en", "cpu", ""),
    ],
)
def test_candidate_specs(spec: str, size: str, device: str, hot: str) -> None:
    tr = asr_bench.make_transcriber(spec)
    assert isinstance(tr, WhisperTranscriber)
    assert (tr.model_size, tr.device, tr.hotwords) == (size, device, hot)


def test_unknown_candidate_is_an_error() -> None:
    with pytest.raises(ValueError):
        asr_bench.make_transcriber("vosk:tiny")


def test_gemini_candidate_uses_the_client(monkeypatch) -> None:
    from redwater.asr_gemini import GeminiTranscriber

    class FakeModels:
        def generate_content(self, model, contents):
            self.model = model
            self.mime = contents[0].inline_data.mime_type
            return type("R", (), {"text": " Red Water, hello. "})()

    class FakeClient:
        models = FakeModels()

    tr = GeminiTranscriber("gemini-3.5-flash-lite", client=FakeClient())
    assert tr.transcribe(np.zeros(1600, dtype=np.float32)) == "Red Water, hello."
    assert FakeClient.models.model == "gemini-3.5-flash-lite"
    assert FakeClient.models.mime == "audio/wav"


def test_default_model_and_device(monkeypatch) -> None:
    monkeypatch.delenv("REDWATER_STT_MODEL", raising=False)
    monkeypatch.setenv("REDWATER_STT_DEVICE", "cpu")
    tr = WhisperTranscriber()
    assert tr.model_size == "small.en" and tr.device == "cpu"
    assert tr.name == "whisper:small.en:cpu"  # hotword bias off by default (ADR 0007)

    monkeypatch.delenv("REDWATER_STT_DEVICE")
    monkeypatch.setattr("sys.platform", "linux")
    import types

    def fake_ct2(count):
        mod = types.ModuleType("ctranslate2")
        mod.get_cuda_device_count = lambda: count
        return mod

    monkeypatch.setitem(sys.modules, "ctranslate2", fake_ct2(0))
    assert default_device() == "cpu"  # Raspberry Pi / Linux without a GPU
    monkeypatch.setitem(sys.modules, "ctranslate2", fake_ct2(1))
    assert default_device() == "cuda"  # NVIDIA GPU usable (P23)
    monkeypatch.setitem(sys.modules, "ctranslate2", None)  # import fails: CPU
    assert default_device() == "cpu"


def test_recording_never_overwrites_earlier_clips(tmp_path: Path) -> None:
    from redwater.audio_in import RecordingTranscriber

    folder = tmp_path / "clips"
    make_clips(folder, 2, ["one", "two"])
    before = (folder / "utt-01.wav").read_bytes()

    rec = RecordingTranscriber(Scripted(["x"]), folder)
    rec.transcribe(np.ones(1600, dtype=np.float32) * 0.5)

    assert (folder / "utt-01.wav").read_bytes() == before
    assert sorted(p.name for p in folder.glob("utt-*.wav")) == [
        "utt-01.wav",
        "utt-02.wav",
        "utt-03.wav",
    ]


def test_gpu_failure_falls_back_to_cpu(monkeypatch) -> None:
    import faster_whisper

    made = []

    class FakeModel:
        def __init__(self, size, device, compute_type):
            if device != "cpu":
                raise ValueError("unsupported device")
            made.append(device)

    monkeypatch.setattr(faster_whisper, "WhisperModel", FakeModel)
    tr = WhisperTranscriber("small.en", device="mps")
    tr.load()
    assert made == ["cpu"] and tr.device == "cpu" and tr.name == "whisper:small.en:cpu"


def test_default_device_on_apple_silicon(monkeypatch) -> None:
    monkeypatch.delenv("REDWATER_STT_DEVICE", raising=False)
    monkeypatch.setattr("sys.platform", "darwin")
    monkeypatch.setattr("platform.machine", lambda: "arm64")
    assert default_device() == "mps"


def test_cuda_failure_at_first_transcription_falls_back_to_cpu(monkeypatch) -> None:
    # Review P23 #4: missing cuDNN often fails at transcribe, not at load.
    import types

    from redwater import audio_in

    class Broken:
        def transcribe(self, *a, **k):
            raise RuntimeError("Library cublas64_12.dll is not found")

    class Works:
        def __init__(self, *a, **k):
            self.device = k.get("device")

        def transcribe(self, *a, **k):
            return [types.SimpleNamespace(text=" hello ")], None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Works))
    tr = audio_in.WhisperTranscriber(device="cuda")
    tr._model = Broken()
    assert tr.transcribe(np.zeros(1600, dtype=np.float32)) == "hello"
    assert tr.device == "cpu"
