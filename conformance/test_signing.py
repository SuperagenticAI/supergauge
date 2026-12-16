"""RFC 0010 signing and approval contract."""

import base64
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import check

HERE = Path(__file__).parent
SIGNING = HERE / "fixtures" / "signing"
KEYRING = SIGNING / "keyring.json"


def run(*args):
    return subprocess.run(
        [sys.executable, str(HERE / "check.py"), *map(str, args)],
        capture_output=True,
        check=False,
    )


class JcsTests(unittest.TestCase):
    def test_vectors(self):
        for case in json.loads((HERE / "fixtures/jcs-vectors.json").read_text()):
            with self.subTest(case=case["name"]):
                value = json.loads(case["input"])
                self.assertEqual(check.jcs(value).decode("utf-8"), case["output"])

    def test_numbers(self):
        for value, text in [
            (0.0, "0"), (-0.0, "0"), (1.0, "1"), (-1.5, "-1.5"), (1e21, "1e+21"),
            (1e20, "100000000000000000000"), (1e-7, "1e-7"), (1e-6, "0.000001"),
            (123456789.125, "123456789.125"), (5e-324, "5e-324"),
            (1.7976931348623157e308, "1.7976931348623157e+308"), (2**53 - 1, "9007199254740991"),
        ]:
            with self.subTest(value=value):
                self.assertEqual(check._jcs_number(value), text)

    def test_rejects_unrepresentable(self):
        for bad in (float("nan"), float("inf"), 2**53 + 10, {1: "a"}, {"a": {1, 2}}):
            with self.subTest(value=repr(bad)):
                with self.assertRaises(check.CanonicalizationError):
                    check.jcs(bad)

    def test_utf16_key_order(self):
        # U+1F600 (surrogate pair D83D) sorts before U+FB33 in UTF-16, after it in code points.
        value = {"\ufb33": 1, "\U0001f600": 2}
        self.assertEqual(check.jcs(value).decode(), '{"\U0001f600":2,"\ufb33":1}')


class SigningFixtureTests(unittest.TestCase):
    def test_expected_outcomes(self):
        expected = json.loads((SIGNING / "expected.json").read_text())
        for name, case in expected.items():
            with self.subTest(fixture=name):
                proc = run(SIGNING / name, "--verify-signature", KEYRING, "--require-ship", "--json")
                out = proc.stdout.decode()
                self.assertNotIn("Traceback", out + proc.stderr.decode())
                report = json.loads(out)
                self.assertEqual(proc.returncode, case["exit"], out)
                self.assertEqual(report["highest_level_label"], case["level"], out)
                self.assertEqual(report["signature"]["status"], case["signature"], out)
                text = json.dumps(report)
                for needle in case.get("messages", []):
                    self.assertIn(needle, text)

    def test_unverified_without_key(self):
        proc = run(SIGNING / "valid/jcs-p256-human-approval.json", "--json")
        report = json.loads(proc.stdout)
        self.assertEqual(report["signature"]["status"], "unverified")
        self.assertEqual(report["highest_level_label"], "L4 (signature present, not verified)")

    def test_single_key_file_and_directory(self):
        record = SIGNING / "valid/jcs-p256-human-approval.json"
        self.assertEqual(run(record, "--verify-signature", HERE / "keys/test-p256.pub.pem").returncode, 0)
        self.assertEqual(run(record, "--verify-signature", HERE / "keys").returncode, 0)
        self.assertEqual(run(record, "--verify-signature", HERE / "keys/test-ed25519.pub.pem").returncode, 1)

    def test_embedded_dsse_and_envelope_share_one_signature(self):
        embedded = json.loads((SIGNING / "valid/dsse-embedded-ed25519.json").read_text())
        envelope = json.loads((SIGNING / "valid/dsse-envelope-ed25519.json").read_text())
        self.assertEqual(embedded["decision"]["signature"].split(":", 1)[1], envelope["signatures"][0]["sig"])
        body = base64.b64decode(envelope["payload"])
        self.assertEqual(body, check.jcs(check.unsigned_record(embedded)))
        self.assertEqual(check.record_digest(embedded), "sha256:" + __import__("hashlib").sha256(body).hexdigest())

    def test_signing_payload_cli_round_trip(self):
        try:
            from cryptography.hazmat.primitives.asymmetric import ed25519
        except ImportError:
            self.skipTest("cryptography not installed")
        record = json.loads((SIGNING / "valid/jcs-ed25519-ci.json").read_text())
        priv = ed25519.Ed25519PrivateKey.generate()
        record["decision"].pop("signature")
        record["decision"]["signing"]["keyid"] = check.keyid_for(priv.public_key())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "r.json"
            path.write_text(json.dumps(record))
            payload = run(path, "--signing-payload").stdout
            self.assertEqual(payload, check.jcs(record))
            record["decision"]["signature"] = "ed25519:" + base64.b64encode(priv.sign(payload)).decode()
            path.write_text(json.dumps(record))
            from cryptography.hazmat.primitives import serialization
            key = Path(d) / "k.pem"
            key.write_bytes(priv.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
            self.assertEqual(check.verify_signature(record, key), [])

    def test_legacy_records_still_verify(self):
        proc = run(SIGNING / "valid/legacy-sorted-keys-p256.json", "--verify-signature", KEYRING)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(b"legacy sorted-keys signing", proc.stdout)

    def test_rfc0010_schemes_require_base64(self):
        rec = json.loads((SIGNING / "valid/jcs-ed25519-ci.json").read_text())
        raw = base64.b64decode(rec["decision"]["signature"].split(":", 1)[1])
        rec["decision"]["signature"] = "ed25519:" + raw.hex()
        status, _algo, _detail = check.signature_shape(rec)
        self.assertEqual(status, "malformed")

    def test_identity_rules(self):
        rec = json.loads((SIGNING / "valid/jcs-p256-human-approval.json").read_text())
        self.assertEqual(check.identity_failures(rec), [])
        rec["decision"]["approver"] = "priya"
        self.assertTrue(check.identity_failures(rec))
        rec["decision"]["approver"] = "agent:bot"
        self.assertTrue(any("agent may never approve" in f for f in check.release_failures(rec)))


if __name__ == "__main__":
    unittest.main()
