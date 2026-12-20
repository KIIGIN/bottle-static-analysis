"""Measure wall time of identical test runs, with and without the parallel gate."""
import argparse
import json
import os
import platform
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from analysis.__main__ import RELEASE
from experiments.release import extract_release


def summarize(pairs):
    if len(pairs) < 5:
        raise ValueError("At least five paired observations are required")
    before = median(p["tests_only"] for p in pairs)
    after = median(p["parallel"] for p in pairs)
    return {
        "tests_only": before,
        "parallel": after,
        "change_percent": round(100 * (after - before) / before, 2),
        "tool_seconds": {
            tool: median(p["tool_seconds"][tool] for p in pairs)
            for tool in pairs[0]["tool_seconds"]
        },
        "both_versions_seconds": {
            tool: median(p["tool_seconds"][tool] + p["base_seconds"][tool] for p in pairs)
            for tool in pairs[0]["tool_seconds"]
        },
    }


def measure(directory, parallel):
    tests = [sys.executable, "-m", "pytest", "test", "-q", "--cov=bottle", "--cov-report=term"]
    report = directory / "analysis.json"
    check = [sys.executable, "-m", "analysis", "--source", str(directory / "bottle.py"),
             "--output", str(report)]
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as executor:
        test_job = executor.submit(subprocess.run, tests, cwd=directory, timeout=120,
                                   check=True, stdout=subprocess.DEVNULL)
        if parallel:
            subprocess.run(check, check=True, timeout=300)
        test_job.result()
    return round(perf_counter() - start, 6)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("reports/timing.json"))
    args = parser.parse_args()
    pairs = []
    with TemporaryDirectory(prefix="bottle-time-") as temp:
        directory = Path(temp)
        source = extract_release(directory)
        # Both arms test this same neutral edit, exercising the two-scan path.
        (directory / "bottle.py").write_text(source + "\n# Timing control\n")
        for i in range(5):
            order = [False, True] if i % 2 == 0 else [True, False]
            times = {parallel: measure(directory, parallel) for parallel in order}
            data = json.loads((directory / "analysis.json").read_text())
            pair = {
                "first": "parallel" if order[0] else "tests_only",
                "tests_only": times[False], "parallel": times[True],
                "gate_seconds": data["elapsed_seconds"],
                "base_seconds": data["base_seconds"], "tool_seconds": data["seconds"],
            }
            pairs.append(pair)
            print(i + 1, pair, flush=True)
    summary = {
        "release": RELEASE, "python": platform.python_version(), "platform": platform.system(),
        "environment": "github" if os.getenv("GITHUB_ACTIONS") else "local",
        "versions": data["versions"], "pairs": pairs, "medians": summarize(pairs),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    print(summary["medians"])


if __name__ == "__main__":
    main()
