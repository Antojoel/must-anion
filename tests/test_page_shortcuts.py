"""P25: every keyboard shortcut in the page has a button that runs the same action."""

import re
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "src" / "redwater" / "web" / "index.html"


def test_every_shortcut_has_a_button_and_every_button_a_shortcut() -> None:
    page = PAGE.read_text()
    block = page[
        page.index("const SHORTCUTS = {") : page.index("};", page.index("const SHORTCUTS = {"))
    ]
    keys = set(re.findall(r'^\s*"?([a-z/])"?:\s*\(\)', block, re.M))
    buttons = set(re.findall(r'class="key" data-key="([^"]+)"', page))
    assert keys == {"a", "r", "u", "m", "s", "/"}
    assert buttons == keys


def test_ids_the_page_script_needs_are_present() -> None:
    # Review P24 suggestion: a redesign must not drop an element the script uses.
    page = PAGE.read_text()
    used = set(re.findall(r'\$\("([a-z0-9-]+)"\)', page))
    defined = set(re.findall(r'id="([a-z0-9-]+)"', page))
    assert used <= defined, used - defined
