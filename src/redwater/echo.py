"""Speaker mode (P19): Red Water must not hear itself when there are no headphones.

Two cheap, cross-platform layers (no macOS-only echo cancellation, so it runs on a Pi too):

1. **Echo guard (barge-in).** While Red Water plays audio, the mic hears its voice. A frame only
   counts as a human starting to talk if the mic is clearly louder than the echo we expect from
   what is being played: `mic_rms > ratio * coupling * playback_rms + floor`. `coupling` (how much
   of the speaker reaches the mic) is learned while it plays, so it follows the volume and room.
   It starts high and only learns from frames that did not pass, so it errs towards "that was
   the echo" at first and converges within about a second of speech.
2. **Self-filter (transcripts).** A transcript heard while (or just after) Red Water spoke that
   mostly repeats its own words ("Done.") is its own voice, not a person: dropped.

With headphones neither layer is needed, and speaker mode is off (`--speaker-mode auto`).
"""

from __future__ import annotations

import difflib
import os
import re
import threading
import time
from collections import deque
from collections.abc import Callable

import numpy as np

_WORD = re.compile(r"[a-z0-9']+")


def rms(block: np.ndarray) -> float:
    if block.size == 0:
        return 0.0
    x = block.astype(np.float32)
    if block.dtype == np.int16:
        x /= 32768.0
    return float(np.sqrt(np.mean(x * x)))


class EchoGuard:
    def __init__(
        self,
        *,
        # A person must be this many times louder than the expected echo. Measured on a MacBook
        # Pro (2026-12-10): echo is ~0.2x the playback level but swings a lot; at 2x, 8 echo
        # frames in a row passed (a false barge-in); at 3x, at most 2 (the segmenter needs 4).
        ratio: float = 3.0,
        floor: float = 0.004,  # ... plus this (mic RMS, full scale 1.0)
        window_s: float = 0.3,  # playback blocks this recent can be in the mic now
        tail_s: float = 0.35,  # room echo after the last block
        recent_s: float = 2.0,  # transcripts this soon after playback are checked by the filter
        start_coupling: float = 1.0,
        learn: float = 0.1,
        said_window_s: float = 20.0,
        overlap: float = 0.6,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ratio, self.floor = ratio, floor
        self.window_s, self.tail_s, self.recent_s = window_s, tail_s, recent_s
        self.coupling = start_coupling
        self.learn = learn
        self.said_window_s, self.overlap = said_window_s, overlap
        self.clock = clock
        self._lock = threading.Lock()
        self._blocks: deque[tuple[float, float]] = deque(maxlen=64)  # (time, playback rms)
        self._said: deque[tuple[float, set[str]]] = deque(maxlen=8)
        self.echo_frames = 0  # mic frames judged to be Red Water's own voice
        self.dropped = 0  # transcripts dropped as Red Water's own voice

    # ---- fed by the TTS (its thread) ----

    def note_playback(self, block: np.ndarray) -> None:
        with self._lock:
            self._blocks.append((self.clock(), rms(block)))

    def note_said(self, text: str) -> None:
        with self._lock:
            self._said.append((self.clock(), set(_WORD.findall(text.lower()))))

    # ---- asked by the mic (its thread) ----

    def _recent_playback(self, now: float) -> float | None:
        recent = [level for t, level in self._blocks if now - t <= self.window_s + self.tail_s]
        return max(recent) if recent else None

    def playing(self) -> bool:
        with self._lock:
            return self._recent_playback(self.clock()) is not None

    def allows(self, frame: np.ndarray) -> bool:
        """May this mic frame count as a human talking? Always yes when nothing is playing."""
        now = self.clock()
        with self._lock:
            play = self._recent_playback(now)
            if play is None:
                return True
            mic = rms(frame)
            if mic > self.ratio * self.coupling * play + self.floor:
                return True  # clearly louder than our own echo: a person
            if play > 1e-4:  # learn the coupling from what we just judged to be echo
                self.coupling += self.learn * (mic / play - self.coupling)
            self.echo_frames += 1
            return False

    def is_own_voice(self, heard: str) -> bool:
        """A transcript that mostly repeats what Red Water just said, heard while it played."""
        now = self.clock()
        words = _WORD.findall(heard.lower())
        if not words:
            return False
        with self._lock:
            last_block = self._blocks[-1][0] if self._blocks else None
            if last_block is None or now - last_block > self.recent_s + self.tail_s:
                return False
            for said_at, said in self._said:
                if now - said_at > self.said_window_s:
                    continue
                inside = sum(1 for w in words if _close(w, said))
                if inside / len(words) >= self.overlap:
                    self.dropped += 1
                    return True
        return False


def _close(word: str, said: set[str]) -> bool:
    """The word, or one speech-to-text could have made of it ('fried' for 'Friday')."""
    if word in said:
        return True
    return len(word) >= 4 and any(
        difflib.SequenceMatcher(None, word, s).ratio() >= 0.7 for s in said if len(s) >= 4
    )


def ratio_from_env(default: float = 3.0) -> float:
    try:
        value = float(os.environ.get("REDWATER_ECHO_RATIO", default))
    except ValueError:
        return default
    return value if value > 0 else default


def speaker_mode_for(output_name: str, setting: str = "auto") -> bool:
    """auto: on for a built-in / external loudspeaker, off for headphones and headsets."""
    if setting in ("on", "off"):
        return setting == "on"
    name = output_name.lower()
    if any(word in name for word in ("headphone", "headset", "earphone", "airpods", "buds")):
        return False
    return "speaker" in name or "built-in" in name
