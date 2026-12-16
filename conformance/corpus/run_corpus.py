#!/usr/bin/env python3
"""Run the SuperGauge conformance corpus against a checker.

    python conformance/corpus/run_corpus.py                       # this checkout
    python conformance/corpus/run_corpus.py --checker /pinned/conformance/check.py
    python conformance/corpus/run_corpus.py --command "my-gauge check {record} {args} --json"

Each case in manifest.json names a record, the checker arguments, and the
expected exit code, level label, signature status, profile-floor result and
messages. --command lets an emitter that re-implements the checker run the same
golden cases against its own code (it must print the check.py --json report).
Stdlib only. Exit 0 when every case matches, 1 on any drift.
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFORMANCE = HERE.parent


def run_case(case: dict, checker: Path | None, command: str | None) -> list[str]:
    record = CONFORMANCE / case["record"]
    args = [a.replace("{conformance}", str(CONFORMANCE)) for a in case.get("args", [])]
    if command:
        argv = shlex.split(
            command.replace("{record}", shlex.quote(str(record))).replace(
                "{args}", " ".join(shlex.quote(a) for a in args)
            )
        )
    else:
        argv = [sys.executable, str(checker), str(record), *args, "--json"]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    expect = case["expect"]
    problems = []
    if "Traceback" in proc.stdout + proc.stderr:
        problems.append("traceback in output")
    if proc.returncode != expect["exit"]:
        problems.append(f"exit {proc.returncode}, expected {expect['exit']}")
    try:
        report = json.loads(proc.stdout) if proc.stdout.strip() else {}
    except json.JSONDecodeError:
        return problems + ["output is not a JSON report"]
    if "level" in expect and report.get("highest_level_label", "none") != expect["level"]:
        problems.append(f"level {report.get('highest_level_label')!r}, expected {expect['level']!r}")
    if "signature" in expect and (report.get("signature") or {}).get("status") != expect["signature"]:
        problems.append(
            f"signature {(report.get('signature') or {}).get('status')!r}, expected {expect['signature']!r}"
        )
    if "profile_pass" in expect:
        floors = report.get("profile_floors") or {}
        passed = bool(floors) and not floors.get("failures")
        if passed != expect["profile_pass"]:
            problems.append(f"profile floors pass={passed}, expected {expect['profile_pass']}")
    text = json.dumps(report) + proc.stderr
    for needle in expect.get("messages", []):
        if needle not in text:
            problems.append(f"missing message: {needle}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--checker", type=Path, default=CONFORMANCE / "check.py")
    parser.add_argument("--command", help="template with {record} and {args}")
    parser.add_argument("--manifest", type=Path, default=HERE / "manifest.json")
    parser.add_argument("-q", "--quiet", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    failed = 0
    for case in manifest["cases"]:
        problems = run_case(case, args.checker, args.command)
        if problems:
            failed += 1
            print(f"DRIFT {case['name']}: {'; '.join(problems)}")
        elif not args.quiet:
            print(f"ok    {case['name']}")
    total = len(manifest["cases"])
    print(f"{total - failed}/{total} corpus cases match")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
