#!/usr/bin/env python3
"""Regenerate the RFC 0010 signing fixtures.

    python conformance/fixtures/signing/generate.py PRIVATE_KEY_DIR

PRIVATE_KEY_DIR holds ed25519.pem and p256.pem (PKCS#8, unencrypted test keys
that are never committed). Missing keys are generated there. Only the public
halves are written into this directory, as keyring.json and ../../keys/.
"""

from __future__ import annotations

import base64
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFORMANCE = HERE.parents[1]
sys.path.insert(0, str(CONFORMANCE))

import check  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, ed25519  # noqa: E402

HUMAN = "human:release-owner@example.com"
CI = "ci:supergauge-fixtures"


def private_keys(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    for name, make in (
        ("ed25519.pem", ed25519.Ed25519PrivateKey.generate),
        ("p256.pem", lambda: ec.generate_private_key(ec.SECP256R1())),
    ):
        path = directory / name
        if not path.exists():
            path.write_bytes(
                make().private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
    load = lambda n: serialization.load_pem_private_key((directory / n).read_bytes(), None)
    return load("ed25519.pem"), load("p256.pem")


def pem(key) -> str:
    return key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()


def sign(key, payload: bytes) -> bytes:
    if isinstance(key, ed25519.Ed25519PrivateKey):
        return key.sign(payload)
    return key.sign(payload, ec.ECDSA(hashes.SHA256()))


def embed(record, key, scheme, signer):
    rec = copy.deepcopy(record)
    algo = "ed25519" if isinstance(key, ed25519.Ed25519PrivateKey) else "ecdsa-p256"
    rec["decision"].pop("signature", None)
    rec["decision"]["signing"] = {
        "scheme": scheme,
        "keyid": check.keyid_for(key.public_key()),
        "signer": signer,
    }
    _scheme, payload = check.signing_payload(rec)
    rec["decision"]["signature"] = f"{algo}:{base64.b64encode(sign(key, payload)).decode()}"
    return rec


def write(name: str, document) -> None:
    (HERE / name).parent.mkdir(parents=True, exist_ok=True)
    (HERE / name).write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n")


def main() -> None:
    ed, p256 = private_keys(Path(sys.argv[1]))
    write(
        "keyring.json",
        {
            "keys": [
                {"identity": HUMAN, "keyid": check.keyid_for(p256.public_key()), "public_key": pem(p256)},
                {"identity": CI, "keyid": check.keyid_for(ed.public_key()), "public_key": pem(ed)},
            ]
        },
    )
    base = check.load(CONFORMANCE / "examples/l4-factory-signed-pr.yaml")
    base["decision"].pop("signature", None)
    base["decision"]["actor"] = "service:example-factory-gauge"
    base["decision"]["approver"] = HUMAN
    base["decision"]["approval"] = {"approved_at": "2026-12-16T18:00:00Z", "method": "hardware-key"}
    base["subject"]["agent"] = "example-factory \u2192 coder"  # non-ASCII on purpose

    human = embed(base, p256, "jcs", HUMAN)
    write("valid/jcs-p256-human-approval.json", human)

    ci = copy.deepcopy(base)
    ci["decision"]["approver"] = CI
    ci["decision"].pop("approval")
    write("valid/jcs-ed25519-ci.json", embed(ci, ed, "jcs", CI))

    dsse_rec = embed(ci, ed, "dsse", CI)
    write("valid/dsse-embedded-ed25519.json", dsse_rec)
    unsigned = check.unsigned_record(dsse_rec)
    body = check.jcs(unsigned)
    sig = dsse_rec["decision"]["signature"].split(":", 1)[1]
    write(
        "valid/dsse-envelope-ed25519.json",
        {
            "payloadType": check.AQR_PAYLOAD_TYPE,
            "payload": base64.b64encode(body).decode(),
            "signatures": [{"keyid": check.keyid_for(ed.public_key()), "sig": sig}],
        },
    )

    legacy = copy.deepcopy(base)
    legacy["subject"]["agent"] = "example-factory"
    legacy["decision"]["actor"] = "release-owner@example.com"
    legacy["decision"].pop("approver")
    legacy["decision"].pop("approval")
    legacy["decision"]["signature"] = "ecdsa-p256:" + base64.b64encode(
        sign(p256, check.canonical_signing_bytes(legacy))
    ).decode()
    write("valid/legacy-sorted-keys-p256.json", legacy)

    tampered = copy.deepcopy(human)
    tampered["decision"]["rolls_back_to"] = "sha256:" + "1" * 64
    write("invalid/tampered-after-signing.json", tampered)

    mismatch = embed(base, ed, "jcs", CI)  # human approver, CI signer
    write("invalid/signer-is-not-human-approver.json", mismatch)

    wrong_identity = embed(base, ed, "jcs", HUMAN)  # CI key claims the human's identity
    write("invalid/key-identity-mismatch.json", wrong_identity)

    unknown = copy.deepcopy(human)
    unknown["decision"]["signing"]["keyid"] = "sha256:" + "ab" * 32
    write("invalid/unknown-keyid.json", unknown)  # also breaks the signature

    agent = copy.deepcopy(ci)
    agent["decision"]["approver"] = "agent:reviewer-bot"
    write("invalid/agent-approver.json", embed(agent, ed, "jcs", CI))

    loose = {
        "payloadType": check.AQR_PAYLOAD_TYPE,
        "payload": base64.b64encode(json.dumps(unsigned, indent=1).encode()).decode(),
        "signatures": [{"keyid": check.keyid_for(ed.public_key()), "sig": sig}],
    }
    write("invalid/dsse-noncanonical-payload.json", loose)

    keys = CONFORMANCE / "keys"
    (keys / "test-ed25519.pub.pem").write_text(pem(ed))
    (keys / "test-p256.pub.pem").write_text(pem(p256))
    print("fixtures written")


if __name__ == "__main__":
    main()
