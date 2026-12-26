"""Conformance checks that do not require a browser, project secrets or SuperQode."""

import json
import tempfile
import unittest
from pathlib import Path

import external_gate
import independent as sg
import rollout
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class ExternalTests(unittest.TestCase):
    def test_certificate_and_artifact(self):
        key = Ed25519PrivateKey.generate()
        record = sg.check.load(Path(__file__).parent / "examples/l2-factory-ship.yaml")
        subject = record["subject"]
        expected = {
            "profile": "sg/software-factory",
            "candidate_id": subject["candidate"]["id"],
            "candidate": subject["candidate"]["digest"],
            "blueprint": subject["factory"]["blueprint_digest"],
            "producer": sg.digest(record),
            "build": sg.sha(b"notes"),
            "nonce": "fresh",
            "verifier_key": key.public_key().public_bytes_raw().hex(),
        }
        claims = {
            "context": sg.digest(expected),
            "receipt": sg.sha(b"receipt"),
            "issued": 100,
            "expires": 999,
        }
        cert = {
            "payload": claims,
            "signature": key.sign(sg.check.jcs(["acceptance/1", claims])).hex(),
        }
        self.assertEqual(
            external_gate.verify(expected, cert, record, b"notes", 101),
            claims["receipt"],
        )
        for override, html, now in [
            ({}, b"new", 100),
            ({}, b"notes", 999),
            ({"nonce": "other"}, b"notes", 102),
        ]:
            with self.assertRaises(sg.Blocked):
                external_gate.verify(expected | override, cert, record, html, now)
        with self.assertRaises(InvalidSignature):
            external_gate.verify(
                expected, cert | {"signature": "00" * 64}, record, b"notes", 100
            )

    def test_missing_state_is_a_hold(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "trust.json").write_text(json.dumps({}))
            for action in ("prepare", "promote", "export", "rollback", "revoke"):
                with self.assertRaises(sg.Blocked):
                    rollout.execute(home, action)
