"""The optional verifier must be stricter than legacy profile warnings."""

import copy
import unittest
from pathlib import Path

import independent as sg


class IndependentTests(unittest.TestCase):
    def setUp(self):
        self.record = sg.check.load(
            Path(__file__).parent / "examples/l2-factory-ship.yaml"
        )
        subject = self.record["subject"]
        self.expected = {
            "candidate_id": subject["candidate"]["id"],
            "candidate": subject["candidate"]["digest"],
            "blueprint": subject["factory"]["blueprint_digest"],
        }

    def test_optional_policy(self):
        profile = "sg/software-factory"
        sg.validate_record(self.record, profile, self.expected)
        for path in ("candidate", "factory"):
            changed = copy.deepcopy(self.record)
            del changed["subject"][path]
            with self.assertRaises(sg.Blocked):
                sg.validate_record(changed, profile, self.expected)
        for key in ("measures", "gates"):
            self.record[key] = [x for x in self.record[key] if x["id"] != sg.PRESERVED]
        legacy = sg.check.profile_floor_failures(
            self.record, profile, "T1", "L2", "absent"
        )
        self.assertFalse(legacy["failures"])
        with self.assertRaisesRegex(sg.Blocked, "tests_unproven"):
            sg.validate_record(self.record, profile, self.expected)

    def test_fail_closed(self):
        for expected in (
            {"candidate": sg.sha(b"another")},
            {"blueprint": sg.sha(b"other")},
        ):
            with self.assertRaises(sg.Blocked):
                sg.validate_record(
                    self.record, "sg/software-factory", self.expected | expected
                )
        for change in (
            {"metric_custody": "agent-writable"},
            {"canaries": []},
            {"hermetic_workspace": False},
        ):
            record = copy.deepcopy(self.record)
            record["assurance"]["integrity"].update(change)
            with self.assertRaises(sg.Blocked):
                sg.validate_record(record, "sg/software-factory", self.expected)

    def test_policy(self):
        suite = [{"id": "save"}]
        policy = {
            "layers": ["browser"],
            "suite": sg.digest(suite),
            "expires": 20,
            "baseline": sg.sha(b"old"),
            "owner": "human:reviewer",
            "author": "writer",
            "omitted": {k: "static UI" for k in sg.LAYERS if k != "browser"},
        }
        sg.validate_policy(policy, suite, 10)
        for change in (
            {"author": "human:Reviewer"},
            {"expires": 10},
            {"layers": []},
            {"omitted": {}},
            {"suite": sg.sha(b"x")},
        ):
            with self.assertRaises(sg.Blocked):
                sg.validate_policy(policy | change, suite, 10)
