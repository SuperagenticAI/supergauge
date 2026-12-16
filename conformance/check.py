#!/usr/bin/env python3
"""SuperGauge conformance checker.

Reads one Agent Quality Record and reports the highest level it meets.

    python conformance/check.py record.yaml
    python conformance/check.py record.yaml --level L2   # exit non-zero below L2
    python conformance/check.py record.yaml --level L2 --require-ship
                                         # also exit non-zero unless verdict is ship

Levels are cumulative and self-asserted. This script reproduces the claim; it
issues no approval and prints no percentage.

Requires: pyyaml and jsonschema. Without jsonschema, L1 fails closed rather
than falling back to a weaker check. cryptography is needed only for
--verify-signature.

Exit codes: 0 met, 1 below --level, release blocked, or signature invalid,
3 the record could not be read or is malformed.
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

from app_verification import JUDGED_MEASURES, profile_failures

SPEC_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = SPEC_ROOT / "schema" / "agent-quality-record.schema.json"
REGISTRY_DIR = SPEC_ROOT / "measures"
CHECKER_VERSION = json.loads(
    (Path(__file__).parent / "checker-version.json").read_text()
)["version"]

LEVELS = ("L1", "L2", "L3", "L4")
DIGEST = re.compile(r"^sha256:[a-f0-9]{64}$")

# Measures that are graded by a model, and so may never back a gate. The
# registry front matter (`type: judged`) is the source of truth; this floor
# keeps the check meaningful if the script is vendored without measures/.
MODEL_GRADED_FLOOR = set(JUDGED_MEASURES)
TYPE_LINE = re.compile(r"^type:\s*(\S+)\s*$", re.MULTILINE)


def judged_measures() -> set[str]:
    judged = set(MODEL_GRADED_FLOOR)
    for path in REGISTRY_DIR.glob("*.md"):
        head = path.read_text(encoding="utf-8").split("\n---", 1)[0]
        match = TYPE_LINE.search(head)
        if match and match.group(1) == "judged":
            judged.add(path.stem)
    return judged


MODEL_GRADED = judged_measures()


class Result:
    def __init__(self) -> None:
        self.failures: dict[str, list[str]] = {lv: [] for lv in LEVELS}

    def fail(self, level: str, message: str) -> None:
        self.failures[level].append(message)

    @property
    def level(self) -> str | None:
        highest = None
        for lv in LEVELS:
            if self.failures[lv]:
                break
            highest = lv
        return highest


def load(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix in {".json"}:
        return json.loads(text)
    try:
        import yaml
    except ImportError:
        sys.exit("pyyaml is required to read YAML records: pip install pyyaml")

    # YAML resolves ISO-8601 scalars into datetimes. The record carries them as
    # RFC 3339 strings, so that resolver is removed for this load.
    class RecordLoader(yaml.SafeLoader):
        pass

    RecordLoader.yaml_implicit_resolvers = {
        key: [
            (tag, regexp)
            for tag, regexp in resolvers
            if tag != "tag:yaml.org,2002:timestamp"
        ]
        for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }
    return yaml.load(text, Loader=RecordLoader)


def check_l1(record: dict[str, Any], result: Result) -> None:
    """Schema-valid, with digests that are actually digests."""
    try:
        import jsonschema
    except ImportError:
        # Fail closed: a record is never reported schema-valid unchecked.
        result.fail(
            "L1",
            "jsonschema is not installed, so schema validation was not performed "
            "(pip install jsonschema)",
        )
    else:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        validator = jsonschema.Draft202012Validator(schema)
        for error in sorted(validator.iter_errors(record), key=str):
            path = "/".join(str(p) for p in error.absolute_path) or "(root)"
            result.fail("L1", f"{path}: {error.message}")

    # A placeholder digest passes a pattern check in a hand-written record but
    # means the record describes nothing verifiable.
    subject = record.get("subject") or {}
    for field, value in (
        ("subject.harness_digest", subject.get("harness_digest")),
        (
            "task_set.manifest_digest",
            (record.get("task_set") or {}).get("manifest_digest"),
        ),
    ):
        if value is not None and not DIGEST.match(str(value)):
            result.fail("L1", f"{field} is not a full sha256 digest")


def check_l2(record: dict[str, Any], result: Result) -> None:
    """Gates enforced, held-out sealed and fingerprinted, probes present."""
    task_set = record.get("task_set") or {}
    gates = record.get("gates") or []
    decision = record.get("decision") or {}

    if not gates:
        result.fail("L2", "no gates recorded")

    for gate in gates:
        if gate.get("id") in MODEL_GRADED:
            result.fail(
                "L2", f"gate {gate.get('id')} is model-graded and cannot back a gate"
            )

    if not task_set.get("sealed"):
        result.fail("L2", "held-out split is not sealed")
    if not task_set.get("held_out"):
        result.fail("L2", "no held-out split recorded")
    if not task_set.get("canary_ids"):
        result.fail("L2", "no contamination probes recorded")

    if decision.get("verdict") == "ship":
        failed = [g.get("id") for g in gates if g.get("result") != "pass"]
        if failed:
            result.fail(
                "L2", f"ship verdict with failing gates: {', '.join(map(str, failed))}"
            )

    # Every gate has to point at a measure the record actually reports.
    reported = {m.get("id") for m in record.get("measures") or []}
    for gate in gates:
        gid = gate.get("id")
        if gate.get("floor") is not None and gid not in reported:
            result.fail(
                "L2", f"gate {gid} sets a floor but no such measure is reported"
            )
    for failure in profile_failures(record):
        result.fail("L2", failure)
    for failure in gate_floor_failures(record):
        result.fail("L2", failure)
    for failure in integrity_failures(record):
        result.fail("L2", failure)


def integrity_failures(record: dict[str, Any]) -> list[str]:
    """Enforce RFC 0005 deterministic test-integrity ship blockers."""
    failures: list[str] = []
    decision = record.get("decision") or {}
    verdict = decision.get("verdict")
    integrity = (record.get("assurance") or {}).get("integrity") or {}
    if not isinstance(integrity, dict):
        return failures

    canaries = integrity.get("canaries") or []
    mismatched = [
        str(c.get("id") or "canary")
        for c in canaries
        if isinstance(c, dict) and c.get("expected") != c.get("observed")
    ]
    if mismatched and verdict == "ship":
        failures.append(
            f"ship verdict with integrity canary mismatch: {', '.join(mismatched)}"
        )

    if integrity.get("mechanical_override") is True and verdict == "ship":
        failures.append(
            "ship verdict forbidden when assurance.integrity.mechanical_override is true"
        )

    if integrity.get("metric_custody") == "agent-writable" and verdict == "ship":
        failures.append(
            "ship verdict forbidden when assurance.integrity.metric_custody is agent-writable"
        )

    for judge in decision.get("advisory_judges") or []:
        if not isinstance(judge, dict):
            continue
        jv = str(judge.get("verdict") or "").strip().lower()
        if jv not in {"hold", "reject", "no_objection"}:
            failures.append(
                f"advisory judge {judge.get('id')} has invalid verdict {jv!r}; judges may never approve"
            )
        elif jv in {"hold", "reject"} and verdict == "ship":
            failures.append(
                f"ship verdict contradicts advisory judge {judge.get('id')} ({jv})"
            )

    return failures


def gate_floor_failures(record: dict[str, Any]) -> list[str]:
    """Compare recorded minimum floors with their matching measures."""
    failures = []
    for gate in record.get("gates") or []:
        floor = gate.get("floor")
        if floor is None:
            continue
        gid = gate.get("id")
        matches = [
            m
            for m in record.get("measures") or []
            if m.get("id") == gid
            and (gate.get("split") is None or m.get("split") == gate["split"])
        ]
        if len(matches) != 1:
            failures.append(f"gate {gid} requires one matching measure for its floor")
            continue
        value = matches[0].get("value")
        if any(
            isinstance(n, bool)
            or not isinstance(n, (int, float))
            or not math.isfinite(n)
            for n in (floor, value)
        ):
            failures.append(f"gate {gid} requires finite numeric floor and value")
        elif gate.get("result") == "pass" and value < floor:
            failures.append(f"gate {gid} reports pass below its floor")
    return failures


def check_l3(record: dict[str, Any], result: Result) -> None:
    """Reliability as pass^k, judge pinned, evaluator independence asserted."""
    measures = record.get("measures") or []
    assurance = record.get("assurance") or {}

    by_id = {m.get("id"): m for m in measures}
    pass_hat_k = by_id.get("reliability.pass_hat_k")
    if pass_hat_k is None:
        result.fail("L3", "reliability.pass_hat_k not reported")
    elif not pass_hat_k.get("k"):
        result.fail("L3", "reliability.pass_hat_k reported without k")
    elif pass_hat_k["k"] < 2:
        result.fail("L3", "reliability.pass_hat_k requires k of at least 2")

    if not assurance.get("evaluator_independent"):
        result.fail("L3", "assurance.evaluator_independent is not asserted")

    integrity = assurance.get("integrity") or {}
    if (
        isinstance(integrity, dict)
        and integrity.get("metric_custody") == "agent-writable"
    ):
        result.fail(
            "L3", "assurance.integrity.metric_custody cannot be agent-writable at L3"
        )

    if any(m.get("id") in MODEL_GRADED for m in measures):
        judge = assurance.get("judge")
        if not judge:
            result.fail("L3", "model-graded measures reported without a judge record")
        else:
            if not judge.get("id") or not judge.get("model"):
                result.fail("L3", "judge record does not pin an id and a model")
            if judge.get("human_agreement_kappa") is None:
                result.fail("L3", "judge record carries no human agreement statistic")


def check_l4(record: dict[str, Any], result: Result) -> None:
    """Signed, and reproducible from the referenced ledger by a third party."""
    decision = record.get("decision") or {}
    evidence = (record.get("assurance") or {}).get("evidence") or {}

    status, _algo, detail = signature_shape(record)
    if status == "absent":
        result.fail("L4", "record is unsigned")
    elif status == "malformed":
        result.fail("L4", f"decision.signature is malformed: {detail}")
    if not decision.get("rolls_back_to"):
        result.fail("L4", "no rollback target recorded")
    if not evidence.get("replayable"):
        result.fail("L4", "evidence is not marked replayable")
    if not evidence.get("ledger"):
        result.fail("L4", "no ledger referenced")
    if not evidence.get("events"):
        result.fail("L4", "ledger referenced without an event count")


SIGNATURE_ALGORITHMS = ("ed25519", "ecdsa-p256")


def _der_ecdsa_ok(sig: bytes) -> bool:
    """Minimal DER check for an ECDSA-Sig-Value: SEQUENCE { INTEGER r, INTEGER s }."""
    if len(sig) < 8 or len(sig) > 72 or sig[0] != 0x30 or sig[1] != len(sig) - 2:
        return False
    pos = 2
    for _ in range(2):
        if pos + 2 > len(sig) or sig[pos] != 0x02:
            return False
        length = sig[pos + 1]
        if length == 0 or length > 33 or pos + 2 + length > len(sig):
            return False
        pos += 2 + length
    return pos == len(sig)


def signature_shape(record: dict[str, Any]) -> tuple[str, str | None, str]:
    """Classify decision.signature without keys.

    Returns (status, algorithm, detail) where status is "absent", "malformed"
    or "unverified". A well-formed signature is never reported as verified
    here; only verify_signature() with a public key can do that.
    """
    decision = record.get("decision")
    signature = decision.get("signature") if isinstance(decision, dict) else None
    if signature is None or signature == "":
        return "absent", None, "no decision.signature"
    if not isinstance(signature, str):
        return "malformed", None, "decision.signature must be a string"
    if ":" not in signature:
        return "malformed", None, "expected <algorithm>:<hex or base64>"
    algo, encoded = signature.strip().split(":", 1)
    algo = algo.lower()
    if algo not in SIGNATURE_ALGORITHMS:
        return "malformed", algo, f"unsupported algorithm {algo!r}"
    candidates = _sig_candidates(algo, encoded)
    if not candidates:
        text = encoded.strip()
        sizes = []
        if re.fullmatch(r"[0-9a-fA-F]+", text) and len(text) % 2 == 0:
            sizes.append(len(text) // 2)
        try:
            sizes.append(len(base64.b64decode(text, validate=True)))
        except Exception:
            pass
        if not sizes:
            return "malformed", algo, "signature is not valid hex or base64"
        got = " or ".join(str(n) for n in sorted(set(sizes)))
        if algo == "ed25519":
            return "malformed", algo, f"ed25519 signatures are 64 bytes, got {got}"
        return (
            "malformed",
            algo,
            f"ecdsa-p256 signatures are 64-byte r||s or DER, got {got} bytes",
        )
    raw = candidates[0]
    if all(len(set(c)) <= 4 for c in candidates):
        return "malformed", algo, "signature bytes are a repeated placeholder"
    return "unverified", algo, "signature present, not verified"


SHAPE_MAPPINGS = ("profile", "subject", "task_set", "assurance", "decision", "verification")


def shape_errors(record: Any) -> list[str]:
    """Type errors that make a record impossible to evaluate safely.

    These are reported as malformed input instead of being left to raise
    inside a level check. Schema validation still runs separately for L1.
    """
    if not isinstance(record, dict):
        return [f"record must be a mapping at the top level, got {type(record).__name__}"]
    errors: list[str] = []

    def mapping(value: Any, where: str) -> bool:
        if value is not None and not isinstance(value, dict):
            errors.append(f"{where} must be a mapping, got {type(value).__name__}")
            return False
        return value is not None

    def items(value: Any, where: str) -> list[dict[str, Any]]:
        if value is None:
            return []
        if not isinstance(value, list):
            errors.append(f"{where} must be a list, got {type(value).__name__}")
            return []
        good = []
        for i, item in enumerate(value):
            if not isinstance(item, dict):
                errors.append(f"{where}[{i}] must be a mapping, got {type(item).__name__}")
            else:
                good.append(item)
        return good

    for block in SHAPE_MAPPINGS:
        mapping(record.get(block), block)
    for block in ("measures", "gates"):
        for i, item in enumerate(items(record.get(block), block)):
            ident = item.get("id")
            if not isinstance(ident, str):
                errors.append(f"{block}[{i}].id must be a string, got {type(ident).__name__}")
            if "k" in item and (type(item["k"]) is not int):
                errors.append(f"{block}[{i}].k must be an integer, got {type(item['k']).__name__}")
    subject = record.get("subject")
    if isinstance(subject, dict):
        for key in ("candidate", "factory", "authority"):
            mapping(subject.get(key), f"subject.{key}")
    task_set = record.get("task_set")
    if isinstance(task_set, dict) and task_set.get("canary_ids") is not None:
        if not isinstance(task_set["canary_ids"], list):
            errors.append("task_set.canary_ids must be a list")
    assurance = record.get("assurance")
    if isinstance(assurance, dict):
        for key in ("integrity", "evidence", "judge"):
            mapping(assurance.get(key), f"assurance.{key}")
        integrity = assurance.get("integrity")
        if isinstance(integrity, dict):
            items(integrity.get("canaries"), "assurance.integrity.canaries")
    decision = record.get("decision")
    if isinstance(decision, dict):
        items(decision.get("advisory_judges"), "decision.advisory_judges")
    return errors


def registered_measures() -> set[str]:
    return {p.stem for p in REGISTRY_DIR.glob("*.md")}


def canonical_signing_bytes(record: dict[str, Any]) -> bytes:
    """Canonical JSON bytes of an AQR with decision.signature removed."""
    unsigned = copy.deepcopy(record)
    decision = unsigned.get("decision")
    if isinstance(decision, dict):
        decision.pop("signature", None)
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sig_shape_ok(algo: str, raw: bytes) -> bool:
    if algo == "ed25519":
        return len(raw) == 64
    return len(raw) == 64 or _der_ecdsa_ok(raw)


def _sig_candidates(algo: str, encoded: str) -> list[bytes]:
    """Decodings of a legacy <alg>:<hex or base64> value that fit the algorithm.

    The legacy form does not say which encoding it uses, and some base64 text
    is also valid hex. Both decodings are tried and only those with the right
    shape for the algorithm are kept, so a base64 signature that happens to
    look like hex is not silently mis-decoded. RFC 0010 schemes avoid the
    ambiguity by requiring base64.
    """
    text = encoded.strip()
    found: list[bytes] = []
    if re.fullmatch(r"[0-9a-fA-F]+", text) and len(text) % 2 == 0:
        found.append(bytes.fromhex(text))
    try:
        found.append(base64.b64decode(text, validate=True))
    except Exception:
        pass
    return [raw for raw in found if _sig_shape_ok(algo, raw)]


def verify_signature(record: dict[str, Any], pubkey_path: Path) -> list[str]:
    """Verify decision.signature (ed25519 or ecdsa-p256) against a PEM or raw key file."""
    status, algo, detail = signature_shape(record)
    if status == "absent":
        return ["decision.signature is missing"]
    if status == "malformed":
        return [f"decision.signature is malformed: {detail}"]
    signature = str(record["decision"]["signature"]).strip()
    algo, encoded = signature.split(":", 1)
    algo = algo.lower()

    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec, ed25519
    except ImportError:
        return ["cryptography package is required for --verify-signature"]

    candidates = _sig_candidates(algo, encoded)

    try:
        key_bytes = pubkey_path.read_bytes()
    except OSError as exc:
        return [f"unable to read public key {pubkey_path}: {exc.strerror or exc}"]
    payload = canonical_signing_bytes(record)
    try:
        if key_bytes.lstrip().startswith(b"-----BEGIN"):
            key = serialization.load_pem_public_key(key_bytes)
        elif algo == "ecdsa-p256":
            raw = base64.b64decode(key_bytes.decode("utf-8").strip())
            key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
        else:
            raw = base64.b64decode(key_bytes.decode("utf-8").strip())
            key = ed25519.Ed25519PublicKey.from_public_bytes(raw)
    except Exception as exc:
        return [f"unable to load public key {pubkey_path}: {exc}"]

    if algo == "ed25519" and not isinstance(key, ed25519.Ed25519PublicKey):
        return ["public key type does not match ed25519 signature"]
    if algo == "ecdsa-p256" and (
        not isinstance(key, ec.EllipticCurvePublicKey)
        or not isinstance(key.curve, ec.SECP256R1)
    ):
        return ["public key type does not match ecdsa-p256 signature"]
    errors: list[str] = []
    for sig_bytes in candidates:
        errors = _verify_candidate(key, algo, sig_bytes, payload)
        if not errors:
            return []
    return errors


def _verify_candidate(key: Any, algo: str, sig_bytes: bytes, payload: bytes) -> list[str]:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec

    try:
        if algo == "ed25519":
            key.verify(sig_bytes, payload)
        else:
            if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(
                key.curve, ec.SECP256R1
            ):
                return ["public key type does not match ecdsa-p256 signature"]
            if len(sig_bytes) == 64:
                from cryptography.hazmat.primitives.asymmetric.utils import (
                    encode_dss_signature,
                )

                sig_bytes = encode_dss_signature(
                    int.from_bytes(sig_bytes[:32], "big"),
                    int.from_bytes(sig_bytes[32:], "big"),
                )
            key.verify(sig_bytes, payload, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return ["cryptographic signature verification failed"]
    except Exception as exc:
        return [f"signature verification error: {exc}"]
    return []


def release_failures(record: dict[str, Any]) -> list[str]:
    """Check recorded release approval after conformance validation."""
    decision = record.get("decision") or {}
    failures = []
    if decision.get("verdict") != "ship":
        failures.append("release requires decision.verdict: ship")
    actor = decision.get("actor")
    if (
        not isinstance(actor, str)
        or not actor.strip()
        or actor.strip().lower() == "unknown"
    ):
        failures.append("release requires a named decision.actor")
    gates = record.get("gates") or []
    if not gates or any(g.get("result") != "pass" for g in gates):
        failures.append("release requires passing deterministic gates")
    failures.extend(integrity_failures(record))
    return failures


EXIT_MET, EXIT_FAIL, EXIT_INPUT = 0, 1, 3


class InputError(Exception):
    """The record could not be read or parsed."""


def read_record(path: Path) -> Any:
    try:
        return load(path)
    except FileNotFoundError:
        raise InputError(f"no such file: {path}") from None
    except IsADirectoryError:
        raise InputError(f"{path} is a directory, not a record") from None
    except UnicodeDecodeError:
        raise InputError(f"{path} is not UTF-8 text") from None
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror or exc}") from None
    except json.JSONDecodeError as exc:
        raise InputError(f"{path} is not valid JSON: {exc}") from None
    except Exception as exc:  # yaml.YAMLError and friends
        first = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
        raise InputError(f"{path} could not be parsed ({type(exc).__name__}): {first}") from None


def evaluate(record: dict[str, Any], pubkey: Path | None = None) -> dict[str, Any]:
    """Run every level check and return a structured report.

    Never raises for record content: malformed input is reported, not crashed on.
    """
    result = Result()
    malformed = shape_errors(record)
    if malformed:
        for err in malformed:
            result.fail("L1", f"malformed record: {err}")
        for lv in LEVELS[1:]:
            result.fail(lv, "not evaluated: record is malformed")
    else:
        for lv, check in zip(LEVELS, (check_l1, check_l2, check_l3, check_l4)):
            try:
                check(record, result)
            except Exception as exc:  # fail closed, never a traceback
                malformed.append(f"{lv} check could not evaluate the record ({type(exc).__name__}: {exc})")
                result.fail(lv, f"malformed record: {malformed[-1]}")

    status, algo, detail = ("absent", None, "")
    if not malformed:
        status, algo, detail = signature_shape(record)
    sig_errors: list[str] = []
    if pubkey is not None:
        if malformed:
            sig_errors = ["record is malformed; signature not checked"]
        else:
            try:
                sig_errors = verify_signature(record, pubkey)
            except Exception as exc:
                sig_errors = [f"signature verification error: {exc}"]
        if sig_errors:
            status = "invalid" if status == "unverified" else status
        else:
            status = "verified"
    if status == "invalid":
        result.fail("L4", "decision.signature does not verify against the given key")

    return {
        "result": result,
        "malformed": malformed,
        "signature": {
            "status": status,
            "algorithm": algo,
            "verified": status == "verified",
            "detail": detail if status in {"absent", "malformed", "unverified"} else "",
            "errors": sig_errors,
        },
    }


def level_label(level: str | None, signature_status: str) -> str:
    """Never print a bare L4 unless the signature was verified with a key."""
    if level == "L4" and signature_status != "verified":
        return "L4 (signature present, not verified)"
    return level or "none"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check an Agent Quality Record.")
    parser.add_argument(
        "--version", action="version", version=f"SuperGauge checker {CHECKER_VERSION}"
    )
    parser.add_argument("record", type=Path)
    parser.add_argument(
        "--level", choices=LEVELS, help="exit non-zero below this level"
    )
    parser.add_argument(
        "--require-ship",
        action="store_true",
        help="require L2 or higher, a ship verdict, a named actor and passing gates",
    )
    parser.add_argument(
        "--verify-signature",
        type=Path,
        metavar="KEY",
        help="verify decision.signature against a PEM or base64 public key file",
    )
    parser.add_argument(
        "--require-verified-signature",
        action="store_true",
        help=(
            "treat L4 as met only when --verify-signature validates the signature; "
            "with --require-ship, block release otherwise"
        ),
    )
    parser.add_argument("--json", action="store_true", help="print a JSON report only")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    def say(line: str = "") -> None:
        if not args.quiet and not args.json:
            print(line)

    try:
        record = read_record(args.record)
    except InputError as exc:
        if args.json:
            print(json.dumps({"checker_version": CHECKER_VERSION, "error": str(exc), "exit_code": EXIT_INPUT}))
        elif not args.quiet:
            print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT

    if not isinstance(record, dict):
        report = {"result": Result(), "malformed": shape_errors(record), "signature": {
            "status": "absent", "algorithm": None, "verified": False, "detail": "", "errors": []}}
        for lv in LEVELS:
            report["result"].fail(lv, "malformed record: " + report["malformed"][0])
    else:
        report = evaluate(record, args.verify_signature)
    result: Result = report["result"]
    sig = report["signature"]
    malformed = report["malformed"]

    reached = result.level
    if args.require_verified_signature and reached == "L4" and sig["status"] != "verified":
        result.fail("L4", "signature not verified (--require-verified-signature)")
        reached = result.level

    for lv in LEVELS:
        failures = result.failures[lv]
        mark = "pass" if not failures else "fail"
        if lv == "L4" and not failures:
            mark += " (signature verified)" if sig["status"] == "verified" else " (signature present, not verified)"
        say(f"{lv}  {mark}")
        for failure in failures:
            say(f"      {failure}")

    unknown: list[str] = []
    known = registered_measures()
    if known and not malformed and isinstance(record, dict):
        unknown = [
            str(m.get("id"))
            for m in record.get("measures") or []
            if m.get("id") not in known and not str(m.get("id", "")).startswith("x-")
        ]
        if unknown:
            say(f"\nnote: measures not in the registry: {', '.join(unknown)}")

    say(f"\nsignature: {sig['status']}" + (f" ({sig['detail']})" if sig["detail"] else ""))
    for err in sig["errors"]:
        say(f"signature invalid: {err}")
    if sig["status"] == "unverified":
        say("note: pass --verify-signature KEY to verify the signature cryptographically")
    say(f"highest level met: {level_label(reached, sig['status'])}")

    blockers: list[str] = []
    if args.require_ship and not malformed:
        blockers = release_failures(record)
        if reached is None or LEVELS.index(reached) < LEVELS.index("L2"):
            blockers.append("release requires L2 or higher")
        if args.require_verified_signature and sig["status"] != "verified":
            blockers.append("release requires a signature verified with --verify-signature")
    elif args.require_ship:
        blockers = ["release blocked: record is malformed"]
    for blocker in blockers:
        say(f"release blocked: {blocker}")

    if malformed:
        code = EXIT_INPUT
    elif blockers or sig["errors"]:
        code = EXIT_FAIL
    elif args.level and (reached is None or LEVELS.index(reached) < LEVELS.index(args.level)):
        code = EXIT_FAIL
    else:
        code = EXIT_MET

    if args.json:
        print(json.dumps({
            "checker_version": CHECKER_VERSION,
            "record_id": record.get("record_id") if isinstance(record, dict) else None,
            "highest_level": reached,
            "highest_level_label": level_label(reached, sig["status"]),
            "levels": {lv: {"pass": not result.failures[lv], "failures": result.failures[lv]} for lv in LEVELS},
            "malformed": malformed,
            "signature": sig,
            "unregistered_measures": unknown,
            "release": {"checked": args.require_ship, "permitted": args.require_ship and not blockers, "blockers": blockers},
            "exit_code": code,
        }, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
