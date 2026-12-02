"""Run shared release-policy, factory schema, integrity, and signature tests."""

import base64
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check


class ReleasePolicyTests(unittest.TestCase):
    def test_shared_cases(self):
        cases = json.loads(
            (Path(__file__).parent / "fixtures/release-policy.json").read_text()
        )
        for case in cases:
            with self.subTest(case=case["name"]):
                record = case["record"]
                result = check.Result()
                for validate in (
                    check.check_l1,
                    check.check_l2,
                    check.check_l3,
                    check.check_l4,
                ):
                    validate(record, result)
                self.assertEqual(result.level, case["level"], result.failures)
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "record.json"
                    path.write_text(json.dumps(record))
                    process = subprocess.run(
                        [
                            sys.executable,
                            str(Path(check.__file__)),
                            str(path),
                            "--level",
                            "L1",
                            "--require-ship",
                            "--quiet",
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        process.returncode,
                        0 if case["release_permitted"] else 1,
                        process.stdout + process.stderr,
                    )

    def test_factory_examples_conform_to_schema_and_levels(self):
        examples = Path(__file__).parent / "examples"
        for name, expected in (
            ("l2-factory-ship.yaml", "L2"),
            ("l4-factory-signed-pr.yaml", "L4"),
        ):
            with self.subTest(example=name):
                record = check.load(examples / name)
                result = check.Result()
                for validate in (
                    check.check_l1,
                    check.check_l2,
                    check.check_l3,
                    check.check_l4,
                ):
                    validate(record, result)
                self.assertEqual(result.level, expected, result.failures)
                self.assertEqual(check.release_failures(record), [])

    def test_rfc0005_integrity_violations_block_ship(self):
        base = check.load(Path(__file__).parent / "examples/l2-factory-ship.yaml")

        canary_fail = copy.deepcopy(base)
        canary_fail["assurance"]["integrity"]["canaries"] = [
            {"id": "canary_unpassable_01", "expected": "fail", "observed": "pass"}
        ]
        res = check.Result()
        check.check_l1(canary_fail, res)
        check.check_l2(canary_fail, res)
        self.assertEqual(res.level, "L1", res.failures)
        self.assertTrue(any("canary mismatch" in f for f in res.failures["L2"]))

        override_fail = copy.deepcopy(base)
        override_fail["assurance"]["integrity"]["mechanical_override"] = True
        res = check.Result()
        check.check_l1(override_fail, res)
        check.check_l2(override_fail, res)
        self.assertTrue(res.failures["L1"] or res.failures["L2"])
        self.assertTrue(check.release_failures(override_fail))

        custody_fail = copy.deepcopy(base)
        custody_fail["assurance"]["integrity"]["metric_custody"] = "agent-writable"
        res = check.Result()
        check.check_l1(custody_fail, res)
        check.check_l2(custody_fail, res)
        self.assertTrue(res.failures["L1"] or res.failures["L2"])
        self.assertTrue(check.release_failures(custody_fail))

        judge_hold_ship = copy.deepcopy(base)
        judge_hold_ship["decision"]["advisory_judges"] = [
            {"id": "reviewer", "model": "claude-opus-5", "verdict": "hold"}
        ]
        res = check.Result()
        check.check_l1(judge_hold_ship, res)
        check.check_l2(judge_hold_ship, res)
        self.assertEqual(res.level, "L1", res.failures)
        self.assertTrue(any("contradicts advisory judge" in f for f in res.failures["L2"]))

    def test_verify_signature_ed25519_and_ecdsa_p256(self):
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import ec, ed25519
        except ImportError:
            self.skipTest("cryptography not installed")

        base = check.load(Path(__file__).parent / "examples/l4-factory-signed-pr.yaml")

        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)

            # Ed25519 PEM
            ed_priv = ed25519.Ed25519PrivateKey.generate()
            ed_pub = tmp / "ed25519.pub"
            ed_pub.write_bytes(
                ed_priv.public_key().public_bytes(
                    serialization.Encoding.PEM,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            )
            ed_rec = copy.deepcopy(base)
            sig = ed_priv.sign(check.canonical_signing_bytes(ed_rec))
            ed_rec["decision"]["signature"] = f"ed25519:{sig.hex()}"
            self.assertEqual(check.verify_signature(ed_rec, ed_pub), [])

            tampered = copy.deepcopy(ed_rec)
            tampered["decision"]["actor"] = "mallory@example.com"
            self.assertTrue(check.verify_signature(tampered, ed_pub))

            # ECDSA P-256 raw base64 X962 (Touch ID / SuperQode format)
            ec_priv = ec.generate_private_key(ec.SECP256R1())
            ec_pub = tmp / "p256.b64"
            ec_pub.write_text(
                base64.b64encode(
                    ec_priv.public_key().public_bytes(
                        serialization.Encoding.X962,
                        serialization.PublicFormat.UncompressedPoint,
                    )
                ).decode("ascii")
            )
            ec_rec = copy.deepcopy(base)
            ec_sig = ec_priv.sign(
                check.canonical_signing_bytes(ec_rec), ec.ECDSA(hashes.SHA256())
            )
            ec_rec["decision"]["signature"] = (
                f"ecdsa-p256:{base64.b64encode(ec_sig).decode('ascii')}"
            )
            self.assertEqual(check.verify_signature(ec_rec, ec_pub), [])


if __name__ == "__main__":
    unittest.main()
