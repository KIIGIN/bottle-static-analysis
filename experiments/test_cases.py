"""Validate the experimental controls independently of the quality gate."""
import subprocess
from collections import Counter

import pytest


def test_controlled_edits_are_isolated():
    from analysis.__main__ import RELEASE
    from experiments.cases import CASES, mutate

    source = subprocess.check_output(["git", "show", f"{RELEASE}:bottle.py"], text=True)
    assert Counter(case.key[0] for case in CASES) == {"V": 3, "L": 3, "T": 3, "A": 3}
    assert len({case.key for case in CASES}) == 12
    for case in CASES:
        changed = mutate(source, case)
        before, after = source.splitlines(), changed.splitlines()
        assert len(before) == len(after)
        edits = [i for i, (a, b) in enumerate(zip(before, after), 1) if a != b]
        assert edits == [case.line]
        compile(changed, "bottle.py", "exec")
        with pytest.raises(ValueError):
            mutate(changed, case)


def test_infrastructure_failure_is_not_detection():
    from experiments.run import test_outcome

    assert test_outcome(0, "12 passed in 1s") == "pass"
    assert test_outcome(1, "1 failed, 11 passed in 1s") == "fail"
    for code in (2, 3, 4, 5):
        with pytest.raises(RuntimeError):
            test_outcome(code, "collection failed")


def test_benchmark_uses_paired_runs_and_medians():
    from experiments.benchmark import summarize

    pairs = [
        {"tests_only": old, "parallel": new, "tool_seconds": {"ruff": tool},
         "base_seconds": {"ruff": base}}
        for old, new, tool, base in [(4, 5, 1, 5), (4, 5, 3, 3), (4, 4, 2, 1),
                                     (3, 5, 2, 2), (41, 14, 20, 1)]
    ]
    assert summarize(pairs) == {
        "tests_only": 4, "parallel": 5, "change_percent": 25,
        "tool_seconds": {"ruff": 2}, "both_versions_seconds": {"ruff": 6},
    }
    with pytest.raises(ValueError):
        summarize(pairs[:4])


def test_detection_does_not_double_count_shared_findings():
    from experiments.charts import detection_counts

    cases = [
        {"tests": {"result": "fail"}, "detected_by": ["ruff", "mypy"]},
        {"tests": {"result": "fail"}, "detected_by": []},
        {"tests": {"result": "pass"}, "detected_by": ["mypy"]},
        {"tests": {"result": "pass"}, "detected_by": []},
    ]
    assert detection_counts(cases) == [1, 0, 2, 2, 2, 3]


def test_wrong_exception_or_unrelated_message_cannot_confirm_control():
    from experiments.cases import CASES
    from experiments.run import confirmed_tools, verify_witness

    case = next(c for c in CASES if c.key == "A3")
    unrelated = {"line": case.line, "code": "F401", "tool": "ruff"}
    missed_line = {"line": case.line + 1, "code": "call-arg", "tool": "mypy"}
    assert confirmed_tools(case, [unrelated, missed_line]) == []
    assert confirmed_tools(case, [dict(missed_line, line=case.line)]) == ["mypy"]
    with pytest.raises(RuntimeError):
        verify_witness(case, 1, "ImportError: broken environment")
    with pytest.raises(RuntimeError):
        verify_witness(case, 1, "TypeError: unrelated error")
