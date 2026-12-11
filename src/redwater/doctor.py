"""Red Water doctor: check this machine, suggest settings, apply them (P23).

    uv run python -m redwater.doctor            # what it found + what it suggests, and why
    uv run python -m redwater.doctor --apply    # also write them to .env and pull the model

Works on macOS, Linux (incl. Raspberry Pi) and Windows; CPU, NVIDIA (CUDA) or Apple Silicon.
It never installs system software: for anything missing it prints the command for this OS.
`--apply` writes only the suggested non-secret keys to `.env`, keeps every value already set
(use `--force` to replace them) and never touches API keys.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS = ("qwen3.5:4b", "qwen3.5:2b", "qwen3.5:0.8b")  # ranked by `make llm` (ADR 0013)


@dataclass
class Machine:
    os: str  # "macos" | "linux" | "windows"
    arch: str
    cores: int
    ram_gb: float
    nvidia_gpus: int = 0
    apple_silicon: bool = False
    raspberry_pi: bool = False
    ollama_installed: bool = False
    ollama_running: bool = False
    ollama_models: list[str] = field(default_factory=list)
    inputs: int | None = None  # None: audio library unavailable
    outputs: int | None = None
    audio_error: str = ""


@dataclass
class Suggestion:
    key: str  # .env key
    value: str
    why: str


# ---------- detection (each probe fails soft: a missing piece is a finding, not a crash)


def _ram_gb() -> float:
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("load", ctypes.c_ulong),
                    ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong),
                    ("total_page", ctypes.c_ulonglong),
                    ("avail_page", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong),
                    ("avail_virtual", ctypes.c_ulonglong),
                    ("avail_ext", ctypes.c_ulonglong),
                ]

            status = Status()
            status.length = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
            return status.total / 2**30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except (OSError, ValueError, AttributeError):
        return 0.0


def _nvidia_gpus() -> int:
    try:
        import ctranslate2  # comes with faster-whisper; its CUDA build is what STT would use

        return int(ctranslate2.get_cuda_device_count())
    except Exception:
        return 0


def _raspberry_pi() -> bool:
    try:
        return "raspberry pi" in Path("/proc/device-tree/model").read_text().lower()
    except OSError:
        return False


def _ollama() -> tuple[bool, bool, list[str]]:
    installed = shutil.which("ollama") is not None
    host = os.getenv("OLLAMA_HOST") or "http://localhost:11434"
    if not host.startswith("http"):
        host = "http://" + host
    try:
        with urllib.request.urlopen(host.rstrip("/") + "/api/tags", timeout=2) as r:
            models = [m["name"] for m in json.load(r).get("models", [])]
        return installed, True, models
    except Exception:
        return installed, False, []


def _audio() -> tuple[int | None, int | None, str]:
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        ins = sum(1 for d in devices if d["max_input_channels"] > 0)
        outs = sum(1 for d in devices if d["max_output_channels"] > 0)
        return ins, outs, ""
    except Exception as err:  # e.g. PortAudio missing on Linux
        return None, None, str(err).splitlines()[0][:120]


def detect() -> Machine:
    system = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")
    arch = platform.machine().lower()
    installed, running, models = _ollama()
    ins, outs, audio_error = _audio()
    return Machine(
        os=system,
        arch=arch,
        cores=os.cpu_count() or 1,
        ram_gb=round(_ram_gb(), 1),
        nvidia_gpus=_nvidia_gpus(),
        apple_silicon=system == "macos" and arch in ("arm64", "aarch64"),
        raspberry_pi=system == "linux" and _raspberry_pi(),
        ollama_installed=installed or running,
        ollama_running=running,
        ollama_models=models,
        inputs=ins,
        outputs=outs,
        audio_error=audio_error,
    )


# ---------- suggestions (pure: tested with fake machines)


def suggest(m: Machine) -> list[Suggestion]:
    out: list[Suggestion] = []

    def add(key: str, value: str, why: str) -> None:
        out.append(Suggestion(key, value, why))

    ram = f"{m.ram_gb:.0f} GB RAM"
    # Language model: the best one that fits in memory next to speech-to-text and the voice.
    if m.ram_gb >= 12:
        add("REDWATER_LOCAL_MODEL", MODELS[0], f"{ram}: the best-ranked model fits (make llm)")
    elif m.ram_gb >= 6:
        add("REDWATER_LOCAL_MODEL", MODELS[1], f"{ram}: the 2B model leaves room for speech")
    else:
        add("REDWATER_LOCAL_MODEL", MODELS[2], f"{ram}: only the smallest fits; add GEMINI_API_KEY")
    # Speech-to-text device and size.
    if m.nvidia_gpus:
        add(
            "REDWATER_STT_DEVICE", "cuda", f"{m.nvidia_gpus} NVIDIA GPU(s) usable by faster-whisper"
        )
        add("REDWATER_STT_MODEL", "small.en", "GPU: the most accurate model measured is fast here")
    elif m.apple_silicon:
        add("REDWATER_STT_DEVICE", "", "Apple Silicon: automatic (the measured default)")
        add("REDWATER_STT_MODEL", "small.en", "Apple Silicon: ~0.3 s per utterance (make asr)")
    elif m.cores >= 8 and m.ram_gb >= 8 and not m.raspberry_pi:
        add("REDWATER_STT_DEVICE", "cpu", "no usable GPU: CPU, int8")
        add("REDWATER_STT_MODEL", "small.en", f"{m.cores} cores: small.en stays real-time on CPU")
    else:
        pi = " (Raspberry Pi)" if m.raspberry_pi else ""
        add("REDWATER_STT_DEVICE", "cpu", "no usable GPU: CPU, int8")
        add("REDWATER_STT_MODEL", "base.en", f"{m.cores} cores{pi}: the smaller model keeps up")
    # Voice.
    if m.raspberry_pi or m.cores < 4:
        add("REDWATER_TTS_ENGINE", "piper", "slow CPU: Piper is the fastest voice")
    else:
        add("REDWATER_TTS_ENGINE", "kokoro", "natural voice; fast enough on this CPU")
    return out


def problems(m: Machine, model: str) -> list[str]:
    """What is missing, with the command to fix it on this OS (never run automatically)."""
    out = []
    if not m.ollama_installed:
        cmd = {
            "macos": "brew install ollama   (or the app from https://ollama.com/download)",
            "linux": "curl -fsSL https://ollama.com/install.sh | sh",
            "windows": "winget install Ollama.Ollama",
        }[m.os]
        out.append(f"Ollama is not installed: {cmd}")
    elif not m.ollama_running:
        out.append("Ollama is installed but not running: start the Ollama app, or `ollama serve`")
    elif model not in m.ollama_models:
        out.append(f"Model {model} is not pulled yet: ollama pull {model}   (--apply does this)")
    if m.inputs is None:
        fix = "sudo apt install libportaudio2" if m.os == "linux" else "reinstall: uv sync"
        out.append(f"Audio library not available ({m.audio_error}): {fix}")
    elif m.inputs == 0:
        out.append("No microphone found: plug one in, or run with --text (type the meeting)")
    elif m.outputs == 0:
        out.append("No speaker found: plug one in, or run with --mute (replies on screen)")
    if m.ram_gb and m.ram_gb < 4:
        out.append(
            f"Only {m.ram_gb:.0f} GB RAM: expect slow replies; GEMINI_API_KEY as a fallback helps"
        )
    return out


# ---------- applying


def merge_env(
    text: str, values: dict[str, str], force: bool = False
) -> tuple[str, list[str], list[str]]:
    """New .env text with `values` filled in. Keeps every key already set unless `force`; never
    touches keys not in `values`. Returns (text, changed keys, kept keys)."""
    lines = text.splitlines()
    changed, kept, seen = [], [], set()
    for i, line in enumerate(lines):
        key, sep, current = line.partition("=")
        key = key.strip()
        if not sep or key.startswith("#") or key not in values:
            continue
        seen.add(key)
        if current.strip() and not force:
            kept.append(key)
            continue
        if current.strip() != values[key]:
            lines[i] = f"{key}={values[key]}"
            changed.append(key)
    for key, value in values.items():
        if key not in seen and value:
            lines.append(f"{key}={value}")
            changed.append(key)
    return "\n".join(lines) + "\n", changed, kept


def apply(m: Machine, suggestions: list[Suggestion], env_path: Path, force: bool) -> None:
    values = {s.key: s.value for s in suggestions}
    if env_path.exists():
        new, changed, kept = merge_env(env_path.read_text(), values, force)
    else:
        # First run: start from the documented template, but its defaults are not the user's
        # values, so the suggestions replace them (review P23 #1).
        template = ROOT / ".env.example"
        text = template.read_text() if template.exists() else ""
        new, changed, kept = merge_env(text, values, force=True)
    env_path.write_text(new)
    print(
        f"\nWrote {env_path.name}: set {', '.join(changed) or 'nothing'}"
        + (f"; kept your values for {', '.join(kept)} (--force replaces them)" if kept else "")
    )
    model = next(s.value for s in suggestions if s.key == "REDWATER_LOCAL_MODEL")
    if m.ollama_running and model not in m.ollama_models and shutil.which("ollama"):
        print(f"Pulling {model} with Ollama ...", flush=True)
        subprocess.run(["ollama", "pull", model], check=False)


def report(m: Machine, suggestions: list[Suggestion]) -> str:
    if m.nvidia_gpus:
        gpu = f"{m.nvidia_gpus} NVIDIA (CUDA)"
    else:
        gpu = "Apple Silicon" if m.apple_silicon else "none usable"
    if m.inputs is not None:
        audio = f"{m.inputs} input(s), {m.outputs} output(s)"
    else:
        audio = f"unavailable ({m.audio_error})"
    if m.ollama_running:
        ollama = "running, models: " + (", ".join(m.ollama_models) or "none")
    else:
        ollama = "installed, not running" if m.ollama_installed else "not installed"
    pi = " (Raspberry Pi)" if m.raspberry_pi else ""
    lines = [
        "Red Water doctor",
        "",
        f"  System   {m.os} {m.arch}{pi}, {m.cores} cores, {m.ram_gb:.0f} GB RAM",
        f"  GPU      {gpu}",
        f"  Ollama   {ollama}",
        f"  Audio    {audio}",
        "",
        "Suggested settings:",
    ]
    for s in suggestions:
        lines.append(f"  {s.key}={s.value or '(auto)'}   # {s.why}")
    model = next(s.value for s in suggestions if s.key == "REDWATER_LOCAL_MODEL")
    todo = problems(m, model)
    lines += ["", "To fix:" if todo else "Ready: run `make run` (or `uv run python -m redwater`)."]
    lines += [f"  - {p}" for p in todo]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="redwater.doctor", description=__doc__.splitlines()[0])
    parser.add_argument(
        "--apply", action="store_true", help="write suggestions to .env, pull the model"
    )
    parser.add_argument(
        "--force", action="store_true", help="with --apply: replace values already set"
    )
    parser.add_argument("--env", default=str(ROOT / ".env"), help="the .env file to write")
    args = parser.parse_args(argv)
    machine = detect()
    suggestions = suggest(machine)
    print(report(machine, suggestions))
    if args.apply:
        apply(machine, suggestions, Path(args.env), args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
