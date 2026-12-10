#!/usr/bin/env python3
"""`make llm`: rank local models (and optionally Gemini) on Red Water's own requests.

    uv run python scripts/llm_bench.py [--models qwen3.5:2b ...] [--gemini]
    make llm ARGS="--models qwen3.5:2b --gemini"

Needs a running Ollama; pull models first (`ollama pull <model>`). Writes
reports/llm-latest.{md,json}.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from redwater.llm_bench import DEFAULT_MODELS, benchmark

ROOT = Path(__file__).resolve().parents[1]


def make_llm(spec: str) -> Any:
    """A warmed-up adapter for 'gemini:<model>' or an Ollama model name."""
    print(f"Running {spec} ...", flush=True)
    if spec.startswith("gemini:"):
        from redwater.gemini_llm import GeminiLLM

        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError("no GEMINI_API_KEY in .env")
        model = spec.removeprefix("gemini:")
        llm = GeminiLLM(api_key=os.environ["GEMINI_API_KEY"], fast_model=model, deep_model=model)
        llm.respond("hello", [])  # warm-up, not measured
        return llm

    from redwater.ollama_llm import OllamaLLM

    llm = OllamaLLM(fast_model=spec, host=os.getenv("OLLAMA_HOST"))
    reason = llm.unavailable_reason()
    if reason:
        raise RuntimeError(reason)
    if not llm.warm_up():
        raise RuntimeError("model did not load")
    return llm


def main() -> int:
    parser = argparse.ArgumentParser(description="Rank models on Red Water's requests")
    parser.add_argument("--models", nargs="+", default=DEFAULT_MODELS, help="Ollama models")
    parser.add_argument("--gemini", action="store_true", help="also run the Gemini fallback")
    args = parser.parse_args()
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    specs = list(args.models)
    if args.gemini:
        specs.append(f"gemini:{os.getenv('REDWATER_FAST_MODEL') or 'gemini-3.5-flash-lite'}")
    results = benchmark(specs, ROOT / "evals" / "llm_cases.json", ROOT / "reports", make_llm)
    print((ROOT / "reports" / "llm-latest.md").read_text().split("## Replies")[0])
    best = next((r for r in results if not r.error), None)
    if best:
        print(f"Best: {best.spec}  (set REDWATER_LOCAL_MODEL in .env to use a local model)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
