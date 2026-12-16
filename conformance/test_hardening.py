"""Checker hardening: signature status and malformed input (checker 0.4 draft)."""

import base64
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check

HERE = Path(__file__).parent
CHECK = str(HERE / "check.py")
KEYS = HERE / "keys"
MALFORMED = HERE / "fixtures" / "malformed"


def run(*args):
    return subprocess.run(
        [sys.executable, CHECK, *map(str, args)],
        capture_output=True,
        text=True,
        check=False,
    )


def write(directory, record, name="record.json"):
    path = Path(directory) / name
    path.write_text(json.dumps(record))
    return path


class SignatureStatusTests(unittest.TestCase):
    def setUp(self):
        self.base = check.load(HERE / "examples/l4-passing.yaml")

    def test_placeholder_signatures_never_reach_l4(self):
        placeholders = [
            "fake",
            "ed25519:" + "b" * 64,  # 32 bytes, the SuperQode test placeholder
            "ed25519:" + "b" * 128,  # 64 bytes, repeated byte
            "ed25519:3045022100c1e4b6d8f0a3c5e7b9d1f4a6c8e0b3d5f7a9",
            "ecdsa-p256:3045022100a1b2c3d4e5f60718293a4b5c6d7e8f90",
            "rsa:" + "ab" * 64,
            "ed25519:not base64 or hex!",
        ]
        for value in placeholders:
            with self.subTest(signature=value):
                record = copy.deepcopy(self.base)
                record["decision"]["signature"] = value
                status, _algo, _detail = check.signature_shape(record)
                self.assertEqual(status, "malformed")
                report = check.evaluate(record)
                self.assertIn(report["result"].level, (None, "L3"))
                self.assertTrue(
                    any("malformed" in f for f in report["result"].failures["L4"])
                )

    def test_well_formed_signature_is_reported_unverified(self):
        report = check.evaluate(self.base)
        self.assertEqual(report["result"].level, "L4")
        self.assertEqual(report["signature"]["status"], "unverified")
        self.assertFalse(report["signature"]["verified"])
        proc = run(HERE / "examples/l4-passing.yaml")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("L4  pass (signature present, not verified)", proc.stdout)
        self.assertIn(
            "highest level met: L4 (signature present, not verified)", proc.stdout
        )
        self.assertNotIn("highest level met: L4\n", proc.stdout)

    def test_json_report_carries_signature_status(self):
        proc = run(HERE / "examples/l4-passing.yaml", "--json")
        report = json.loads(proc.stdout)
        self.assertEqual(report["highest_level"], "L4")
        self.assertEqual(report["signature"]["status"], "unverified")
        self.assertFalse(report["signature"]["verified"])
        self.assertEqual(
            report["highest_level_label"], "L4 (signature present, not verified)"
        )

    def test_verified_signature_prints_l4(self):
        proc = run(
            HERE / "examples/l4-passing.yaml",
            "--verify-signature",
            KEYS / "test-ed25519.pub.pem",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout)
        report = json.loads(proc.stdout)
        self.assertEqual(report["signature"]["status"], "verified")
        self.assertEqual(report["highest_level_label"], "L4")

    def test_wrong_key_or_tampered_record_fails_l4(self):
        proc = run(
            HERE / "examples/l4-factory-signed-pr.yaml",
            "--verify-signature",
            KEYS / "test-ed25519.pub.pem",
            "--json",
        )
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertEqual(report["signature"]["status"], "invalid")
        self.assertEqual(report["highest_level"], "L3")
        tampered = copy.deepcopy(self.base)
        tampered["decision"]["actor"] = "mallory@example.com"
        with tempfile.TemporaryDirectory() as d:
            proc = run(write(d, tampered), "--verify-signature", KEYS / "test-ed25519.pub.pem")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("signature invalid", proc.stdout)

    def test_require_verified_signature(self):
        example = HERE / "examples/l4-factory-signed-pr.yaml"
        self.assertEqual(run(example, "--require-ship", "--quiet").returncode, 0)
        blocked = run(example, "--require-ship", "--require-verified-signature")
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("release requires a signature verified", blocked.stdout)
        self.assertEqual(
            run(example, "--level", "L4", "--require-verified-signature", "--quiet").returncode,
            1,
        )
        ok = run(
            example,
            "--require-ship",
            "--require-verified-signature",
            "--verify-signature",
            KEYS / "test-p256.pub.pem",
        )
        self.assertEqual(ok.returncode, 0, ok.stdout)
        self.assertIn("highest level met: L4\n", ok.stdout)

    def test_raw_p256_signature_is_accepted(self):
        try:
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.asymmetric import ec
            from cryptography.hazmat.primitives.asymmetric.utils import (
                decode_dss_signature,
            )
            from cryptography.hazmat.primitives import serialization
        except ImportError:
            self.skipTest("cryptography not installed")
        priv = ec.generate_private_key(ec.SECP256R1())
        record = copy.deepcopy(self.base)
        der = priv.sign(check.canonical_signing_bytes(record), ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(der)
        raw = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        record["decision"]["signature"] = "ecdsa-p256:" + base64.b64encode(raw).decode()
        with tempfile.TemporaryDirectory() as d:
            key = Path(d) / "k.pem"
            key.write_bytes(
                priv.public_key().public_bytes(
                    serialization.Encoding.PEM,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            )
            self.assertEqual(check.verify_signature(record, key), [])


class ExampleNamingTests(unittest.TestCase):
    def test_example_filename_matches_reached_level(self):
        """examples/lN-*.yaml must reach exactly LN (needs jsonschema)."""
        for path in sorted((HERE / "examples").glob("l*-*.yaml")):
            with self.subTest(example=path.name):
                report = check.evaluate(check.load(path))
                self.assertEqual(
                    report["result"].level, path.name[:2].upper(), report["result"].failures
                )


class SignatureEncodingTests(unittest.TestCase):
    def test_candidates_are_filtered_by_algorithm_shape(self):
        raw = bytes(range(64))
        self.assertEqual(check._sig_candidates("ed25519", raw.hex()), [raw])
        self.assertEqual(
            check._sig_candidates("ed25519", base64.b64encode(raw).decode()), [raw]
        )
        # 96 hex-looking characters: hex gives 48 bytes and base64 gives 72,
        # neither of which is an ed25519 signature.
        self.assertEqual(check._sig_candidates("ed25519", "ab" * 48), [])

    def test_base64_and_hex_der_both_verify(self):
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import ec
        except ImportError:
            self.skipTest("cryptography not installed")
        base = check.load(HERE / "examples/l4-passing.yaml")
        priv = ec.generate_private_key(ec.SECP256R1())
        der = priv.sign(check.canonical_signing_bytes(base), ec.ECDSA(hashes.SHA256()))
        with tempfile.TemporaryDirectory() as d:
            key = Path(d) / "k.pem"
            key.write_bytes(priv.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
            for encoded in (der.hex(), base64.b64encode(der).decode()):
                record = copy.deepcopy(base)
                record["decision"]["signature"] = "ecdsa-p256:" + encoded
                self.assertEqual(check.verify_signature(record, key), [], encoded)


class MalformedInputTests(unittest.TestCase):
    def assert_clean_failure(self, proc, code=3):
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stdout + proc.stderr)

    def test_regression_fixtures(self):
        expected = json.loads((MALFORMED / "expected.json").read_text())
        for name, case in expected.items():
            with self.subTest(fixture=name):
                proc = run(MALFORMED / name, "--require-ship")
                self.assert_clean_failure(proc, case["exit"])
                for needle in case["messages"]:
                    self.assertIn(needle, proc.stdout)

    def test_input_errors(self):
        with tempfile.TemporaryDirectory() as d:
            bad_json = Path(d) / "bad.json"
            bad_json.write_text("[1, 2")
            bad_yaml = Path(d) / "bad.yaml"
            bad_yaml.write_text("a: [\n")
            listing = Path(d) / "list.yaml"
            listing.write_text("- a\n")
            binary = Path(d) / "bin.json"
            binary.write_bytes(b"\xff\xfe\x00")
            for path, needle in (
                (Path(d) / "missing.json", "no such file"),
                (bad_json, "not valid JSON"),
                (bad_yaml, "could not be parsed"),
                (binary, "not UTF-8"),
                (Path(d), "is a directory"),
            ):
                with self.subTest(path=path.name):
                    proc = run(path)
                    self.assert_clean_failure(proc)
                    self.assertIn(needle, proc.stderr)
            proc = run(listing, "--json")
            self.assert_clean_failure(proc)
            self.assertIn("mapping at the top level", json.loads(proc.stdout)["malformed"][0])

    def test_type_fuzz_never_crashes(self):
        base = check.load(HERE / "examples/l4-factory-signed-pr.yaml")
        wrong = ["text", 7, [1], {"a": 1}, None, True]
        paths = []

        def walk(node, path):
            if isinstance(node, dict):
                for k, v in node.items():
                    paths.append(path + [k])
                    walk(v, path + [k])
            elif isinstance(node, list):
                for i, v in enumerate(node[:2]):
                    paths.append(path + [i])
                    walk(v, path + [i])

        walk(base, [])
        for path in paths:
            for value in wrong:
                record = copy.deepcopy(base)
                node = record
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = value
                report = check.evaluate(record)  # must not raise
                self.assertIn(report["result"].level, (None, "L1", "L2", "L3", "L4"))

    def test_missing_jsonschema_fails_l1_closed(self):
        saved = sys.modules.get("jsonschema")
        sys.modules["jsonschema"] = None  # import raises ImportError
        try:
            result = check.Result()
            check.check_l1(check.load(HERE / "examples/l2-factory-ship.yaml"), result)
        finally:
            if saved is None:
                sys.modules.pop("jsonschema", None)
            else:
                sys.modules["jsonschema"] = saved
        self.assertTrue(any("jsonschema is not installed" in f for f in result.failures["L1"]))


if __name__ == "__main__":
    unittest.main()
