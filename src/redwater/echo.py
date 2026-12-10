"""Speaker mode (P19): Red Water must not hear itself when there are no headphones.

Two cheap, cross-platform layers (no macOS-only echo cancellation, so it runs on a Pi too):

1. **Echo guard (barge-in).** While Red Water plays audio, the mic hears its voice. A frame only
   counts as a human starting to talk if the mic is clearly louder than the echo we expect from
   what is being played: `mic_rms > ratio * coupling * playback_rms + floor`. `coupling` (how much
   of the speaker reaches the mic) is learned while it plays, so it follows the volume and room.
   It starts high (1.0), then becomes the 90th percentile of the echo/playback ratio over the
   last ~5 s of echo: robust to the echo's swings and to a person briefly under the threshold.
2. **Self-filter (transcripts).** A transcript heard while (or just after) Red Water spoke that
   mostly repeats its own words ("Done.") is its own voice, not a person: dropped.

With headphones neither layer is needed, and speaker mode is off (`--speaker-mode auto`).
"""

from __future__ import annotations

import difflib
import math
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
        # A person must be this many times louder than the expected echo (the 90th percentile).
        # Replaying recorded MacBook Pro echo (2026-12-10): 1.2 -> a run of 4 echo frames (a
        # false barge-in), 1.5 -> at most 1 (the segmenter needs 4), 2.0 -> none.
        ratio: float = 1.5,
        floor: float = 0.004,  # ... plus this (mic RMS, full scale 1.0)
        window_s: float = 0.3,  # playback blocks this recent can be in the mic now
        tail_s: float = 0.35,  # room echo after the last block
        recent_s: float = 2.0,  # transcripts this soon after playback are checked by the filter
        start_coupling: float = 1.0,
        percentile: float = 90,  # of recent echo/playback ratios = the expected echo
        history: int = 150,  # echo frames remembered (~5 s of speech)
        said_window_s: float = 20.0,
        overlap: float = 0.6,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ratio, self.floor = ratio, floor
        self.window_s, self.tail_s, self.recent_s = window_s, tail_s, recent_s
        self.coupling = start_coupling
        self.percentile = percentile
        self._ratios: deque[float] = deque(maxlen=history)
        self._suspect_run = 0  # rejected frames in a row well above the expected echo
        self.said_window_s, self.overlap = said_window_s, overlap
        self.clock = clock
        self._lock = threading.Lock()
        self._blocks: deque[tuple[float, float]] = deque(maxlen=64)  # (time, playback rms)
        self._said: deque[tuple[float, list[str]]] = deque(maxlen=8)
        self.echo_frames = 0  # mic frames judged to be Red Water's own voice
        self.dropped = 0  # transcripts dropped as Red Water's own voice

    # ---- fed by the TTS (its thread) ----

    def note_playback(self, block: np.ndarray) -> None:
        with self._lock:
            self._blocks.append((self.clock(), rms(block)))

    def note_said(self, text: str) -> None:
        with self._lock:
            self._said.append((self.clock(), _WORD.findall(text.lower())))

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
            expected = self.coupling * play
            if mic > self.ratio * expected + self.floor:
                self._suspect_run = 0
                return True  # clearly louder than our own echo: a person
            self.echo_frames += 1
            # Several frames in a row well above the expected echo are probably a person just
            # under the threshold: don't learn from them (review P19 #2).
            # (Above ratio x expected it already passed; 1.1x..ratio x is the suspect band.)
            self._suspect_run = self._suspect_run + 1 if mic > 1.1 * expected else 0
            if play > 1e-4 and self._suspect_run < 3:
                self._ratios.append(mic / play)
                if len(self._ratios) >= 10:
                    # A high percentile, not an average: echo swings a lot, and the quiet gaps
                    # between words must not lower the bar for its peaks (measured, see ADR).
                    self.coupling = float(np.percentile(self._ratios, self.percentile))
            return False

    def is_own_voice(self, heard: str, started_while_playing: bool = True) -> bool:
        """A transcript that repeats, in order, a stretch of what Red Water just said, from an
        utterance that STARTED while it was playing. A person's answer starts after it stops,
        so "Go ahead." after "Shall I go ahead?" is kept (review P19 #1). Callers also never
        pass utterances that call Red Water or approve / reject / undo."""
        if not started_while_playing:
            return False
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
                if _in_order(words, said, self.overlap):
                    self.dropped += 1
                    return True
        return False


def _same(a: str, b: str) -> bool:
    """The word, or one speech-to-text could have made of it ('fried' for 'Friday')."""
    return a == b or (
        len(a) >= 4 and len(b) >= 4 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.7
    )


def _in_order(heard: list[str], said: list[str], share: float) -> bool:
    """Do at least `share` of the heard words match a contiguous stretch of `said`, in order?"""
    # All but at most one word must match (review P19: "No, book the hall." during "...book the
    # room..." is a person correcting it, not an echo).
    need = max(math.ceil(share * len(heard)), len(heard) - 1, 1)
    # Close words ('fried' for 'Friday') only for 3+ words: a short "Wait!" must not match
    # "what" (live test 2026-12-10); a short echo like "Done." still matches exactly.
    same = _same if len(heard) >= 3 else str.__eq__
    if len(heard) <= 2:
        need = len(heard)  # ... and every word of it, in order
    for start in range(len(said)):
        matched, j = 0, start
        for word in heard:
            if j < len(said) and same(word, said[j]):
                matched += 1
                j += 1
        if matched >= need:
            return True
    return False


def ratio_from_env(default: float = 1.5) -> float:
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
