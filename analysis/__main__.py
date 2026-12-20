import argparse
import json
import subprocess
from pathlib import Path
from time import perf_counter

from .checks import evaluate, scan

RELEASE = "b0a0a1014f7a7e6f6b7c193886a0913f46ee3ee6"


def main():
    parser = argparse.ArgumentParser(description="Check new Bottle diagnostics")
    baseline = parser.add_mutually_exclusive_group()
    baseline.add_argument("--base-file", type=Path)
    baseline.add_argument("--base-ref", default=RELEASE)
    parser.add_argument("--source", type=Path, default=Path("bottle.py"))
    parser.add_argument("--output", type=Path, default=Path("reports/analysis.json"))
    args = parser.parse_args()

    start = perf_counter()
    try:
        if args.base_file:
            before = args.base_file.read_text(encoding="utf-8")
        else:
            before = subprocess.check_output(
                ["git", "show", "--end-of-options", f"{args.base_ref}:bottle.py"],
                encoding="utf-8", stderr=subprocess.PIPE,
            )
        after = args.source.read_text(encoding="utf-8")
        base = scan(before)
        current = base if before == after else scan(after)
        report = evaluate(base, current)
        report["base"] = args.base_file.name if args.base_file else args.base_ref
        report["same_source"] = before == after
        report["base_seconds"] = base["seconds"] if before != after else {}
        code = int(report["status"] == "fail")
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError) as exc:
        report = {"status": "error", "error": str(exc)}
        code = 2

    report["elapsed_seconds"] = round(perf_counter() - start, 6)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                           encoding="utf-8")
    print(f"{report['status']}: {args.output}")
    if code == 2:
        print(report["error"])
    else:
        print(f"Existing: {len(report['existing'])}, new: {len(report['new'])}, "
              f"resolved: {len(report['resolved'])}, blocking: {report['blocking']}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
