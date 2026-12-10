"""Gemini as a speech-to-text candidate (API, smallest tier), for ASR comparisons."""

from __future__ import annotations

import io
import os
import wave

import numpy as np

PROMPT = (
    "Transcribe this meeting audio exactly as spoken, in English. "
    "The assistant's name is 'Red Water'. Output only the transcript, nothing else."
)


def wav_bytes(audio: np.ndarray, rate: int = 16_000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


class GeminiTranscriber:
    def __init__(self, model: str | None = None, client=None) -> None:
        self.model = model or os.environ.get("REDWATER_FAST_MODEL", "gemini-3.5-flash-lite")
        self.name = f"gemini:{self.model}"
        self._client = client

    def load(self) -> None:
        if self._client is None:
            from google import genai

            self._client = genai.Client()  # reads GEMINI_API_KEY

    def transcribe(self, audio: np.ndarray) -> str:
        from google.genai import types

        self.load()
        part = types.Part.from_bytes(data=wav_bytes(audio), mime_type="audio/wav")
        response = self._client.models.generate_content(model=self.model, contents=[part, PROMPT])
        return (response.text or "").strip()
