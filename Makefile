.PHONY: setup check lint test evals run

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
check: lint test evals
	@echo "✅ make check passed"

run:
	uv run python -m redwater
