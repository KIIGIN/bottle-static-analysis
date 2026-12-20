"""Regression tests for the analysis gate (independent of Bottle's suite)."""
import json
import subprocess
import sys

import pytest


def run_gate(tmp_path, before, after):
    base = tmp_path / "base.py"
    if before is not None:
        base.write_text(before)
    changed = tmp_path / "bottle.py"
    changed.write_text(after)
    output = tmp_path / "report.json"
    result = subprocess.run(
        [sys.executable, "-m", "analysis", "--base-file", base,
         "--source", changed, "--output", output],
        capture_output=True, text=True, check=False,
    )
    assert output.exists(), result.stderr
    return result.returncode, json.loads(output.read_text())


def test_gate_differentiates_existing_new_and_resolved(tmp_path):
    old = "def first():\n    return missing\n\ndef second():\n    return 1\n"
    changed = "\n" + old.replace("return 1", "return missing")
    code, report = run_gate(tmp_path, old, changed)
    assert code == 1
    assert {d["tool"] for d in report["new"]} == {"ruff", "pylint", "mypy"}
    assert {d["scope"] for d in report["new"]} == {"second"}
    assert {d["scope"] for d in report["existing"]} == {"first"}
    assert not report["resolved"]

    code, report = run_gate(tmp_path, changed, old)
    assert code == 0
    assert not report["new"]
    assert {d["scope"] for d in report["resolved"]} == {"second"}


def test_duplicate_diagnostic_is_counted_once_per_occurrence():
    from analysis.checks import compare

    d = {"tool": "ruff", "file": "bottle.py", "code": "F821", "scope": "f",
         "line": 2, "text": "print(missing)", "message": "Undefined name `missing`"}
    result = compare([d], [dict(d, line=5), dict(d, line=6)])
    assert len(result["existing"]) == 1
    assert len(result["new"]) == 1


def test_only_informational_changes_pass(tmp_path):
    code, report = run_gate(tmp_path, "x = 3\n", "import os\nx = 3\n")
    assert code == 0
    assert "F401" in {d["code"] for d in report["new"]}


def test_missing_baseline_is_not_a_clean_run(tmp_path):
    code, report = run_gate(tmp_path, None, "x = 3\n")
    assert code == 2
    assert report["error"]


@pytest.mark.parametrize("tool, status, stdout", [
    ("ruff", 2, "[]"), ("pylint", 32, "[]"), ("mypy", 2, ""),
    ("ruff", 1, "[]"), ("pylint", 2, "not json"), ("mypy", 1, ""),
])
def test_crash_or_missing_diagnostics_fails_closed(tool, status, stdout):
    from analysis.checks import parse_output

    with pytest.raises(ValueError):
        parse_output(tool, status, stdout)
