.PHONY: setup check lint test evals run asr llm metrics overnight

setup:
	uv sync

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest tests -q

evals:
	uv run pytest evals -q

# The gate. Must pass before any task moves to review.
# Runs every step, prints a summary, writes reports/check-latest.{md,json}.
check:
	uv run python scripts/check.py

run:
	uv run python -m redwater

# Rank speech-to-text candidates on saved voice clips (private/stt-clips) -> reports/asr-latest.md
asr:
	uv run python scripts/asr_bench.py

# Rank local models on Red Water's requests -> reports/llm-latest.md (needs Ollama).
# e.g. make llm ARGS="--models qwen3.5:2b --gemini"
llm:
	uv run python scripts/llm_bench.py $(ARGS)

# Latency, stop time, wake accuracy, eval pass rate -> reports/metrics-latest.md
metrics:
	uv run python scripts/metrics.py

overnight:  ## unattended run of docs/overnight-queue.md until 07:00; never merges or pushes
	$(shell command -v caffeinate >/dev/null && echo caffeinate -i) uv run python scripts/overnight.py $(ARGS)
