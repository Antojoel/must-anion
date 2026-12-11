"""Wake rules for the name without a comma (P20 live test, P21): STT often drops the comma."""

import pytest


@pytest.mark.parametrize(
    "text, called",
    [
        # live test 2026-12-11: STT drops the comma after the name
        ("Redwater as a PM analyze the risk of shipping the beta on Friday.", True),
        ("red water as PM, give me a recommendation", True),
        ("Redwater analyse the risks of shipping on Friday.", True),
        ("Redwater as a PM, what are the risks?", True),
        ("Redwater as PM analyse the plan", True),
        # talking about Red Water stays silent
        ("Red Water analysis is due Friday.", False),
        ("Red Water listing page is broken.", False),
        ("Red Water as a product is great.", False),
        ("Red Water compared to Zoom is cheaper.", False),
        # review P20 #3: persona or verb-like nouns while talking ABOUT Red Water
        ("Red Water as a PM tool would save us time.", False),
        ("Red Water recap feature is late.", False),
        ("Red Water compare view needs work.", False),
        ("Red Water propose flow is confusing.", False),
    ],
)
def test_name_without_comma_before_a_request(text: str, called: bool) -> None:
    from redwater.core import strip_wake

    assert (strip_wake(text) is not None) is called


@pytest.mark.parametrize(
    "text, called",
    [
        # P21: verb forms STT produced in the P20 acceptance run
        ("Redwater as a PM analyzes risk of shipping the beta on Friday.", True),
        ("Redwater analyses the risks of shipping on Friday", True),
        ("Redwater as a PM analyses the risk", True),
        ("Redwater analyse the plan", True),
        ("Red Water analysing the plan, please", True),
        ("Red Water analyzed the data yesterday.", False),  # past tense: talk about it
        ("Red Water analyses are due Friday.", False),  # plural noun (review P21)
        ("Red Water analysing tool is slow.", False),
        ("Red Water analysis is due Friday.", False),
        ("Red Water analyst team is busy.", False),
        ("Red Water as a PM tool would save us time.", False),
    ],
)
def test_name_then_analyse_verb_forms(text: str, called: bool) -> None:
    from redwater.core import strip_wake

    assert (strip_wake(text) is not None) is called
