"""The `make llm` benchmark with scripted models: offline."""

import json
from pathlib import Path

from redwater import llm_bench
from redwater.llm_common import ERROR_TEXT, CallRecord, _parse
from redwater.personas import route
from redwater.speech_guard import asks_for_task

CASES = Path(__file__).resolve().parents[1] / "evals" / "llm_cases.json"


class ScriptedLLM:
    """Answers each fixture request from a table, through the real parsing."""

    def __init__(self, table, latency_ms=100.0):
        self.table = table
        self.latency_ms = latency_ms
        self.calls: list[CallRecord] = []
        self.last_raw = None
        self.unloaded = False

    def respond(self, request, transcript):
        persona = route(request)
        self.last_raw = self.table[request]
        try:
            reply, ok = _parse(self.last_raw, request, persona), True
        except ValueError:
            reply, ok = llm_bench.Reply(ERROR_TEXT), False
        self.calls.append(CallRecord(persona.name, "m", self.latency_ms, ok))
        return reply

    def unload(self):
        self.unloaded = True


def perfect_table():
    _, cases = llm_bench.load_cases(CASES)
    return {
        c.request: json.dumps(
            {
                "spoken": f"It is {c.answer_any[0]}." if c.answer_any else "Sure.",
                "task_title": c.title_any[0] if c.title_any else "",
            }
        )
        for c in cases
    }


def test_fixture_is_consistent_with_the_task_gate():
    """A case that expects a proposal must be one the product would let through."""
    _, cases = llm_bench.load_cases(CASES)

    assert len(cases) == 12 and len({c.id for c in cases}) == 12
    assert all(asks_for_task(c.request) for c in cases if c.title_any)
    assert sum(route(c.request).deep for c in cases) == 2


def test_ranks_by_correctness_then_latency_and_survives_failures(tmp_path):
    wrong = dict.fromkeys(perfect_table(), "not json")
    wrong["when do we ship the beta?"] = json.dumps({"spoken": "Friday.", "task_title": ""})
    models = {
        "slow-good": ScriptedLLM(perfect_table(), latency_ms=900),
        "fast-good": ScriptedLLM(perfect_table(), latency_ms=100),
        "fast-bad": ScriptedLLM(wrong, latency_ms=1),
    }

    def factory(spec):
        if spec == "missing":
            raise RuntimeError("model not pulled")
        return models[spec]

    results = llm_bench.benchmark(
        ["missing", "fast-bad", "slow-good", "fast-good"], CASES, tmp_path, factory
    )

    assert [r.spec for r in results] == ["fast-good", "slow-good", "fast-bad", "missing"]
    assert results[0].correct == 12 and results[2].correct == 1
    assert all(m.unloaded for m in models.values())
    report = (tmp_path / "llm-latest.md").read_text()
    assert "failed: RuntimeError: model not pulled" in report
    data = json.loads((tmp_path / "llm-latest.json").read_text())
    assert data[0]["p50_ms"] == 100 and data[0]["json_valid"] == 12
    assert data[2]["json_valid"] == 1


def test_a_model_that_fails_every_request_is_not_ranked(tmp_path):
    broken = ScriptedLLM(dict.fromkeys(perfect_table(), "not json"))

    (result,) = llm_bench.benchmark(["broken"], CASES, tmp_path, lambda spec: broken)

    assert "every request failed" in result.error


def test_a_crash_mid_run_is_recorded_not_raised(tmp_path):
    broken = ScriptedLLM({})  # KeyError on the first request

    (result,) = llm_bench.benchmark(["broken"], CASES, tmp_path, lambda spec: broken)

    assert "KeyError" in result.error and broken.unloaded


def test_scoring_proposals():
    _, cases = llm_bench.load_cases(CASES)
    case = next(c for c in cases if c.id == "task-login-bug")
    persona = route(case.request)

    def result(title):
        raw = json.dumps({"spoken": "Sure.", "task_title": title})
        return llm_bench.score(case, _parse(raw, case.request, persona), raw, 5, True)

    assert result("Fix the login bug").proposal_ok
    assert not result("Do the thing").proposal_ok  # title says nothing about the request
    assert not result("").proposal_ok
