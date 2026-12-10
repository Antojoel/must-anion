"""`LLM` adapter for the Gemini API (ADR 0006), with persona routing.

The model can only *propose* an action: this module has no access to tools. Execution stays in
`core.Assistant`, behind human approval. Sentences claiming or promising an action are removed
from every reply, a proposal is accepted only if the request asked for a task, and the sentence
announcing it is written by our code (see `llm_common` and `speech_guard`).

`respond` never raises. Errors, unusable output and timeouts become a short spoken fallback.
The deadline is enforced here with a worker thread, because the SDK's HTTP timeout applies per
network operation (not to the whole call) and is also sent to the server as its deadline,
which should not go below 10 s.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

from redwater.interfaces import Clock, Reply
from redwater.llm_common import (  # noqa: F401 - reply texts stay importable from here
    DEEP_TIMEOUT_S,
    ERROR_TEXT,
    FAST_TIMEOUT_S,
    NO_ANSWER_TEXT,
    NOT_DONE_TEXT,
    NOTED_TEXT,
    RESPONSE_SCHEMA,
    TIMEOUT_TEXT,
    CallRecord,
    MonotonicClock,
    _parse,
    _prompt,
    call_with_deadline,
)
from redwater.personas import Persona, route

log = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-3.5-flash-lite"
MIN_HTTP_TIMEOUT_S = 10.0
MIN_RETRY_S = 1.0  # no retry if less time than this is left
RETRY_DELAY_S = 0.4  # one retry when the service is busy (503 / 429), seen live on 2026-12-10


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
        self.clock = clock or MonotonicClock()
        self.calls: list[CallRecord] = []
        self.last_raw: str | None = None  # the model's last output, for `make llm`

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
        self.last_raw = None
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
            self.last_raw = response.text
            reply = _parse(self.last_raw, request, persona)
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
        return call_with_deadline(
            lambda: client.models.generate_content(model=model, contents=prompt, config=config),
            timeout_s,
            "gemini-call",
        )


def _busy(exc: Exception) -> bool:
    """A temporary 'overloaded / rate limited' error worth one retry."""
    code = getattr(exc, "code", None)
    text = str(exc)
    return code in (429, 503) or "UNAVAILABLE" in text or "RESOURCE_EXHAUSTED" in text
