"""`LLM` adapter for a small local model served by Ollama (ADR 0013), with persona routing.

Same personas, prompt, reply parsing and speech guard as the Gemini adapter (see `llm_common`):
the model can only *propose* an action. Plain HTTP with the standard library, so it runs the same
on a Mac and a Raspberry Pi.

`respond` never raises. Errors, unusable output and timeouts become a short spoken fallback and a
`CallRecord` with `ok=False`, which is what `FallbackLLM` looks at.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from dotenv import load_dotenv

from redwater.interfaces import Clock, Reply
from redwater.llm_common import (
    DEEP_TIMEOUT_S,
    ERROR_TEXT,
    FAST_TIMEOUT_S,
    RESPONSE_SCHEMA,
    TIMEOUT_TEXT,
    CallRecord,
    MonotonicClock,
    _parse,
    _prompt,
    call_with_deadline,
)
from redwater.personas import route

log = logging.getLogger(__name__)

DEFAULT_MODEL = "qwen3.5:4b"  # measured with `make llm` (ADR 0013); qwen3.5:2b = faster, less accurate
DEFAULT_HOST = "http://localhost:11434"
KEEP_ALIVE = "30m"  # keep the model in memory between calls in a meeting
TEMPERATURE = 0.2
STATUS_TIMEOUT_S = 2.0  # is the server there?
LOAD_TIMEOUT_S = 120.0  # first load of a model from disk

# `urllib.request.urlopen` or a fake: (request, timeout=seconds) -> response context manager
Opener = Callable[..., Any]

# No proxy: the server is local, and the meeting transcript must not detour through one.
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def base_url(host: str | None) -> str:
    """OLLAMA_HOST as a URL; like Ollama, accept 'host', 'host:port' or ':port'."""
    host = (host or "").strip().rstrip("/")
    if not host:
        return DEFAULT_HOST
    if "://" in host:
        return host
    parts = urlsplit(f"//{host}")
    netloc = parts.netloc if parts.port else f"{parts.netloc}:11434"
    if netloc.startswith(":"):
        netloc = f"localhost{netloc}"
    return f"http://{netloc}{parts.path}"


JSON_ONLY = (
    '\nOutput exactly one JSON object and nothing else: {"spoken": "...", "task_title": ""}.'
)


class OllamaLLM:
    def __init__(
        self,
        *,
        fast_model: str = DEFAULT_MODEL,
        deep_model: str | None = None,
        host: str | None = None,
        fast_timeout_s: float = FAST_TIMEOUT_S,
        deep_timeout_s: float = DEEP_TIMEOUT_S,
        clock: Clock | None = None,
        opener: Opener | None = None,
    ) -> None:
        self.fast_model = fast_model
        self.deep_model = deep_model or fast_model
        self.url = base_url(host)
        self.fast_timeout_s = fast_timeout_s
        self.deep_timeout_s = deep_timeout_s
        self.clock = clock or MonotonicClock()
        self._open = opener or _DIRECT
        self.calls: list[CallRecord] = []
        self.last_raw: str | None = None  # the model's last output, for `make llm`
        # Models whose Ollama build refuses schema-constrained output (HTTP 501, seen with
        # qwen3.5 on Ollama 0.40): asked for JSON in the prompt instead, and parsed leniently.
        self.unconstrained: set[str] = set()

    @classmethod
    def from_env(cls, model: str | None = None, **kwargs: Any) -> OllamaLLM:
        """Configure from the environment and `.env`. `model` overrides both local models."""
        load_dotenv()
        fast = model or os.getenv("REDWATER_LOCAL_MODEL") or DEFAULT_MODEL
        deep = model or os.getenv("REDWATER_LOCAL_DEEP_MODEL") or fast
        return cls(fast_model=fast, deep_model=deep, host=os.getenv("OLLAMA_HOST"), **kwargs)

    @property
    def models(self) -> list[str]:
        """The distinct models in use, fast first."""
        return list(dict.fromkeys((self.fast_model, self.deep_model)))

    def respond(self, request: str, transcript: list[str]) -> Reply:
        persona = route(request)
        model = self.deep_model if persona.deep else self.fast_model
        timeout_s = self.deep_timeout_s if persona.deep else self.fast_timeout_s
        started = self.clock.now_ms()
        ok = False
        self.last_raw = None
        try:
            # The socket timeout is per read, so the total deadline is enforced separately.
            def chat() -> Any:
                try:
                    return self._http(
                        "/api/chat", self._payload(model, persona, request, transcript), timeout_s
                    )
                except RuntimeError as exc:
                    if (
                        "structured output is unavailable" not in str(exc)
                        or model in self.unconstrained
                    ):
                        raise
                    log.warning(
                        "%s refuses structured output; asking for JSON in the prompt", model
                    )
                    self.unconstrained.add(model)
                    return self._http(
                        "/api/chat", self._payload(model, persona, request, transcript), timeout_s
                    )

            data = call_with_deadline(chat, timeout_s, "ollama-call")
            self.last_raw = data["message"]["content"]
            reply = _parse(self.last_raw, request, persona)
            ok = True
        except TimeoutError:
            log.warning("Local model timed out after %.1fs (%s)", timeout_s, model)
            reply = Reply(TIMEOUT_TEXT, persona=persona.name)
        except Exception as exc:  # never crash the meeting
            log.warning("Local model failed (%s): %s: %s", model, type(exc).__name__, exc)
            reply = Reply(ERROR_TEXT, persona=persona.name)
        self.calls.append(CallRecord(persona.name, model, self.clock.now_ms() - started, ok))
        return reply

    def _payload(
        self, model: str, persona: Any, request: str, transcript: list[str]
    ) -> dict[str, Any]:
        system = persona.system_prompt
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": _prompt(request, transcript)},
            ],
            "stream": False,
            "think": False,
            "keep_alive": KEEP_ALIVE,
            "options": {"temperature": TEMPERATURE},
        }
        if model in self.unconstrained:
            payload["messages"][0]["content"] = system + JSON_ONLY
        else:
            payload["format"] = RESPONSE_SCHEMA
        return payload

    def unavailable_reason(self) -> str | None:
        """None if the server answers and every model is pulled, else why not."""
        try:
            data = self._http("/api/tags", None, STATUS_TIMEOUT_S)
            pulled = {_tagged(m["name"]) for m in data["models"]}
        except Exception as exc:
            return f"no Ollama server at {self.url} ({type(exc).__name__})"
        missing = [m for m in self.models if _tagged(m) not in pulled]
        if missing:
            return "; ".join(f"model not pulled: ollama pull {m}" for m in missing)
        return None

    def available(self) -> bool:
        return self.unavailable_reason() is None

    def warm_up(self) -> bool:
        """Load the model(s) now, so the first reply in the meeting is fast. Never raises."""
        return self._load(KEEP_ALIVE, "load")

    def unload(self) -> bool:
        """Free the memory (used between benchmark candidates). Never raises."""
        return self._load(0, "unload")

    def _load(self, keep_alive: str | int, what: str) -> bool:
        ok = True
        for model in self.models:
            payload = {"model": model, "prompt": "", "stream": False, "keep_alive": keep_alive}
            try:
                self._http("/api/generate", payload, LOAD_TIMEOUT_S)
            except Exception as exc:
                log.warning("Could not %s %s: %s: %s", what, model, type(exc).__name__, exc)
                ok = False
        return ok

    def _http(self, path: str, payload: dict[str, Any] | None, timeout_s: float) -> Any:
        """GET (no payload) or POST JSON; raise TimeoutError, or another error with the cause."""
        request = urllib.request.Request(
            f"{self.url}{path}",
            data=None if payload is None else json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with self._open(request, timeout=timeout_s) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:200]
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise TimeoutError from exc
            raise


def _tagged(name: str) -> str:
    """'llama3' and 'llama3:latest' are the same model."""
    return name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"
