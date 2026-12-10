"""LLM benchmark: fixed Red Water requests against candidate models, ranked.

Each request goes through the product adapter (same prompt, parsing, speech guard and timeouts),
so what is scored is what the meeting would hear. Ranking: correct replies first, then p50 latency.
Cases live in `evals/llm_cases.json`. The answer checks are keyword matches: a screen for choosing
a model, not a judgement of answer quality — read the replies in the report too.
"""

from __future__ import annotations

import json
import math
import re
import statistics
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from redwater.interfaces import Reply
from redwater.llm_common import ERROR_TEXT, TIMEOUT_TEXT
from redwater.personas import route

DEFAULT_MODELS = ["qwen3.5:4b", "qwen3.5:2b", "qwen3.5:0.8b"]
# spoken length each persona's prompt asks for, in sentences (not counting the proposal)
MAX_SENTENCES = {"secretary": 2, "pm": 6}

_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Case:
    id: str
    request: str
    answer_any: list[str] | None  # the reply must contain one of these
    title_any: list[str] | None  # None = must not propose; else the title contains one of these


@dataclass
class CaseResult:
    id: str
    persona: str
    latency_ms: float
    status: str  # ok | timeout | error
    json_valid: bool
    proposal_ok: bool
    answer_ok: bool
    words: int
    too_long: bool
    reply: str
    title: str

    @property
    def correct(self) -> bool:
        return self.status == "ok" and self.json_valid and self.proposal_ok and self.answer_ok


@dataclass
class ModelResult:
    spec: str
    error: str = ""  # set if the model could not be run at all
    cases: list[CaseResult] = field(default_factory=list)

    @property
    def correct(self) -> int:
        return sum(c.correct for c in self.cases)

    @property
    def p50_ms(self) -> float:
        return statistics.median(c.latency_ms for c in self.cases) if self.cases else math.inf

    def summary(self) -> dict[str, Any]:
        return {
            "model": self.spec,
            "error": self.error,
            "correct": self.correct,
            "total": len(self.cases),
            "p50_ms": round(self.p50_ms) if self.cases else None,
            "max_ms": round(max(c.latency_ms for c in self.cases)) if self.cases else None,
            "json_valid": sum(c.json_valid for c in self.cases),
            "proposal_ok": sum(c.proposal_ok for c in self.cases),
            "avg_words": round(statistics.mean(c.words for c in self.cases)) if self.cases else 0,
            "too_long": sum(c.too_long for c in self.cases),
        }


def load_cases(path: Path) -> tuple[list[str], list[Case]]:
    data = json.loads(path.read_text())
    return data["transcript"], [Case(**case) for case in data["cases"]]


def _valid_json(raw: str | None) -> bool:
    try:
        data = json.loads(raw or "")
        return isinstance(data["spoken"], str) and isinstance(data["task_title"], str)
    except (ValueError, KeyError, TypeError):
        return False


def _contains(text: str, options: list[str]) -> bool:
    text = text.lower().replace("’", "'")
    return any(option in text for option in options)


def score(case: Case, reply: Reply, raw: str | None, latency_ms: float, ok: bool) -> CaseResult:
    persona = route(case.request).name
    status = "ok" if ok else ("timeout" if reply.text == TIMEOUT_TEXT else "error")
    title = str(reply.action.args.get("title", "")) if reply.action else ""
    # length and content of the model's own words, without the proposal sentence code appends
    spoken = reply.text.split("I can create a task:")[0].strip()
    if reply.text in (TIMEOUT_TEXT, ERROR_TEXT):
        spoken = ""
    if case.title_any is None:
        proposal_ok = ok and reply.action is None
    else:
        proposal_ok = ok and reply.action is not None and _contains(title, case.title_any)
    answer_ok = ok and (case.answer_any is None or _contains(spoken, case.answer_any))
    sentences = len([s for s in _SENTENCE_END_RE.split(spoken) if s])
    return CaseResult(
        id=case.id,
        persona=persona,
        latency_ms=latency_ms,
        status=status,
        json_valid=_valid_json(raw),
        proposal_ok=proposal_ok,
        answer_ok=answer_ok,
        words=len(spoken.split()),
        too_long=sentences > MAX_SENTENCES[persona],
        reply=reply.text,
        title=title,
    )


def run_model(
    spec: str, transcript: list[str], cases: list[Case], factory: Callable[[str], Any]
) -> ModelResult:
    """`factory(spec)` returns a warmed-up adapter, or raises saying why it cannot."""
    result = ModelResult(spec)
    llm = None
    try:
        llm = factory(spec)
        for case in cases:
            reply = llm.respond(case.request, list(transcript))
            call = llm.calls[-1]
            result.cases.append(score(case, reply, llm.last_raw, call.latency_ms, call.ok))
        if all(c.status != "ok" for c in result.cases):
            result.error = "every request failed (see the log above)"
    except Exception as err:  # a missing model or key must not stop the benchmark
        result.error = f"{type(err).__name__}: {err}"[:200]
    finally:
        if hasattr(llm, "unload"):
            llm.unload()  # so the next candidate has the memory to itself
    return result


def rank(results: list[ModelResult]) -> list[ModelResult]:
    ran = [r for r in results if not r.error]
    failed = [r for r in results if r.error]
    return sorted(ran, key=lambda r: (-r.correct, r.p50_ms)) + failed


def render(results: list[ModelResult]) -> str:
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    lines = [
        "# LLM benchmark",
        "",
        f"- **When:** {stamp}",
        "- **Ranking:** correct replies (usable JSON, right proposal, right answer), "
        "then p50 latency.",
        "",
        "| Rank | Model | Correct | p50 | Max | JSON valid | Proposal right | Avg words "
        "| Too long |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(results, 1):
        if r.error:
            lines.append(f"| – | `{r.spec}` | failed: {r.error} | | | | | | |")
            continue
        s = r.summary()
        lines.append(
            f"| {i} | `{r.spec}` | {s['correct']}/{s['total']} | {s['p50_ms']} ms "
            f"| {s['max_ms']} ms | {s['json_valid']}/{s['total']} "
            f"| {s['proposal_ok']}/{s['total']} | {s['avg_words']} | {s['too_long']} |"
        )
    lines += ["", "## Replies", ""]
    for r in results:
        if not r.cases:
            continue
        lines += [f"### {r.spec}", ""]
        for c in r.cases:
            mark = "✅" if c.correct else "❌"
            title = f" [task: {c.title}]" if c.title else ""
            lines.append(
                f"- {mark} `{c.id}` ({c.persona}, {c.latency_ms:.0f} ms, {c.status}): "
                f"{c.reply}{title}"
            )
        lines.append("")
    return "\n".join(lines)


def benchmark(
    specs: list[str], cases_path: Path, report_dir: Path, factory: Callable[[str], Any]
) -> list[ModelResult]:
    transcript, cases = load_cases(cases_path)
    results = rank([run_model(spec, transcript, cases, factory) for spec in specs])
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "llm-latest.md").write_text(render(results))
    payload = [
        {**r.summary(), "cases": [{**asdict(c), "correct": c.correct} for c in r.cases]}
        for r in results
    ]
    (report_dir / "llm-latest.json").write_text(json.dumps(payload, indent=2) + "\n")
    return results
