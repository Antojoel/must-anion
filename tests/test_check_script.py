"""Tests for scripts/check.py, the `make check` gate (task E4)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check.py"
spec = importlib.util.spec_from_file_location("check", SCRIPT)
check = importlib.util.module_from_spec(spec)
sys.modules["check"] = check  # dataclasses need the module registered
spec.loader.exec_module(check)

PY = sys.executable


def pytest_step(name: str, tests_dir: Path) -> check.Step:
    return check.Step(
        name, [PY, "-m", "pytest", str(tests_dir), "-q", "-p", "no:cacheprovider"], junit=True
    )


def write_tests(folder: Path, body: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "test_sample.py").write_text(body)
    return folder


def test_passing_run_writes_both_reports(tmp_path: Path) -> None:
    tests = write_tests(tmp_path / "t", "def test_a():\n    pass\n\ndef test_b():\n    pass\n")
    steps = [check.Step("lint", [PY, "-c", "pass"]), pytest_step("tests", tests)]

    passed, out = check.run_check(steps, tmp_path, tmp_path / "reports")

    assert passed
    report = json.loads((tmp_path / "reports" / "check-latest.json").read_text())
    assert report["passed"] is True
    assert {"branch", "commit", "dirty"} <= report["git"].keys()
    assert [s["name"] for s in report["steps"]] == ["lint", "tests"]
    assert report["steps"][1]["counts"] == {"passed": 2, "failed": 0, "skipped": 0}
    md = (tmp_path / "reports" / "check-latest.md").read_text()
    assert "✅ PASSED" in md and "| tests | ✅ PASS |" in md and "2 passed" in md


def test_failing_step_does_not_stop_later_steps(tmp_path: Path) -> None:
    tests = write_tests(tmp_path / "t", "def test_ok():\n    pass\n")
    steps = [
        check.Step("lint", [PY, "-c", "import sys; print('E501 too long'); sys.exit(1)"]),
        pytest_step("tests", tests),
    ]

    passed, out = check.run_check(steps, tmp_path, tmp_path / "reports")

    assert not passed
    results = out["report"]["steps"]
    assert [r["passed"] for r in results] == [False, True]  # tests still ran
    assert "E501 too long" in results[0]["output_tail"]
    assert "❌ FAILED" in out["markdown"] and "## ❌ lint" in out["markdown"]


def test_failing_test_names_are_reported(tmp_path: Path) -> None:
    body = (
        "import pytest\n\n"
        "def test_good():\n    pass\n\n"
        "def test_broken():\n    assert 1 == 2\n\n"
        "@pytest.mark.skip\ndef test_later():\n    pass\n"
    )
    tests = write_tests(tmp_path / "t", body)

    passed, out = check.run_check([pytest_step("tests", tests)], tmp_path, tmp_path / "reports")

    assert not passed
    step = out["report"]["steps"][0]
    assert step["counts"] == {"passed": 1, "failed": 1, "skipped": 1}
    assert len(step["failures"]) == 1 and step["failures"][0].endswith("::test_broken")
    assert "test_broken" in out["markdown"]


def test_main_exit_code_follows_result(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(check, "REPORT_DIR", tmp_path / "reports")
    monkeypatch.setattr(check, "ROOT", tmp_path)
    monkeypatch.setattr(check, "default_steps", lambda: [check.Step("x", [PY, "-c", "pass"])])
    assert check.main() == 0
    monkeypatch.setattr(
        check, "default_steps", lambda: [check.Step("x", [PY, "-c", "raise SystemExit(3)"])]
    )
    assert check.main() == 1


# ---- E11: hardening before the overnight run (review E4 #1-4) ----


def test_hanging_step_fails_with_timeout_and_later_steps_still_run(tmp_path: Path) -> None:
    hang = check.Step("hang", [sys.executable, "-c", "import time; time.sleep(30)"])
    ok = check.Step("ok", [sys.executable, "-c", "pass"])
    passed, out = check.run_check_with_timeout([hang, ok], tmp_path, tmp_path / "r", 1)
    steps = {s["name"]: s for s in out["report"]["steps"]}
    assert not passed
    assert not steps["hang"]["passed"] and "TIMED OUT" in steps["hang"]["output_tail"]
    assert steps["hang"]["duration_s"] < 10
    assert steps["ok"]["passed"]


def test_missing_executable_is_a_failed_step_not_a_crash(tmp_path: Path) -> None:
    gone = check.Step("gone", ["/no/such/program-xyz"])
    passed, out = check.run_check([gone], tmp_path, tmp_path / "r")
    assert not passed and "could not run step" in out["report"]["steps"][0]["output_tail"]
    assert (tmp_path / "r" / "check-latest.json").exists()


def test_old_report_is_removed_before_a_run(tmp_path: Path, monkeypatch) -> None:
    report_dir = tmp_path / "r"
    report_dir.mkdir()
    (report_dir / "check-latest.json").write_text('{"passed": true}')

    def crash(step, cwd, timeout_s=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(check, "run_step", crash)
    with pytest.raises(KeyboardInterrupt):
        check.run_check([check.Step("x", ["true"])], tmp_path, report_dir)
    assert not (report_dir / "check-latest.json").exists()  # no stale PASS left behind


def test_failure_ids_are_pasteable_pytest_node_ids() -> None:
    assert check._node_id("tests.test_app", "test_x[a-b]") == "tests/test_app.py::test_x[a-b]"
    assert check._node_id("tests.test_web.TestUI", "test_y") == "tests/test_web.py::TestUI::test_y"


def test_timeout_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("REDWATER_CHECK_TIMEOUT", "42")
    assert check.step_timeout() == 42
    monkeypatch.setenv("REDWATER_CHECK_TIMEOUT", "soon")
    assert check.step_timeout() == check.DEFAULT_STEP_TIMEOUT_S
