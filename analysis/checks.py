"""Run a fixed set of diagnostics and compare two versions of bottle.py."""
import ast
import json
import os
import re
import subprocess
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

TOOLS = {
    "ruff": [
        "check", "--isolated", "--no-cache", "--target-version=py312",
        "--select=F,E9,B012,B015,B018,B023,B025", "--output-format=json",
    ],
    "pylint": [
        "--disable=all", "--enable=E,W0101,W0109,W0125,W0199,W0612,W0631,R1710",
        "--output-format=json", "--reports=no", "--score=no", "--persistent=no",
    ],
    "mypy": [
        "--check-untyped-defs", "--ignore-missing-imports", "--no-incremental",
        f"--cache-dir={os.devnull}", "--output=json",
    ],
}

# All other rules are recorded for review but do not block a change.
BLOCKING = {
    "ruff": {"F601", "F631", "F706", "F821", "F823"},
    "pylint": {"E0601", "E0602", "E1120", "E1121", "E1123", "E1124", "W0109"},
    "mypy": {"name-defined", "used-before-def", "call-arg", "arg-type", "operator"},
}


def parse_output(tool, status, stdout):
    # Pylint uses a bit mask: fatal (1) and usage (32) are not findings.
    if tool == "pylint":
        valid = status >= 0 and status & ~30 == 0
    else:
        valid = status in (0, 1)
    if not valid:
        raise ValueError(f"{tool}: unexpected exit status {status}")
    if tool == "mypy":
        rows = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    else:
        rows = json.loads(stdout)
    if not isinstance(rows, list) or (status and not rows):
        raise ValueError(f"{tool}: missing diagnostics")
    return rows


def scopes_by_line(source):
    """Map lines to qualified definitions; insertion of blank lines is harmless."""
    scopes = {}

    def visit(node, parent):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            parent = f"{parent}.{node.name}" if parent else node.name
            for line in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                scopes[line] = parent
        for child in ast.iter_child_nodes(node):
            visit(child, parent)

    visit(ast.parse(source, filename="bottle.py"), "")
    return scopes


def normalize(tool, row, lines, scopes):
    if tool == "ruff":
        code, line = row["code"], row["location"]["row"]
        column = row["location"]["column"]
    else:
        code = row["message-id"] if tool == "pylint" else row["code"]
        line, column = row["line"], row["column"] + 1
    return {
        "tool": tool, "code": code, "file": "bottle.py", "line": line,
        "column": column, "message": row["message"],
        "scope": scopes.get(line, "<module>"),
        "text": lines[line - 1].strip() if 1 <= line <= len(lines) else "",
        "blocking_rule": code in BLOCKING[tool],
    }


def scan(source):
    lines, scopes = source.splitlines(), scopes_by_line(source)
    findings: list[dict] = []
    seconds = {}
    # The same file name and working directory layout for both revisions.
    with TemporaryDirectory(prefix="bottle-scan-") as directory:
        Path(directory, "bottle.py").write_text(source, encoding="utf-8")
        for tool, options in TOOLS.items():
            start = perf_counter()
            proc = subprocess.run(
                [sys.executable, "-m", tool, *options, "bottle.py"],
                cwd=directory, capture_output=True, text=True, timeout=120, check=False,
            )
            seconds[tool] = round(perf_counter() - start, 6)
            try:
                rows = parse_output(tool, proc.returncode, proc.stdout)
                findings.extend(normalize(tool, row, lines, scopes) for row in rows)
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"{tool}: {exc}; {proc.stderr.strip()[:500]}") from exc
    return {"findings": findings, "seconds": seconds}


def identity(finding):
    # Some diagnostic messages refer to the line of an earlier declaration.
    message = re.sub(r"\bline \d+\b", "line #", finding["message"])
    return (finding["tool"], finding["code"], finding["file"],
            finding["scope"], finding["text"], message)


def compare(before, after):
    unmatched = Counter(map(identity, before))
    result: dict[str, list[dict]] = {"new": [], "existing": [], "resolved": []}
    for item in after:
        key = identity(item)
        if unmatched[key]:
            unmatched[key] -= 1
            result["existing"].append(item)
        else:
            result["new"].append(item)
    for item in reversed(before):
        key = identity(item)
        if unmatched[key]:
            unmatched[key] -= 1
            result["resolved"].append(item)
    result["resolved"].reverse()
    return result


def evaluate(base, current):
    result = compare(base["findings"], current["findings"])
    blocked = sum(item["blocking_rule"] for item in result["new"])
    return {
        "status": "fail" if blocked else "pass", "blocking": blocked,
        "versions": {tool: version(tool) for tool in TOOLS},
        "seconds": current["seconds"], **result,
    }
