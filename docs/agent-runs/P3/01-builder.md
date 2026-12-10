# P3 · run 01 · builder

- **When:** 2026-12-10 13:25 IST
- **Model:** claude-sonnet-5-5
- **Where:** `task/P3-tts-piper`
- **Duration:** 762s · **Turns:** 22 · **Cost:** $0.73
- **Outcome:** ok (exit 0)
- **Full trace:** [01-builder.jsonl](01-builder.jsonl)

## Prompt

> You are the builder for task P3 (text-to-speech with instant stop). Read CLAUDE.md, docs/handoff.md, ADR 0005 and 0006, src/redwater/interfaces.py and core.py, and P3's acceptance criteria in docs/tasks.md. Build exactly P3 in this worktree. Do not add dependencies (piper-tts, sounddevice, numpy are already installed). Tests must not need a speaker or network: use a fake synthesiser and fake audio sink. When make check passes, commit, append your worklog line, run scripts/task.py review P3, and reply with your hand-off.

## What the agent did (21 tool calls)

1. `Bash` git branch --show-current && git status --short && git log --oneline | head -8 && cat docs/handoff.md docs/tasks.md && cat docs/decisions/0005* docs/decisions/0
2. `Bash` cat src/redwater/interfaces.py src/redwater/core.py; ls -R src tests evals scripts docs/decisions
3. `Bash` cat docs/tasks.md docs/decisions/0005* docs/decisions/0006*
4. `Bash` cat pyproject.toml Makefile .env.example .gitignore docs/worklog.md scripts/check.py; ls .venv models 2>/dev/null; find . ~/.cache -name '*.onnx*' 2>/dev/null |
5. `Bash` cat src/redwater/fakes.py src/redwater/__main__.py; cat scripts/task.py; P=$(ls -d .venv/lib/python*/site-packages); .venv/bin/python -V; ls $P/piper; cat $P/pi
6. `Bash` P=$(ls -d .venv/lib/python*/site-packages); grep -n -E 'def (write|abort|stop|start|close)\b|class (_StreamBase|RawOutputStream|OutputStream)|def (write_availab
7. `Bash` P=.venv/lib/python3.11/site-packages; cat $P/piper_tts-1.9.0.dist-info/top_level.txt; grep -E '^piper[^_]|^piper/' $P/piper_tts-1.9.0.dist-info/RECORD | head; l
8. `Bash` P=.venv/lib/python3.11/site-packages/piper_tts; cat $P/__init__.py; cat $P/voice.py | sed -n 1,420p
9. `Bash` P=.venv/lib/python3.11/site-packages; cat $P/piper_tts/download_voices.py; sed -n 1120,1180p $P/sounddevice.py; sed -n 1536,1575p $P/sounddevice.py
10. `Bash` python3 - <<'EOF' ⏎ from pathlib import Path ⏎ p = Path("src/redwater/interfaces.py") ⏎ s = p.read_text() ⏎ s = s.replace("""from typing import Any, Protocol ⏎ 
11. `Bash` python3 - <<'EOF' ⏎ from pathlib import Path ⏎ p = Path("src/redwater/tts_piper.py") ⏎ s = p.read_text() ⏎ s = s.replace("""        for target, args in ((self._
12. `Bash` cat > /tmp/p3_real_check.py <<'EOF' ⏎ import threading, time ⏎ import numpy as np ⏎ from redwater.tts_piper import PiperSynthesiser, PiperTTS ⏎  ⏎ class Muted(P
13. `Bash` cat > /tmp/p3_dev.py <<'EOF' ⏎ import time, numpy as np, sounddevice as sd ⏎ print(sd.query_devices(kind="output")["name"]) ⏎ z = np.zeros(480, dtype=np.int16) 
14. `Bash` cat > /tmp/p3_cb.py <<'EOF' ⏎ import time, sounddevice as sd ⏎ for lat in ("low", 0.02): ⏎     for bs in (0, 160, 480): ⏎         info = []; gaps = [] ⏎        
15. `Bash` cat > /tmp/p3_edit.py <<'EOF' ⏎ from pathlib import Path ⏎  ⏎ def sub(path, old, new, count=1): ⏎     p = Path(path); s = p.read_text() ⏎     assert s.count(old
16. `Bash` echo 'assert tts.wait_idle(2); print("idle")' >> /tmp/p3_real_check.py && uv run python /tmp/p3_real_check.py 2>&1 | grep -v synth; uv run python scripts/say.py
17. `Bash` pgrep -fl 'scripts/say.py'; for p in $(pgrep -f 'scripts/say.py'); do ps -o pid,ppid,lstart,command -p $p; lsof -a -p $p -d cwd -Fn | tail -1; done
18. `Bash` kill 45902; python3 - <<'EOF' ⏎ from pathlib import Path ⏎ def sub(path, old, new): ⏎     p = Path(path); s = p.read_text(); assert s.count(old) == 1, old; p.wr
19. `Read` src/redwater/tts_piper.py
20. `Bash` f=$(mktemp -t p3gap) && cat > "$f" <<'EOF' ⏎ import threading ⏎ import numpy as np ⏎ from redwater.tts_piper import PiperSynthesiser, PiperTTS, SoundDeviceSink 
21. `Bash` make check 2>&1 | tail -12 && echo '| 2026-12-10 | P3 Piper TTS with instant stop | builder | ~30m | 1–2 days | Sentence streaming, callback-stream mute (est. s

## Final reply

P3 (text-to-speech with instant stop) is committed (`0aefc8a`) and in `review`. `make check` passes: lint, format, 79 tests and 18 evals. **I haven't heard it:** all my real-device runs were muted, so please try `uv run python scripts/say.py "Hello, I am Red Water. This is a second sentence." --stop-after 2`.

**What changed**
- `PiperTTS` speaks sentence by sentence, so the first sentence plays while the rest is still being synthesised.
- It exposes `speaking`, `on_finished`, `last_stop_latency_ms`, `last_error` and `wait_idle()`.
- `on_finished` doesn't fire when speech is stopped or replaced. It does fire after a synthesis or device error, so check `last_error`.
- The voice downloads to `models/` on first use.

**Files**
- New: `src/redwater/tts_piper.py`, `tests/test_tts_piper.py`, `scripts/say.py`, `docs/decisions/0007-tts-playback-and-stop.md`
- Edited: `interfaces.py` (synthesiser and audio sink interfaces), `fakes.py` (their fakes), `docs/worklog.md`

**Testing**
- **Offline:** 14 tests cover the acceptance criteria. One connects `PiperTTS` to the core to show that human speech still stops it.
- **Real voice and MacBook speakers, muted:** every sample reached the device, with no gaps or underflows.

**For the reviewer**
- **Stop time:** my first version took about 125 ms on the real device, over the ~100 ms limit, though the fake tests passed. `stop()` now mutes the audio instead of waiting for the stream to abort.
- **The 19 ms figure is an estimate:** it comes from the callback interval plus the delay the audio system reports, not from a microphone.
- **Releasing the device:** this still takes about 100 ms in the background. Call `wait_idle()` before exiting; without it my test script printed a PortAudio error.
- **ADR number:** P5 is running in parallel and could also create a 0007.

**For you to decide**
- **Licence:** the installed `piper-tts` 1.9.0 is GPL-3.0-or-later. That matters if Red Water is ever distributed, so it's worth settling early.

**Follow-ups**
- **P4:** the mic will probably hear Red Water's own voice and interrupt it. This needs echo handling or headphones.
- **App wiring:** load the voice at startup. The first load, including the download, took about 20 s; later loads took 0.2 s.
- **App wiring:** `on_finished` runs on the playback thread, and `Assistant` isn't designed for calls from several threads, so send events through one queue.
- **P8:** measure the real stop time with a microphone. The figure for a stop before any audio has started is near 0 ms, so leave those out of averages.
- **P10:** check that the Pi's audio output accepts the voice's 16 kHz rate.
