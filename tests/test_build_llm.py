"""Which model `python -m redwater` uses. Offline: availability and warm-up are faked."""

import pytest

from redwater import __main__, gemini_llm, ollama_llm
from redwater.fakes import FakeLLM
from redwater.gemini_llm import GeminiLLM
from redwater.llm_common import FallbackLLM
from redwater.ollama_llm import OllamaLLM


@pytest.fixture
def setup(monkeypatch):
    """No real .env, key or Ollama. Returns a function to choose what is there."""
    for module in (ollama_llm, gemini_llm):
        monkeypatch.setattr(module, "load_dotenv", lambda: None)
    for name in ("GEMINI_API_KEY", "REDWATER_LOCAL_MODEL", "REDWATER_LOCAL_DEEP_MODEL"):
        monkeypatch.delenv(name, raising=False)
    warmed: list[list[str]] = []

    def choose(*, local: bool, key: bool, warm: bool = True):
        reason = None if local else "model not pulled"
        monkeypatch.setattr(OllamaLLM, "unavailable_reason", lambda self: reason)
        monkeypatch.setattr(OllamaLLM, "warm_up", lambda self: warmed.append(self.models) or warm)
        if key:
            monkeypatch.setenv("GEMINI_API_KEY", "test-key")
        return warmed

    return choose


def test_local_first_with_gemini_fallback(setup):
    warmed = setup(local=True, key=True)

    llm, name = __main__.build_llm(offline=False)

    assert isinstance(llm, FallbackLLM)
    assert isinstance(llm.primary, OllamaLLM) and isinstance(llm.fallback, GeminiLLM)
    assert name == "local qwen3.5:4b (fallback: Gemini gemini-3.5-flash-lite)"
    assert warmed == [["qwen3.5:4b"]]


def test_local_without_a_key_has_no_fallback(setup):
    setup(local=True, key=False)

    llm, name = __main__.build_llm(offline=False)

    assert isinstance(llm, OllamaLLM)
    assert "no fallback" in name


def test_gemini_alone_without_a_local_model(setup, capsys):
    warmed = setup(local=False, key=True)

    llm, name = __main__.build_llm(offline=False)

    assert isinstance(llm, GeminiLLM) and name == "Gemini gemini-3.5-flash-lite"
    assert warmed == [] and "model not pulled" in capsys.readouterr().out


def test_nothing_available_uses_the_scripted_model(setup):
    setup(local=False, key=False)

    llm, name = __main__.build_llm(offline=False)

    assert isinstance(llm, FakeLLM) and "scripted offline model" in name


def test_offline_never_touches_a_model(setup, monkeypatch):
    setup(local=True, key=True)
    monkeypatch.setattr(OllamaLLM, "from_env", lambda *a: pytest.fail("looked for Ollama"))

    llm, name = __main__.build_llm(offline=True)

    assert isinstance(llm, FakeLLM) and name == "scripted offline model (--offline)"


def test_model_flag_overrides_the_local_model(setup, monkeypatch):
    setup(local=True, key=False)
    monkeypatch.setenv("REDWATER_LOCAL_DEEP_MODEL", "env-deep")

    llm, _ = __main__.build_llm(offline=False, model="qwen3.5:4b")

    assert llm.models == ["qwen3.5:4b"]


def test_a_failed_warm_up_is_reported_but_not_fatal(setup, capsys):
    setup(local=True, key=True, warm=False)

    llm, _ = __main__.build_llm(offline=False)

    assert isinstance(llm, FallbackLLM)
    assert "did not load" in capsys.readouterr().out
