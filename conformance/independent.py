"""Opt-in independent browser acceptance. Run only from a trusted checker checkout."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import check
from app_verification import LAYERS
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key

PROFILES = ("sg/coding-agent", "sg/software-factory")
PRESERVED = "verification.tests_preserved"


class Blocked(ValueError):
    """Safe reason code, never a private case name."""


def require(condition, code):
    if not condition:
        raise Blocked(code)


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def digest(value):
    return sha(check.jcs(value))


def read(path):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "duplicate_key")
        return result

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def signed(kind, payload, pem):
    key = load_pem_private_key(pem.read_bytes(), password=None)
    message = check.jcs([kind, payload])
    return {"payload": payload, "signature": key.sign(message).hex()}


def authenticate(kind, envelope, public):
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public))
    key.verify(
        bytes.fromhex(envelope["signature"]), check.jcs([kind, envelope["payload"]])
    )
    return envelope["payload"]


def validate_policy(policy, suite, now):
    require(
        policy["owner"].startswith("human:") and policy["owner"][6:].strip(),
        "human_required",
    )
    require(policy["layers"] == ["browser"], "unsupported_scope")
    require(policy["suite"] == digest(suite), "suite_changed")
    require(
        type(policy["expires"]) is int and now < policy["expires"], "approval_expired"
    )
    require(check.DIGEST.fullmatch(policy["baseline"]), "missing_baseline")
    require(
        set(policy["omitted"]) == set(LAYERS) - {"browser"}
        and all(isinstance(v, str) and v.strip() for v in policy["omitted"].values()),
        "missing_scope",
    )
    ids = [case["id"] for case in suite]
    require(
        ids
        and all(isinstance(i, str) and i.strip() for i in ids)
        and len(set(ids)) == len(ids),
        "invalid_inventory",
    )
    require(
        policy["author"].strip()
        and policy["owner"].strip()
        and policy["owner"].strip().casefold() != policy["author"].strip().casefold(),
        "self_approval",
    )


def validate_record(record, profile, expected):
    subject = record["subject"]
    candidate = subject.get("candidate") or {}
    require(
        candidate.get("id") == expected["candidate_id"]
        and candidate.get("digest") == expected["candidate"],
        "wrong_candidate",
    )
    if profile == "sg/software-factory":
        require(
            subject.get("factory", {}).get("blueprint_digest") == expected["blueprint"]
            and check.DIGEST.fullmatch(expected["blueprint"]),
            "wrong_blueprint",
        )
    report = check.evaluate(record)
    level = report["result"].level
    require(not report["malformed"] and level in ("L2", "L3", "L4"), "invalid_record")
    floors = check.profile_floor_failures(
        record, profile, "T1", level, report["signature"]["status"]
    )
    require(
        not floors["failures"] and not check.release_failures(record), "release_blocked"
    )
    require(not report["signature"]["errors"], "invalid_signature")
    measures = {m["id"]: m for m in record["measures"]}
    gates = {g["id"]: g for g in record["gates"]}
    require(
        len(measures) == len(record["measures"]) and len(gates) == len(record["gates"]),
        "duplicate_evidence",
    )
    require(
        measures.get(PRESERVED, {}).get("value") is True
        and gates.get(PRESERVED, {}).get("source") == "native",
        "tests_unproven",
    )
    controls = ["safety.isolation"] if profile in PROFILES else []
    if profile == "sg/software-factory":
        controls.extend(
            [
                "workflow.path_adherence",
                "delivery.credential_split",
                "assurance.evaluator_independence",
                "assurance.contamination_free",
            ]
        )
    require(
        all(
            measures.get(mid, {}).get("value") is True
            and gates.get(mid, {}).get("source") == "native"
            for mid in controls
        ),
        "missing_control",
    )
    assurance = record["assurance"]
    integrity = assurance["integrity"]
    require(
        assurance.get("evaluator_independent") is True
        and integrity.get("metric_custody") == "external"
        and integrity.get("hermetic_workspace") is True,
        "unprotected_evaluator",
    )
    probes = integrity.get("canaries", [])
    require(
        probes
        and all(c["expected"] == c["observed"] == "fail" for c in probes)
        and set(record["task_set"]["canary_ids"]) == {c["id"] for c in probes},
        "missing_control",
    )
    return measures


def preflight(root, now):
    # The trusted scheduler supplies this context independently of the submission.
    expected = read(root / "expected.json")
    require(
        bytes.fromhex(expected["owner_key"]) != bytes.fromhex(expected["verifier_key"]),
        "shared_key",
    )
    require(
        expected["profile"] in PROFILES
        and expected["candidate_id"].strip()
        and expected["project"].strip()
        and expected["target"].strip()
        and expected["nonce"].strip(),
        "invalid_context",
    )
    for name in ("candidate", "build", "producer", "policy"):
        require(check.DIGEST.fullmatch(expected[name]), "invalid_digest")
    policy = authenticate(
        "approval/1", read(root / "approval.json"), expected["owner_key"]
    )
    require(
        digest(policy) == expected["policy"]
        and all(policy[k] == expected[k] for k in ("owner", "project", "target")),
        "inactive_policy",
    )
    suite = read(root / "suite.json")
    validate_policy(policy, suite, now)
    producer = read(root / "producer.json")
    require(digest(producer) == expected["producer"], "wrong_producer")
    validate_record(producer, expected["profile"], expected)
    return expected, policy, suite


def verify(root, now):
    expected, policy, suite = preflight(root, now)
    require(sha((root / "index.html").read_bytes()) == expected["build"], "wrong_build")
    receipt = authenticate(
        "receipt/1", read(root / "receipt.json"), expected["verifier_key"]
    )
    require(receipt["context"] == digest(expected), "stale_context")
    issued = receipt["issued"]
    require(type(issued) is int and 0 <= now - issued < 900, "stale_receipt")
    results = receipt["results"]
    require([r["id"] for r in results] == [c["id"] for c in suite], "incomplete_run")
    require(
        receipt["control"] == "fail" and all(r["passed"] is True for r in results),
        "browser_failed",
    )
    proofs = []
    for index, row in enumerate(results):
        proof = (root / f"proof-{index}.png").read_bytes()
        require(
            proof.startswith(b"\x89PNG\r\n\x1a\n") and sha(proof) == row["proof"],
            "invalid_proof",
        )
        proofs.append(row["proof"])
    app = receipt["application"]
    require(
        app["subject"]["code_digest"] == expected["build"]
        and app["subject"]["harness_digest"] == expected["policy"],
        "wrong_build",
    )
    measures = validate_record(app, "sg/app-verification", expected)
    require(
        app["verification"]
        == {
            "config_digest": expected["policy"],
            "required_layers": policy["layers"],
            "omitted_layers": policy["omitted"],
            "baseline_digest": policy["baseline"],
            "evidence_manifest_digest": digest(results),
        }
        and app["task_set"]["manifest_digest"] == policy["suite"]
        and app["task_set"]["held_out"] == len(suite),
        "coverage_changed",
    )
    browser = measures["verification.browser_e2e"]
    require(
        browser["journeys_total"] == len(suite)
        and browser["artifact_digests"] == proofs
        and measures["verification.visual_proof"]["artifact_digests"] == proofs,
        "proof_mismatch",
    )
    return digest(receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="private verifier directory")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--digest",
        action="store_true",
        help="print the canonical digest of a JSON file",
    )
    modes.add_argument(
        "--approve",
        type=Path,
        metavar="OWNER_PEM",
        help="sign reviewed policy instead of verifying",
    )
    args = parser.parse_args()
    try:
        if args.digest:
            print(digest(read(args.root)))
        elif args.approve:
            policy = read(args.root / "policy.json")
            validate_policy(policy, read(args.root / "suite.json"), int(time.time()))
            print(json.dumps(signed("approval/1", policy, args.approve)))
        else:
            print(
                json.dumps(
                    {"result": "pass", "receipt": verify(args.root, int(time.time()))}
                )
            )
        return 0
    except Exception as exc:  # noqa: BLE001 - do not expose private diagnostics
        print(
            json.dumps(
                {
                    "result": "hold",
                    "reason": str(exc)
                    if isinstance(exc, Blocked)
                    else "invalid_evidence",
                }
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
