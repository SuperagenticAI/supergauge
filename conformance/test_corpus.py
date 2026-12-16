"""Conformance corpus, profile floors and checker pinning manifest."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import check

HERE = Path(__file__).parent


class CorpusTests(unittest.TestCase):
    def test_corpus_matches_checker(self):
        proc = subprocess.run(
            [sys.executable, str(HERE / "corpus/run_corpus.py"), "--quiet"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_corpus_detects_drift(self):
        # A checker that always claims L4 must be caught.
        fake = 'import json,sys; print(json.dumps({"highest_level_label":"L4","signature":{"status":"verified"}}))'
        proc = subprocess.run(
            [sys.executable, str(HERE / "corpus/run_corpus.py"), "--quiet",
             "--command", f"{sys.executable} -c '{fake}' {{record}}"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("DRIFT", proc.stdout)

    def test_every_case_file_exists(self):
        manifest = json.loads((HERE / "corpus/manifest.json").read_text())
        names = [c["name"] for c in manifest["cases"]]
        self.assertEqual(len(names), len(set(names)))
        for case in manifest["cases"]:
            self.assertTrue((HERE / case["record"]).is_file(), case["record"])

    def test_checker_file_hashes_are_current(self):
        proc = subprocess.run(
            [sys.executable, str(HERE / "hash_checker_files.py"), "--check"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout)


class FloorsTests(unittest.TestCase):
    def test_floors_files_validate_and_publish_no_numbers(self):
        import jsonschema
        import yaml

        schema = json.loads((HERE.parent / "schema/profile-floors.schema.json").read_text())
        for path in sorted((HERE.parent / "profiles/floors").glob("*.yaml")):
            with self.subTest(floors=path.name):
                floors = yaml.safe_load(path.read_text())
                jsonschema.validate(floors, schema)
                self.assertEqual(floors["numeric_floors"], "none")
                self.assertTrue((HERE.parent / floors["source"]).is_file())

    def test_tiers_only_add_requirements(self):
        for profile in check.available_profiles():
            floors = check.load_floors(profile)
            for lower, higher in (("T0", "T1"), ("T1", "T2")):
                low = check.tier_requirements(floors, lower)
                high = check.tier_requirements(floors, higher)
                with self.subTest(profile=profile, tiers=(lower, higher)):
                    self.assertTrue(set(low.get("gates", [])) <= set(high.get("gates", [])))
                    lv_low = check.LEVELS.index(low.get("min_level", "L1"))
                    lv_high = check.LEVELS.index(high.get("min_level", "L1"))
                    self.assertLessEqual(lv_low, lv_high)

    def test_software_factory_t1_needs_credential_split(self):
        record = check.load(HERE / "examples/l2-factory-ship.yaml")
        ok = check.profile_floor_failures(record, "sg/software-factory", None, "L2", "absent")
        self.assertEqual(ok["failures"], [])
        record["gates"] = [g for g in record["gates"] if g["id"] != "delivery.credential_split"]
        bad = check.profile_floor_failures(record, "sg/software-factory", None, "L2", "absent")
        self.assertIn("T1 requires gate delivery.credential_split", bad["failures"])

    def test_t2_needs_verified_signature_and_human_approver(self):
        record = check.load(HERE / "examples/l4-factory-signed-pr.yaml")
        unverified = check.profile_floor_failures(record, "sg/software-factory", None, "L4", "unverified")
        self.assertTrue(any("verified with --verify-signature" in f for f in unverified["failures"]))
        record["decision"]["approver"] = "agent:bot"
        agent = check.profile_floor_failures(record, "sg/software-factory", None, "L4", "verified")
        self.assertTrue(any("approver of kind human" in f for f in agent["failures"]))

    def test_unknown_profile_fails_cleanly(self):
        proc = subprocess.run(
            [sys.executable, str(HERE / "check.py"), str(HERE / "examples/l2-factory-ship.yaml"),
             "--profile", "sg/nope", "--json"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("no floors published for sg/nope", proc.stdout)


if __name__ == "__main__":
    unittest.main()
