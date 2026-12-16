#!/usr/bin/env python3
"""Run the pinned check.py for the aqr-check action. Stdlib only.

Reads inputs from SG_* environment variables (never interpolated into shell),
writes step outputs and a Markdown job summary, and exits with the checker's
exit code.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def build_command(env: dict[str, str], root: Path) -> list[str]:
    cmd = [sys.executable, str(root / "conformance" / "check.py"), env["SG_RECORD"], "--json"]
    if env.get("SG_LEVEL"):
        cmd += ["--level", env["SG_LEVEL"]]
    if env.get("SG_REQUIRE_SHIP", "").lower() == "true":
        cmd.append("--require-ship")
    if env.get("SG_PROFILE"):
        cmd += ["--profile", env["SG_PROFILE"]]
        if env.get("SG_TIER"):
            cmd += ["--tier", env["SG_TIER"]]
    if env.get("SG_KEYRING"):
        cmd += ["--verify-signature", env["SG_KEYRING"]]
    if env.get("SG_REQUIRE_VERIFIED", "").lower() == "true":
        cmd.append("--require-verified-signature")
    return cmd


def summary(report: dict, record: str, code: int) -> str:
    status = "met" if code == 0 else ("malformed or unreadable" if code == 3 else "not met")
    sig = report.get("signature") or {}
    lines = [
        "## SuperGauge AQR check",
        "",
        f"**Result: {status}** (exit {code})",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Record | {record} |",
        f"| Record id | {report.get('record_id') or ''} |",
        f"| Highest level | {report.get('highest_level_label') or 'none'} |",
        f"| Signature | {sig.get('status', '')} |",
        f"| Record digest | {report.get('record_digest') or ''} |",
        f"| Checker | {report.get('checker_version', '')} |",
        "",
    ]
    rows = []
    for level, entry in (report.get("levels") or {}).items():
        for failure in entry.get("failures") or []:
            rows.append(f"| {level} | {failure} |")
    floors = report.get("profile_floors") or {}
    for failure in floors.get("failures") or []:
        rows.append(f"| {floors.get('profile')} {floors.get('tier_applied') or ''} | {failure} |")
    for blocker in (report.get("release") or {}).get("blockers") or []:
        rows.append(f"| release | {blocker} |")
    for item in report.get("malformed") or []:
        rows.append(f"| malformed | {item} |")
    if rows:
        lines += ["| Where | Failure |", "|---|---|", *[r.replace("\n", " ") for r in rows], ""]
    lines.append("Advisory judges and monitors never change this result; only deterministic checks do.")
    return "\n".join(lines) + "\n"


def main() -> int:
    env = dict(os.environ)
    root = Path(env.get("SG_ROOT") or Path(__file__).resolve().parents[3]).resolve()
    if not env.get("SG_RECORD"):
        print("::error::input 'record' is required")
        return 3
    proc = subprocess.run(build_command(env, root), capture_output=True, text=True, check=False)
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        report = {"malformed": [(proc.stderr or proc.stdout).strip() or "checker produced no report"]}
    code = proc.returncode
    out = env.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"exit-code={code}\n")
            fh.write(f"level={report.get('highest_level') or ''}\n")
            fh.write(f"record-digest={report.get('record_digest') or ''}\n")
            fh.write(f"signature-status={(report.get('signature') or {}).get('status', '')}\n")
    text = summary(report, env["SG_RECORD"], code)
    path = env.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text)
    print(text)
    if code != 0:
        print(f"::error::SuperGauge AQR check not met for {env['SG_RECORD']} (exit {code})")
    return code


if __name__ == "__main__":
    sys.exit(main())
