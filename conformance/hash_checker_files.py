#!/usr/bin/env python3
"""Write or check conformance/checker-files.sha256.

The manifest lists the sha256 of every file the checker reads, so an emitter
that pins a tag can confirm with "sha256sum -c" that nothing drifted.

    python conformance/hash_checker_files.py --check
    python conformance/hash_checker_files.py --write
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "conformance" / "checker-files.sha256"
PATTERNS = (
    "conformance/check.py",
    "conformance/app_verification.py",
    "conformance/independent.py",
    "conformance/external_gate.py",
    "conformance/rollout.py",
    "conformance/checker-version.json",
    "schema/*.json",
    "measures/*.md",
    "profiles/floors/*.yaml",
)


def lines() -> list[str]:
    files = sorted({p for pattern in PATTERNS for p in ROOT.glob(pattern)})
    return [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT).as_posix()}"
        for p in files
    ]


def main() -> int:
    expected = "\n".join(lines()) + "\n"
    if "--write" in sys.argv:
        MANIFEST.write_text(expected)
        return 0
    if not MANIFEST.exists() or MANIFEST.read_text() != expected:
        print("checker-files.sha256 is stale: run python conformance/hash_checker_files.py --write")
        return 1
    print("checker-files.sha256 is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
