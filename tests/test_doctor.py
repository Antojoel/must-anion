"""Doctor (P23): suggestions per kind of machine, .env merging, and the report. No real probing."""

from __future__ import annotations

import pytest

from redwater import doctor
from redwater.doctor import Machine, merge_env, problems, suggest


def machine(**kw) -> Machine:
    base = dict(
        os="linux",
        arch="x86_64",
        cores=8,
        ram_gb=16.0,
        ollama_installed=True,
        ollama_running=True,
        ollama_models=["qwen3.5:4b"],
        inputs=1,
        outputs=1,
    )
    base.update(kw)
    return Machine(**base)


def as_dict(m: Machine) -> dict[str, str]:
    return {s.key: s.value for s in suggest(m)}


@pytest.mark.parametrize(
    "m, expect",
    [
        # Windows/Linux PC with an NVIDIA card: CUDA speech-to-text, best model
        (
            machine(os="windows", nvidia_gpus=1, ram_gb=32),
            {
                "REDWATER_STT_DEVICE": "cuda",
                "REDWATER_LOCAL_MODEL": "qwen3.5:4b",
                "REDWATER_TTS_ENGINE": "kokoro",
            },
        ),
        # Apple Silicon Mac: automatic device (the measured default)
        (
            machine(os="macos", arch="arm64", apple_silicon=True, ram_gb=16),
            {"REDWATER_STT_DEVICE": "", "REDWATER_STT_MODEL": "small.en"},
        ),
        # 8 GB laptop, no GPU: the 2B model, CPU speech-to-text
        (
            machine(ram_gb=8, cores=8),
            {
                "REDWATER_LOCAL_MODEL": "qwen3.5:2b",
                "REDWATER_STT_DEVICE": "cpu",
                "REDWATER_STT_MODEL": "small.en",
            },
        ),
        # Raspberry Pi: smallest pieces everywhere
        (
            machine(arch="aarch64", raspberry_pi=True, cores=4, ram_gb=4),
            {
                "REDWATER_LOCAL_MODEL": "qwen3.5:0.8b",
                "REDWATER_STT_MODEL": "base.en",
                "REDWATER_TTS_ENGINE": "piper",
            },
        ),
        # old dual-core: Piper and the small STT model
        (
            machine(cores=2, ram_gb=8),
            {"REDWATER_STT_MODEL": "base.en", "REDWATER_TTS_ENGINE": "piper"},
        ),
    ],
)
def test_suggestions_fit_the_machine(m: Machine, expect: dict[str, str]) -> None:
    got = as_dict(m)
    for key, value in expect.items():
        assert got[key] == value, key
    assert all(s.why for s in suggest(m))  # every suggestion says why


@pytest.mark.parametrize(
    "os_name, command",
    [
        ("macos", "brew install ollama"),
        ("linux", "ollama.com/install.sh"),
        ("windows", "winget install Ollama.Ollama"),
    ],
)
def test_missing_ollama_gives_the_command_for_this_os(os_name: str, command: str) -> None:
    todo = problems(machine(os=os_name, ollama_installed=False, ollama_running=False), "qwen3.5:4b")
    assert any(command in p for p in todo)


def test_other_problems_are_named_with_a_fix() -> None:
    assert any("ollama pull qwen3.5:2b" in p for p in problems(machine(), "qwen3.5:2b"))
    assert any(
        "libportaudio2" in p
        for p in problems(machine(inputs=None, outputs=None, audio_error="x"), "qwen3.5:4b")
    )
    assert any("--text" in p for p in problems(machine(inputs=0), "qwen3.5:4b"))
    assert problems(machine(), "qwen3.5:4b") == []


def test_merge_env_fills_empty_keys_and_keeps_the_rest() -> None:
    text = "# comment\nGEMINI_API_KEY=secret\nREDWATER_LOCAL_MODEL=\nREDWATER_TTS_ENGINE=piper\n"
    new, changed, kept = merge_env(
        text,
        {
            "REDWATER_LOCAL_MODEL": "qwen3.5:2b",
            "REDWATER_TTS_ENGINE": "kokoro",
            "REDWATER_STT_MODEL": "base.en",
            "REDWATER_STT_DEVICE": "",
        },
    )
    assert "GEMINI_API_KEY=secret" in new and "# comment" in new  # never touched
    assert "REDWATER_LOCAL_MODEL=qwen3.5:2b" in new
    assert "REDWATER_TTS_ENGINE=piper" in new and kept == ["REDWATER_TTS_ENGINE"]  # user's value
    assert "REDWATER_STT_MODEL=base.en" in new  # appended
    assert "REDWATER_STT_DEVICE" not in new  # empty = automatic: nothing to write
    assert set(changed) == {"REDWATER_LOCAL_MODEL", "REDWATER_STT_MODEL"}


def test_merge_env_force_replaces_set_values_but_not_secrets() -> None:
    new, changed, _ = merge_env(
        "GEMINI_API_KEY=secret\nREDWATER_TTS_ENGINE=piper\n",
        {"REDWATER_TTS_ENGINE": "kokoro"},
        force=True,
    )
    assert "REDWATER_TTS_ENGINE=kokoro" in new and "GEMINI_API_KEY=secret" in new
    assert changed == ["REDWATER_TTS_ENGINE"]


def test_apply_writes_env_without_pulling_when_ollama_is_down(tmp_path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=k\n")
    ran = []
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: ran.append(a))
    m = machine(ram_gb=8, ollama_running=False, ollama_models=[])
    doctor.apply(m, suggest(m), env, force=False)
    assert "REDWATER_LOCAL_MODEL=qwen3.5:2b" in env.read_text()
    assert "GEMINI_API_KEY=k" in env.read_text()
    assert ran == []  # nothing pulled, nothing installed


def test_apply_pulls_the_suggested_model_when_ollama_runs(tmp_path, monkeypatch) -> None:
    ran = []
    monkeypatch.setattr(doctor.subprocess, "run", lambda cmd, **k: ran.append(cmd))
    monkeypatch.setattr(doctor.shutil, "which", lambda name: "/usr/bin/ollama")
    m = machine(ram_gb=8, ollama_models=["qwen3.5:4b"])
    doctor.apply(m, suggest(m), tmp_path / ".env", force=False)
    assert ran == [["ollama", "pull", "qwen3.5:2b"]]


def test_report_and_detect_run_on_this_machine() -> None:
    m = doctor.detect()  # real probes: must not crash whatever is (not) installed
    text = doctor.report(m, suggest(m))
    assert "Suggested settings:" in text and m.os in text


def test_first_apply_replaces_template_defaults(tmp_path, monkeypatch) -> None:
    # Review P23 #1: with no .env yet, the template's small.en must not count as the user's value.
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: None)
    env = tmp_path / ".env"
    pi = machine(arch="aarch64", raspberry_pi=True, cores=4, ram_gb=4, ollama_running=False)
    doctor.apply(pi, suggest(pi), env, force=False)
    text = env.read_text()
    assert "REDWATER_STT_MODEL=base.en" in text and "REDWATER_TTS_ENGINE=piper" in text
    assert "GEMINI_API_KEY=" in text  # the rest of the template is kept, empty


def test_windows_ram_probe_and_kill_use_windows_calls(monkeypatch) -> None:
    # Windows branches, run with a faked platform (no Windows machine in the loop).
    import importlib.util
    import sys
    import types

    monkeypatch.setattr(sys, "platform", "win32")
    calls = []

    class Kernel:
        def GlobalMemoryStatusEx(self, ref):  # noqa: N802 (Windows API name)
            ref._obj.total = 16 * 2**30
            calls.append("mem")

    monkeypatch.setattr("ctypes.windll", types.SimpleNamespace(kernel32=Kernel()), raising=False)
    assert round(doctor._ram_gb()) == 16 and calls == ["mem"]

    script = doctor.ROOT / "scripts" / "check.py"
    spec = importlib.util.spec_from_file_location("check_win", script)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["check_win"] = mod
    spec.loader.exec_module(mod)
    ran = []
    monkeypatch.setattr(mod.subprocess, "run", lambda cmd, **k: ran.append(cmd))
    mod.kill_tree(1234)
    assert ran == [["taskkill", "/F", "/T", "/PID", "1234"]]
