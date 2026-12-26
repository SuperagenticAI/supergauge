"""Portable gate for CI callers without access to the suite or verifier secrets."""

import argparse
import json
import time
from pathlib import Path

import independent as sg


def verify(expected, certificate, producer, artifact, now):
    # Expected is supplied independently by the scheduler at promotion time.
    sg.require(expected["profile"] in sg.PROFILES, "unknown_profile")
    sg.require(sg.sha(artifact) == expected["build"], "wrong_build")
    sg.require(sg.digest(producer) == expected["producer"], "wrong_producer")
    claims = sg.authenticate("acceptance/1", certificate, expected["verifier_key"])
    sg.require(claims["context"] == sg.digest(expected), "stale_context")
    sg.require(
        type(claims["issued"]) is int
        and type(claims["expires"]) is int
        and claims["issued"] <= now < claims["expires"] <= claims["issued"] + 900,
        "expired",
    )
    sg.require(sg.check.DIGEST.fullmatch(claims["receipt"]), "invalid_receipt")
    sg.validate_record(producer, expected["profile"], expected)
    return claims["receipt"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("expected", "certificate", "producer", "artifact"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        receipt = verify(
            sg.read(args.expected),
            sg.read(args.certificate),
            sg.read(args.producer),
            args.artifact.read_bytes(),
            int(time.time()),
        )
        print(json.dumps({"result": "pass", "receipt": receipt}))
        return 0
    except Exception as exc:  # noqa: BLE001 - never expose private details
        print(
            json.dumps(
                {
                    "result": "hold",
                    "reason": str(exc)
                    if isinstance(exc, sg.Blocked)
                    else "invalid_input",
                }
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
