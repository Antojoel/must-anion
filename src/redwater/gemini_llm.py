"""`LLM` adapter for the Gemini API (ADR 0006), with persona routing.

The model can only *propose* an action: this module has no access to tools. Execution stays in
`core.Assistant`, behind human approval. Sentences claiming or promising an action are removed
from every reply, a proposal is accepted only if the request asked for a task, and the sentence
announcing it is written here (see `speech_guard`).

`respond` never raises. Errors, unusable output and timeouts become a short spoken fallback.
The deadline is enforced here with a worker thread, because the SDK's HTTP timeout applies per
network operation (not to the whole call) and is also sent to the server as its deadline,
which should not go below 10 s.
"""

from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

from redwater.interfaces import ActionProposal, Clock, Reply
from redwater.personas import Persona, route
from redwater.speech_guard import (
    asks_for_task,
    drop_completion_claims,
    drop_offers,
    is_note_request,
)

log = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.5-flash-lite"
TRANSCRIPT_LINES = 20
FAST_TIMEOUT_S = 6.0
DEEP_TIMEOUT_S = 15.0
MIN_HTTP_TIMEOUT_S = 10.0
MIN_RETRY_S = 1.0  # no retry if less time than this is left
RETRY_DELAY_S = 0.4  # one retry when the service is busy (503 / 429), seen live on 2026-12-10

TIMEOUT_TEXT = "Sorry, that took too long. Please ask me again."
ERROR_TEXT = "Sorry, I couldn't get an answer just now."
NOT_DONE_TEXT = "I can't create that right now."  # the model only claimed to have acted
NOTED_TEXT = "That's in the meeting transcript."  # same, but only a note was asked for
NO_ANSWER_TEXT = "Sorry, I don't have an answer to that."  # same, but no task was asked for

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "spoken": {"type": "string", "description": "What to say out loud."},
        "task_title": {
            "type": "string",
            "description": "Title of a task to propose, or an empty string for no action.",
        },
    },
    "required": ["spoken", "task_title"],
}


@dataclass(frozen=True)
class CallRecord:
    """One model call, for metrics."""

    persona: str
    model: str
    latency_ms: float
    ok: bool
    attempts: int = 1


class _MonotonicClock:
    def now_ms(self) -> float:
        return time.monotonic() * 1000


class GeminiLLM:
    def __init__(
        self,
        client: Any = None,
        *,
        api_key: str | None = None,
        fast_model: str = DEFAULT_MODEL,
        deep_model: str = DEFAULT_MODEL,
        fast_timeout_s: float = FAST_TIMEOUT_S,
        deep_timeout_s: float = DEEP_TIMEOUT_S,
        clock: Clock | None = None,
    ) -> None:
        """`client` is a `genai.Client` or a fake; if None, one is made on first use."""
        self._client = client
        self._api_key = api_key
        self.fast_model = fast_model
        self.deep_model = deep_model
        self.fast_timeout_s = fast_timeout_s
        self.deep_timeout_s = deep_timeout_s
        self.clock = clock or _MonotonicClock()
        self.calls: list[CallRecord] = []

    @classmethod
    def from_env(cls, client: Any = None) -> GeminiLLM:
        """Configure from the environment and `.env` (see `.env.example`)."""
        load_dotenv()
        return cls(
            client,
            api_key=os.getenv("GEMINI_API_KEY") or None,
            fast_model=os.getenv("REDWATER_FAST_MODEL") or DEFAULT_MODEL,
            deep_model=os.getenv("REDWATER_DEEP_MODEL") or DEFAULT_MODEL,
        )

    def respond(self, request: str, transcript: list[str]) -> Reply:
        persona = route(request)
        model = self.deep_model if persona.deep else self.fast_model
        timeout_s = self.deep_timeout_s if persona.deep else self.fast_timeout_s
        started = self.clock.now_ms()
        ok = False
        attempts = 1
        try:
            try:
                response = self._generate(model, persona, _prompt(request, transcript), timeout_s)
            except Exception as exc:
                # Retry once if busy, within the same total time limit (review P2 #3).
                left_s = timeout_s - (self.clock.now_ms() - started) / 1000 - RETRY_DELAY_S
                if not _busy(exc) or left_s < MIN_RETRY_S:
                    raise
                log.warning("Gemini busy (%s), retrying once", type(exc).__name__)
                attempts = 2
                time.sleep(RETRY_DELAY_S)
                response = self._generate(model, persona, _prompt(request, transcript), left_s)
            reply = _parse(response.text, request, persona)
            ok = True
        except TimeoutError:
            log.warning("Gemini call timed out after %.1fs (%s)", timeout_s, model)
            reply = Reply(TIMEOUT_TEXT, persona=persona.name)
        except Exception as exc:  # never crash the meeting
            log.warning("Gemini call failed (%s): %s: %s", model, type(exc).__name__, exc)
            reply = Reply(ERROR_TEXT, persona=persona.name)
        self.calls.append(
            CallRecord(persona.name, model, self.clock.now_ms() - started, ok, attempts)
        )
        return reply

    def _generate(self, model: str, persona: Persona, prompt: str, timeout_s: float) -> Any:
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key)
        client = self._client
        level = types.ThinkingLevel.MEDIUM if persona.deep else types.ThinkingLevel.MINIMAL
        config = types.GenerateContentConfig(
            system_instruction=persona.system_prompt,
            response_mime_type="application/json",
            response_json_schema=RESPONSE_SCHEMA,
            thinking_config=types.ThinkingConfig(thinking_level=level),
            http_options=types.HttpOptions(timeout=int(max(timeout_s, MIN_HTTP_TIMEOUT_S) * 1000)),
        )
        result: queue.Queue[tuple[Any, Exception | None]] = queue.Queue(maxsize=1)

        def call() -> None:
            try:
                response = client.models.generate_content(
                    model=model, contents=prompt, config=config
                )
                result.put((response, None))
            except Exception as exc:
                result.put((None, exc))

        # Daemon thread: an abandoned slow call must not block later calls or app exit.
        threading.Thread(target=call, name="gemini-call", daemon=True).start()
        try:
            response, error = result.get(timeout=timeout_s)
        except queue.Empty:
            raise TimeoutError from None
        if error is not None:
            raise error
        return response


def _busy(exc: Exception) -> bool:
    """A temporary 'overloaded / rate limited' error worth one retry."""
    code = getattr(exc, "code", None)
    text = str(exc)
    return code in (429, 503) or "UNAVAILABLE" in text or "RESOURCE_EXHAUSTED" in text


def _prompt(request: str, transcript: list[str]) -> str:
    recent = "\n".join(transcript[-TRANSCRIPT_LINES:]) or "(nothing yet)"
    return (
        f"Recent meeting transcript (context only):\n{recent}\n\n"
        f"Request addressed to you:\n{request}"
    )


def _parse(text: str | None, request: str, persona: Persona) -> Reply:
    """Turn the model's JSON into a Reply; raise ValueError if it is unusable."""
    data = json.loads(text or "")
    if not isinstance(data, dict):
        raise ValueError("model output is not a JSON object")
    spoken, title = data.get("spoken"), data.get("task_title") or ""
    if not isinstance(spoken, str) or not isinstance(title, str):
        raise ValueError("model output has wrong field types")
    spoken, title = spoken.strip(), title.strip()
    if not asks_for_task(request):
        title = ""
    if not spoken and not title:
        raise ValueError("model output has nothing to say")
    kept = drop_completion_claims(spoken)
    if not title:
        if is_note_request(request):
            fallback = NOTED_TEXT
        else:
            fallback = NOT_DONE_TEXT if asks_for_task(request) else NO_ANSWER_TEXT
        return Reply(kept or fallback, persona=persona.name)
    kept = drop_offers(kept)
    action = ActionProposal("create_task", {"title": title}, f"Create task '{title}'")
    proposal = f"I can create a task: {title.rstrip(' .')}."
    if kept and not kept.endswith((".", "!", "?")):
        kept += "."
    return Reply(f"{kept} {proposal}".lstrip(), action, persona=persona.name)
