# Red Water

An AI meeting speaker that **speaks only when called**, **stops when interrupted**, and
**asks for approval before taking any action** — built by one person working with a team of AI agents.

## Quick start

```bash
make setup   # install deps with uv
make check   # lint + tests + evals
make run     # Red Water live: mic + voice + local model + web page at http://127.0.0.1:8765 (use headphones)
make llm     # rank local models (Ollama) on Red Water's requests
make asr     # rank speech-to-text models on your saved voice clips
make metrics # latency, stop time, wake accuracy, eval pass rate -> reports/metrics-latest.md
```

Voice: Kokoro (natural) by default, Piper (fastest; use it on a Raspberry Pi) with
`--voice piper` or `REDWATER_TTS_ENGINE=piper`. Switch live in the web page (Voice ▸ ▶ Preview).

Mic check: `uv run python scripts/listen.py` (add `--save private/stt-clips` to record clips for
`make asr`; put one reference line per clip in `private/stt-clips/expected.txt`). Clips stay in
`private/`, which git ignores.

Requires [uv](https://docs.astral.sh/uv/). The model is a local one served by
[Ollama](https://ollama.com) (`ollama pull qwen3.5:4b`). Copy `.env.example` to `.env` and add a
Gemini API key to have it as fallback.

## How this repo works

- **Rules for humans and agents:** [`CLAUDE.md`](CLAUDE.md)
- **Who is doing what:** [`docs/tasks.md`](docs/tasks.md)
- **Why things are the way they are:** [`docs/decisions/`](docs/decisions/)
- **Where we are now:** [`docs/handoff.md`](docs/handoff.md)
- **What got done, by whom, how fast:** [`docs/worklog.md`](docs/worklog.md)

_Work in progress — see the task board._
