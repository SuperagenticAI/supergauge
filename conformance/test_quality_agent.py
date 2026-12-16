"""Quality agent binding: MCP server over stdio, advisory-only results."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent
AGENT = HERE / "quality_agent.py"
SHIP = REPO / "examples/ofs/0.2.0/expected-aqr.json"
SIGNED = HERE / "fixtures/signing/valid/jcs-p256-human-approval.json"
KEYRING = HERE / "fixtures/signing/keyring.json"


class Session:
    def __init__(self, *args):
        self.proc = subprocess.Popen(
            [sys.executable, str(AGENT), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        )
        self.next_id = 0

    def request(self, method, params=None):
        self.next_id += 1
        msg = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        if params is not None:
            msg["params"] = params
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())

    def notify(self, method):
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}) + "\n")
        self.proc.stdin.flush()

    def call(self, name, arguments):
        return self.request("tools/call", {"name": name, "arguments": arguments})["result"]

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)
        self.proc.stdout.close()
        self.proc.stderr.close()


class QualityAgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import jsonschema

        cls.schema = json.loads((REPO / "schema/quality-agent-result.schema.json").read_text())
        jsonschema.Draft202012Validator.check_schema(cls.schema)
        cls.s = Session()
        init = cls.s.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
        cls.init = init["result"]
        cls.s.notify("notifications/initialized")

    @classmethod
    def tearDownClass(cls):
        cls.s.close()

    def valid(self, result):
        import jsonschema

        self.assertFalse(result["isError"])
        data = result["structuredContent"]
        jsonschema.validate(data, self.schema)
        self.assertEqual(json.loads(result["content"][0]["text"]), data)
        self.assertIs(data["authorizationGranted"], False)
        self.assertIs(data["advisory"], True)
        return data

    def test_initialize_and_list(self):
        self.assertEqual(self.init["protocolVersion"], "2025-06-18")
        tools = self.s.request("tools/list")["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["aqr_check", "aqr_explain", "aqr_profile_floor"])
        for tool in tools:
            self.assertTrue(tool["annotations"]["readOnlyHint"])
        names = " ".join(t["name"] for t in tools)
        for word in ("sign", "approve", "ship", "merge"):
            self.assertNotIn(word, names)

    def test_check_ship_record_is_still_not_authorisation(self):
        data = self.valid(self.s.call("aqr_check", {"recordJson": SHIP.read_text(), "requireShip": True, "profile": "auto"}))
        self.assertEqual(data["checkerExitCode"], 0)
        self.assertTrue(data["meetsRequest"])
        self.assertEqual(data["highestLevel"], "L3")

    def test_check_verifies_with_inline_keyring(self):
        ring = json.loads(KEYRING.read_text())
        data = self.valid(self.s.call("aqr_check", {"recordJson": SIGNED.read_text(), "keyring": ring, "requireVerifiedSignature": True, "level": "L4"}))
        self.assertEqual(data["signatureStatus"], "verified")
        self.assertEqual(data["checkerExitCode"], 0)
        unverified = self.valid(self.s.call("aqr_check", {"recordJson": SIGNED.read_text(), "requireVerifiedSignature": True, "level": "L4"}))
        self.assertFalse(unverified["meetsRequest"])
        self.assertEqual(unverified["highestLevel"], "L3")

    def test_failing_record_is_not_a_tool_error(self):
        record = json.loads(SHIP.read_text())
        record["decision"]["verdict"] = "hold"
        data = self.valid(self.s.call("aqr_check", {"recordJson": json.dumps(record), "requireShip": True}))
        self.assertEqual(data["checkerExitCode"], 1)
        self.assertFalse(data["meetsRequest"])

    def test_explain(self):
        data = self.valid(self.s.call("aqr_explain", {"recordJson": SHIP.read_text()}))
        self.assertEqual((data["reached"], data["target"], data["targetMet"]), ("L3", "L4", False))
        self.assertEqual(data["blocking"][0]["level"], "L4")
        record = json.loads(SHIP.read_text())
        record["gates"] = [g for g in record["gates"] if g["id"] != "delivery.credential_split"]
        data = self.valid(self.s.call("aqr_explain", {"recordJson": json.dumps(record), "profile": "auto", "targetLevel": "L2"}))
        self.assertTrue(data["targetMet"])
        self.assertTrue(any("delivery.credential_split" in f for f in data["profileFailures"]))

    def test_profile_floor(self):
        data = self.valid(self.s.call("aqr_profile_floor", {"profile": "sg/software-factory", "tier": "T2"}))
        self.assertEqual(data["requirements"]["min_level"], "L4")
        self.assertEqual(data["numericFloors"], "none")

    def test_bad_requests_are_errors(self):
        for name, args in (
            ("aqr_check", {}),
            ("aqr_check", {"recordJson": "not json"}),
            ("aqr_check", {"recordJson": "{}", "approve": True}),
            ("aqr_check", {"recordJson": "{}", "level": "L9"}),
            ("aqr_profile_floor", {"profile": "sg/../../etc", "tier": "T1"}),
            ("aqr_profile_floor", {"profile": "sg/nope", "tier": "T1"}),
            ("aqr_sign", {}),
        ):
            with self.subTest(name=name, args=args):
                self.assertTrue(self.s.call(name, args)["isError"])
        self.assertEqual(self.s.request("resources/list")["error"]["code"], -32601)

    def test_malformed_record_reports_not_crashes(self):
        bad = (HERE / "fixtures/malformed/superqode-aqr_factory_l4-assurance-string.json").read_text()
        data = self.valid(self.s.call("aqr_check", {"recordJson": bad}))
        self.assertEqual(data["checkerExitCode"], 3)
        self.assertTrue(data["report"]["malformed"])

    def test_pin_mismatch_refuses_to_start(self):
        proc = subprocess.run([sys.executable, str(AGENT), "--expect-sha256", "0" * 64], capture_output=True, text=True, input="")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("does not match", proc.stderr)

    def test_agent_card_example(self):
        card = json.loads((REPO / "bindings/quality-agent/agent-card.example.json").read_text())
        for key in ("name", "description", "supportedInterfaces", "version", "capabilities", "defaultInputModes", "defaultOutputModes", "skills"):
            self.assertIn(key, card)
        ext = card["capabilities"]["extensions"][0]
        self.assertEqual(ext["uri"], "https://superqode.dev/extensions/supergauge/quality-agent/v1")
        self.assertFalse(ext["required"])
        self.assertEqual([s["id"] for s in card["skills"]], ["aqr-check", "aqr-explain", "aqr-profile-floor"])


if __name__ == "__main__":
    unittest.main()
