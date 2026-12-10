"""Behaviour evals for Red Water's three invariants (task E5).

Each JSON file in evals/scenarios/ is one scripted meeting run against the core with offline fakes.
Add a case by adding a file; no code needed.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from redwater import scenario

SCENARIOS = sorted((Path(__file__).parent / "scenarios").glob("*.json"))


@pytest.mark.parametrize("path", SCENARIOS, ids=[p.stem for p in SCENARIOS])
def test_scenario(path: Path) -> None:
    result = scenario.run(scenario.load(path))
    assert result.passed, "\n".join(result.failures)


def test_every_invariant_is_covered() -> None:
    counts = Counter(scenario.load(p)["invariant"] for p in SCENARIOS)
    for invariant in ("wake", "interrupt", "approval"):
        assert counts[invariant] >= 3, (
            f"need >= 3 '{invariant}' scenarios, have {counts[invariant]}"
        )
