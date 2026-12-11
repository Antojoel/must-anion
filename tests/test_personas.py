import pytest

from redwater.personas import PM, SECRETARY, route


@pytest.mark.parametrize(
    "request_text",
    [
        "analyse our churn",
        "Analyze the numbers",
        "give me an analysis of the launch",
        "research competitors",
        "what's our strategy for Q1",
        "draft a proposal",
        "what are the risks?",
        "compare the two vendors",
        "should we ship on Friday?",
        "what do you recommend",
        "pros and cons of a rewrite",
    ],
)
def test_deep_signals_go_to_pm(request_text):
    assert route(request_text) is PM


@pytest.mark.parametrize(
    "request_text",
    [
        "what did Alice just say?",
        "create a task to book the room",
        "what time is it",
        "note that we meet again on Monday",
        "add the asterisk to the footnote",  # "risk" inside a word is not a signal
        "",
        "(called with no request)",
    ],
)
def test_default_is_secretary(request_text):
    assert route(request_text) is SECRETARY


@pytest.mark.parametrize(
    ("request_text", "expected"),
    [
        ("as PM, what time is it", PM),
        ("what do you think as a product owner?", PM),
        ("answer as the PM/PO", PM),
        ("As secretary, what are the risks we listed?", SECRETARY),
        ("as the secretary should we note this", SECRETARY),
    ],
)
def test_explicit_override_wins(request_text, expected):
    assert route(request_text) is expected


@pytest.mark.parametrize(
    "request_text",
    [
        "as the PM said, we meet Monday, note that",
        "invite roles such as product owner",
        "note that as the PM's calendar is full we move it",
    ],
)
def test_mentioning_a_role_is_not_an_override(request_text):
    assert route(request_text) is SECRETARY


def test_personas_differ_in_prompt_and_depth():
    assert (SECRETARY.name, SECRETARY.deep) == ("secretary", False)
    assert (PM.name, PM.deep) == ("pm", True)
    assert "one or two short sentences" in SECRETARY.system_prompt
    assert "recommendation" in PM.system_prompt
    assert "at most six sentences" in PM.system_prompt


def test_secretary_is_told_it_can_create_tasks() -> None:
    # Live 2026-12-10: the local model refused "add a task" as "I only take notes" (P15).
    from redwater.personas import SECRETARY

    prompt = SECRETARY.system_prompt
    assert "CAN create tasks" in prompt and "never refuse" in prompt
