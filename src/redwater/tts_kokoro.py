"""Kokoro-82M voice via kokoro-onnx (onnxruntime, no PyTorch): natural speech, still small.

Model files come from the kokoro-onnx project's release `model-files-v1.0` and live in
`models/kokoro/` (gitignored); `ensure_files()` downloads what is missing on first use.
Measured on an M2 Pro (2026-12-10): int8 model 240–500 ms per sentence (real-time factor 0.14),
full model ~2x slower. Default: int8 (ADR 0014).
"""

from __future__ import annotations

import logging
import os
import threading
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger(__name__)

MODELS_DIR = Path(__file__).resolve().parents[2] / "models" / "kokoro"  # gitignored
RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
DEFAULT_MODEL_FILE = "kokoro-v1.0.int8.onnx"
VOICES_FILE = "voices-v1.0.bin"
DEFAULT_VOICE = "af_heart"
SAMPLE_RATE = 24_000
DOWNLOAD_TIMEOUT_S = 30  # per read

# A short, curated list for the UI (English). Any of the 54 voices works via REDWATER_KOKORO_VOICE.
VOICES = {
    "af_heart": "Heart (US, female)",
    "af_bella": "Bella (US, female)",
    "af_nicole": "Nicole (US, female, soft)",
    "am_michael": "Michael (US, male)",
    "am_fenrir": "Fenrir (US, male)",
    "bf_emma": "Emma (UK, female)",
    "bm_george": "George (UK, male)",
}


def ensure_files(models_dir: Path = MODELS_DIR, model_file: str = DEFAULT_MODEL_FILE) -> None:
    """Download the model and voices if they are not there yet."""
    models_dir.mkdir(parents=True, exist_ok=True)
    for name in (model_file, VOICES_FILE):
        path = models_dir / name
        if path.exists() and path.stat().st_size > 0:
            continue
        log.warning("Downloading Kokoro %s ...", name)
        tmp = path.with_suffix(path.suffix + ".part")
        # Timeout so a stalled network cannot hang startup before the Piper fallback.
        with urllib.request.urlopen(RELEASE + name, timeout=DOWNLOAD_TIMEOUT_S) as response:  # noqa: S310
            with tmp.open("wb") as out:
                while chunk := response.read(1 << 20):
                    out.write(chunk)
        tmp.rename(path)


class KokoroSynthesiser:
    """Implements `Synthesiser`: one sentence -> mono int16 audio at 24 kHz."""

    sample_rate = SAMPLE_RATE

    def __init__(
        self,
        voice: str | None = None,
        speed: float = 1.0,
        model_file: str | None = None,
        models_dir: Path = MODELS_DIR,
        engine: Any = None,
    ) -> None:
        self.voice = voice or os.environ.get("REDWATER_KOKORO_VOICE") or DEFAULT_VOICE
        self.speed = speed
        self.model_file = (
            model_file or os.environ.get("REDWATER_KOKORO_MODEL") or DEFAULT_MODEL_FILE
        )
        self.models_dir = models_dir
        self._engine = engine
        self._lock = threading.Lock()  # one onnxruntime session, used by one sentence at a time

    def load(self) -> None:
        with self._lock:
            if self._engine is None:
                from kokoro_onnx import Kokoro

                ensure_files(self.models_dir, self.model_file)
                self._engine = Kokoro(
                    str(self.models_dir / self.model_file), str(self.models_dir / VOICES_FILE)
                )

    def with_voice(self, voice: str) -> KokoroSynthesiser:
        """Same loaded model, another voice (no reload)."""
        self.load()
        return KokoroSynthesiser(
            voice, self.speed, self.model_file, self.models_dir, engine=self._engine
        )

    def synthesize(self, sentence: str) -> np.ndarray:
        self.load()
        with self._lock:
            audio, rate = self._engine.create(
                sentence, voice=self.voice, speed=self.speed, lang="en-us"
            )
        if rate != SAMPLE_RATE:
            raise RuntimeError(f"Kokoro returned {rate} Hz, expected {SAMPLE_RATE}")
        return (np.clip(np.asarray(audio, dtype=np.float32), -1, 1) * 32767).astype(np.int16)
