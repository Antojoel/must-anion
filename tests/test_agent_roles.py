"""Checks that the agent team in .claude/agents/ exists and keeps its limits (task E2)."""

from pathlib import Path

import pytest

AGENTS_DIR = Path(__file__).resolve().parents[1] / ".claude" / "agents"

# role -> (model, tools that must be present, tools that must be absent)
EXPECTED = {
    "planner": ("opus", {"Read", "Edit"}, {"Bash"}),
    "builder": ("sonnet", {"Read", "Edit", "Write", "Bash"}, set()),
    "tester": ("sonnet", {"Read", "Edit", "Write", "Bash"}, set()),
    "reviewer": ("opus", {"Read", "Bash", "Write"}, {"Edit"}),
}


def parse_frontmatter(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path.name}: missing frontmatter"
    _, header, body = text.split("---\n", 2)
    fields: dict[str, str] = {}
    for line in header.strip().splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields, body


@pytest.mark.parametrize("role", sorted(EXPECTED))
def test_role_file_is_valid(role: str) -> None:
    model, required, forbidden = EXPECTED[role]
    fields, body = parse_frontmatter(AGENTS_DIR / f"{role}.md")

    assert fields["name"] == role
    assert len(fields.get("description", "")) > 40, "description too short to route on"
    assert fields["model"] == model

    tools = {t.strip() for t in fields["tools"].split(",")}
    assert required <= tools, f"{role} is missing tools: {required - tools}"
    assert not (forbidden & tools), f"{role} must not have: {forbidden & tools}"

    assert "CLAUDE.md" in body, f"{role} must read CLAUDE.md first"
    assert "## Hand off" in body or "## Verdict" in body, f"{role} must define its handoff"


def test_no_unexpected_roles() -> None:
    found = {p.stem for p in AGENTS_DIR.glob("*.md")}
    assert found == set(EXPECTED), f"update EXPECTED and ADR 0003 for new roles: {found}"
