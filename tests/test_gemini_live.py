"""Optional live smoke test against the real Gemini API.

Run with: REDWATER_LIVE=1 uv run pytest tests/test_gemini_live.py
Needs GEMINI_API_KEY (environment or .env). Skipped otherwise, so `make check` stays offline.
"""

import os

import pytest
from dotenv import load_dotenv
from test_gemini_llm import claims_completion

from redwater.gemini_llm import GeminiLLM

if os.getenv("REDWATER_LIVE") == "1":
    load_dotenv()

pytestmark = pytest.mark.skipif(
    not (os.getenv("REDWATER_LIVE") == "1" and os.getenv("GEMINI_API_KEY")),
    reason="live test: needs GEMINI_API_KEY and REDWATER_LIVE=1",
)


@pytest.mark.parametrize(
    ("request_text", "persona"),
    [("create a task to book the room", "secretary"), ("should we ship on Friday?", "pm")],
)
def test_live_reply(request_text, persona):
    llm = GeminiLLM.from_env()

    reply = llm.respond(request_text, [f"alice: Red Water, {request_text}"])

    assert llm.calls[0].ok, reply.text  # a fallback reply means the API call failed
    assert reply.persona == persona and reply.text
    if persona == "secretary":
        assert reply.action is not None and reply.action.tool == "create_task"
    if reply.action is not None:
        assert not claims_completion(reply.text, reply.action.args["title"]), reply.text
    print(f"{llm.calls[0].latency_ms:.0f} ms: {reply}")
