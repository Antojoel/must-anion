"""Which voice Red Water speaks with, switchable while the meeting runs (web UI, P17).

Engines: "kokoro" (natural, default) and "piper" (fastest, smallest; for a Raspberry Pi).
A switch applies from Red Water's next sentence; what it is saying now finishes in the old voice.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from typing import Any

from redwater.interfaces import Synthesiser

ENGINES = {"kokoro": "Kokoro (natural)", "piper": "Piper (fast)"}


class VoiceManager:
    def __init__(
        self,
        apply: Callable[[Synthesiser], None],
        factories: dict[str, Callable[[str | None], Synthesiser]] | None = None,
        voices: dict[str, dict[str, str]] | None = None,
    ) -> None:
        """`apply` hands the chosen synthesiser to the TTS (e.g. `PiperTTS.set_synthesiser`)."""
        self.apply = apply
        self.factories = factories or default_factories()
        self.voices = voices or default_voices()
        self._cache: dict[tuple[str, str | None], Synthesiser] = {}
        self._lock = threading.Lock()
        self.engine = ""
        self.voice: str | None = None

    def options(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "voice": self.voice,
            "engines": [{"id": e, "label": ENGINES.get(e, e)} for e in self.factories],
            "voices": self.voices,
        }

    def valid(self, engine: Any, voice: Any) -> bool:
        if not isinstance(engine, str) or engine not in self.factories:
            return False
        if voice is None:
            return True
        return isinstance(voice, str) and voice in self.voices.get(engine, {})

    def prepare(self, engine: str, voice: str | None = None) -> tuple[Synthesiser, str | None]:
        """Build (or reuse) and load the synthesiser, without making it active (can be slow)."""
        if not self.valid(engine, voice):
            raise ValueError(f"unknown voice {engine!r}/{voice!r}")
        if voice is None:
            voice = next(iter(self.voices.get(engine, {})), None)
        with self._lock:
            key = (engine, voice)
            synth = self._cache.get(key)
            if synth is None:
                synth = self.factories[engine](voice)
                self._cache[key] = synth
        load = getattr(synth, "load", None) or getattr(synth, "_load", None)
        if callable(load):
            load()
        return synth, voice

    def activate(self, synth: Synthesiser, engine: str, voice: str | None) -> None:
        """Make it the active voice; the TTS and the recorded engine/voice change together."""
        with self._lock:
            self.apply(synth)
            self.engine, self.voice = engine, voice

    def select(self, engine: str, voice: str | None = None) -> Synthesiser:
        """prepare + activate (startup, tests)."""
        synth, voice = self.prepare(engine, voice)
        self.activate(synth, engine, voice)
        return synth


def default_voices() -> dict[str, dict[str, str]]:
    from redwater.tts_kokoro import VOICES
    from redwater.tts_piper import DEFAULT_VOICE as PIPER_VOICE

    kokoro = dict(VOICES)
    extra = os.environ.get("REDWATER_KOKORO_VOICE")
    if extra and extra not in kokoro:
        kokoro = {extra: extra, **kokoro}
    piper = os.environ.get("REDWATER_TTS_VOICE") or PIPER_VOICE
    return {"kokoro": kokoro, "piper": {piper: piper}}


def default_factories() -> dict[str, Callable[[str | None], Synthesiser]]:
    from redwater.tts_kokoro import KokoroSynthesiser
    from redwater.tts_piper import PiperSynthesiser

    kokoro_base: list[KokoroSynthesiser] = []

    def kokoro(voice: str | None) -> Synthesiser:
        if not kokoro_base:
            kokoro_base.append(KokoroSynthesiser(voice))
            return kokoro_base[0]
        return kokoro_base[0].with_voice(voice or kokoro_base[0].voice)  # share the model

    return {"kokoro": kokoro, "piper": lambda voice: PiperSynthesiser(voice)}
