"""Compare upstream tests with static checks on isolated, verified changes."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from analysis.__main__ import RELEASE
from analysis.checks import evaluate, scan
from experiments.cases import CASES, mutate
from experiments.release import extract_release

PRELUDE = """\
from datetime import date, datetime
import bottle as b
m = b.MultiDict(a=1)
def sample(x=1): pass
"""

EXPECTED_FAILURE = {
    "V1": "NameError: name 'data'", "V2": "NameError: name 'val'",
    "V3": "NameError: name 'argument'",
    "L1": "AssertionError", "L2": "AssertionError", "L3": "AssertionError",
    "T1": "TypeError: unsupported operand", "T2": "AssertionError",
    "T3": "TypeError: can only concatenate str",
    "A1": "TypeError: len()", "A2": "TypeError: MultiDict.append()",
    "A3": "TypeError: date.timetuple()",
}

# Reviewed diagnostic families. Other messages remain available for manual review.
RELEVANT_CODES = {
    "V": {"F821", "E0602", "name-defined"},
    "L": {"W0125", "W0101", "unreachable"},
    "T": {"E1131", "operator", "return-value"},
    "A": {"E1120", "E1121", "call-arg"},
}


def verify_witness(case, status, output):
    error = output.strip().splitlines()[-1] if output.strip() else ""
    if status != 1 or not error.startswith(EXPECTED_FAILURE[case.key]):
        raise RuntimeError(f"{case.key}: unexpected witness result: {error}")
    return error


def confirmed_tools(case, findings):
    return sorted({d["tool"] for d in findings
                   if d["line"] == case.line and d["code"] in RELEVANT_CODES[case.key[0]]})


def test_outcome(status, output):
    if status == 0:
        return "pass"
    if status == 1 and " failed" in output and " error" not in output:
        return "fail"
    raise RuntimeError(f"Invalid test run ({status}): {output[-500:]}")


def run_python(directory, *args):
    return subprocess.run(
        [sys.executable, "-B", *args], cwd=directory, text=True, check=False,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120,
    )


def run_tests(directory):
    proc = run_python(directory, "-m", "pytest", "test", "-q", "--disable-warnings",
                      "--tb=no", "-p", "no:cacheprovider")
    return {
        "result": test_outcome(proc.returncode, proc.stdout),
        "summary": proc.stdout.strip().splitlines()[-1],
        "failed": [s for s in proc.stdout.splitlines() if s.startswith("FAILED ")],
    }


def trial(source, case, base, directory):
    edited = mutate(source, case)
    (directory / "bottle.py").write_text(edited)
    witness = run_python(directory, "-c", PRELUDE + case.witness)
    error = verify_witness(case, witness.returncode, witness.stdout)
    tests = run_tests(directory)
    gate = evaluate(base, scan(edited))
    return {
        **case._asdict(), "witness_result": error,
        "tests": tests, "detected_by": confirmed_tools(case, gate["new"]),
        "candidates": sorted({d["tool"] for d in gate["new"] if d["line"] == case.line}),
        "gate": gate["status"], "new": gate["new"], "resolved": gate["resolved"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("reports/cases.json"))
    args = parser.parse_args()
    results = []
    with TemporaryDirectory(prefix="bottle-controls-") as folder:
        directory = Path(folder)
        source = extract_release(directory)
        base = scan(source)
        clean = run_tests(directory)
        if clean["result"] != "pass":
            raise RuntimeError(clean["summary"])
        for case in CASES:
            check = run_python(directory, "-c", PRELUDE + case.witness)
            check.check_returncode()
        for case in CASES:
            variant = directory / case.key
            extract_release(variant)
            item = trial(source, case, base, variant)
            results.append(item)
            print(case.key, item["tests"]["summary"], item["detected_by"], flush=True)
    report = {"release": RELEASE, "control": clean, "cases": results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
