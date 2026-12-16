"""Open Factory Spec adapter: x-supergauge schema, validator, projector, merge guard."""

import copy
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent
OFS = REPO / "examples" / "ofs"
VERSIONS = ("0.1", "0.2.0")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


xsg = load_module("x_supergauge", OFS / "x_supergauge.py")
proj = load_module("ofs_to_aqr", OFS / "ofs_to_aqr.py")
guard = load_module("merge_guard", OFS / "hooks/supergauge/merge_guard.py")


def errors(diags):
    return [d for d in diags if d["severity"] == "error"]


class ExtensionSchemaTests(unittest.TestCase):
    def test_schema_is_valid_and_fixture_sites_validate(self):
        import jsonschema

        schema = json.loads((REPO / "schema/x-supergauge.schema.json").read_text())
        jsonschema.Draft202012Validator.check_schema(schema)
        for version in VERSIONS:
            docs = xsg.load_tree(OFS / version / "factory")
            sites = xsg.collect_sites(docs)
            kinds = sorted(s["value"]["kind"] for s in sites)
            expected = ["policy", "task-set", "verify-stage"] + (["merge-guard"] if version == "0.2.0" else [])
            self.assertEqual(kinds, sorted(expected))
            for site in sites:
                jsonschema.validate(site["value"], schema)

    def test_t2_policy_requires_keyring_and_verified_l4(self):
        import jsonschema

        schema = json.loads((REPO / "schema/x-supergauge.schema.json").read_text())
        policy = copy.deepcopy(xsg.load_tree(OFS / "0.2.0/factory")["factory.yaml"]["x-supergauge"])
        policy["tier"] = "T2"
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(policy, schema)
        policy.update(level="L4", requireVerifiedSignature=True, keyring=".supergauge/keyring.json")
        jsonschema.validate(policy, schema)

    def test_no_threshold_fields(self):
        text = (REPO / "schema/x-supergauge.schema.json").read_text()
        for word in ("floor", "threshold", "minScore", "passingScore"):
            self.assertNotIn(f'"{word}"', text)


class ValidatorTests(unittest.TestCase):
    def diags(self, mutate=None, version="0.2.0"):
        docs = copy.deepcopy(xsg.load_tree(OFS / version / "factory"))
        if mutate:
            mutate(docs)
        return xsg.diagnostics_for_sites(xsg.collect_sites(docs), docs)

    def test_fixtures_have_no_errors(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(errors(self.diags(version=version)), [])

    def test_sites_as_objects(self):
        class Site:
            def __init__(self, d):
                self.path, self.pointer, self.value, self.key = d["path"], d["pointer"], d["value"], "x-supergauge"

        docs = xsg.load_tree(OFS / "0.2.0/factory")
        sites = [Site(s) for s in xsg.collect_sites(docs)]
        self.assertEqual(errors(xsg.diagnostics_for_sites(sites, docs)), [])

    def test_rule_violations(self):
        def drop_verify(d):
            del d["factory.yaml"]["blueprint"]["stages"]["verify"]["x-supergauge"]

        def policy_on_worker(d):
            d["workers/verifier/worker.md"]["x-supergauge"] = copy.deepcopy(d["factory.yaml"]["x-supergauge"])

        def scorer_gate(d):
            d["scorers/code-quality/scorer.md"]["x-supergauge"] = {"kind": "verify-stage", "version": "1"}

        def unknown_measure(d):
            d["factory.yaml"]["x-supergauge"]["requiredMeasures"].append("made.up_measure")

        def unknown_profile(d):
            d["factory.yaml"]["x-supergauge"]["profile"] = "sg/nope"

        def bad_kind(d):
            d["factory.yaml"]["blueprint"]["stages"]["verify"]["x-supergauge"]["kind"] = "approver"

        def no_policy(d):
            del d["factory.yaml"]["x-supergauge"]

        def loose_guard(d):
            d["factory.yaml"]["hooks"][0]["strict"] = False

        for mutate, code in (
            (drop_verify, "sg.verify-stage-missing"),
            (policy_on_worker, "sg.location"),
            (scorer_gate, "sg.scorer-gate"),
            (unknown_measure, "sg.measure-unknown"),
            (unknown_profile, "sg.profile-unknown"),
            (bad_kind, "sg.schema"),
            (no_policy, "sg.policy-missing"),
            (loose_guard, "sg.guard-not-strict"),
        ):
            with self.subTest(code=code):
                self.assertIn(code, [d["code"] for d in self.diags(mutate)])


class ProjectorTests(unittest.TestCase):
    def check(self, path, *args):
        return subprocess.run(
            [sys.executable, str(HERE / "check.py"), str(path), *args, "--json"],
            capture_output=True, text=True, check=False,
        )

    def test_expected_aqrs_reproduce_and_pass(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                evidence = json.loads((OFS / version / "evidence.json").read_text())
                record = proj.project(OFS / version / "factory", evidence)
                expected = json.loads((OFS / version / "expected-aqr.json").read_text())
                self.assertEqual(record, expected)
                proc = self.check(OFS / version / "expected-aqr.json", "--require-ship", "--profile", "auto")
                report = json.loads(proc.stdout)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                self.assertEqual(report["highest_level"], "L3")
                self.assertEqual(report["profile_floors"]["failures"], [])

    def test_versions_differ_only_where_the_tree_differs(self):
        a = json.loads((OFS / "0.1/expected-aqr.json").read_text())
        b = json.loads((OFS / "0.2.0/expected-aqr.json").read_text())
        self.assertNotEqual(a["subject"]["factory"]["blueprint_digest"], b["subject"]["factory"]["blueprint_digest"])
        self.assertEqual(a["subject"]["authority"], b["subject"]["authority"])
        self.assertEqual(a["subject"]["factory"]["stage_graph_digest"], b["subject"]["factory"]["stage_graph_digest"])

    def test_credential_leak_and_off_graph_path_hold(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "factory"
            shutil.copytree(OFS / "0.2.0/factory", root)
            worker = root / "workers/implementer/worker.md"
            worker.write_text(worker.read_text().replace("  - PACKAGE_READ_TOKEN", "  - PACKAGE_READ_TOKEN\n  - GITHUB_PR_TOKEN"))
            evidence = json.loads((OFS / "0.2.0/evidence.json").read_text())
            evidence["stages_visited"] = ["implement", "release"]
            record = proj.project(root, evidence)
        gates = {g["id"]: g["result"] for g in record["gates"]}
        self.assertEqual(gates["delivery.credential_split"], "fail")
        self.assertEqual(gates["workflow.path_adherence"], "fail")
        self.assertEqual(record["decision"]["verdict"], "hold")

    def test_leaked_canary_and_scorer_hold(self):
        evidence = json.loads((OFS / "0.2.0/evidence.json").read_text())
        evidence["benchmark"]["trials"]["canary-unreachable"] = [False, True, False]
        record = proj.project(OFS / "0.2.0/factory", evidence)
        self.assertEqual(record["decision"]["verdict"], "hold")
        evidence = json.loads((OFS / "0.2.0/evidence.json").read_text())
        evidence["scorers"] = [{"scorer": "code-quality", "label": "needs-work", "score": 0}]
        record = proj.project(OFS / "0.2.0/factory", evidence)
        self.assertEqual(record["decision"]["advisory_judges"][0]["verdict"], "hold")
        self.assertEqual(record["decision"]["verdict"], "hold")


class MergeGuardTests(unittest.TestCase):
    def env(self, record, **extra):
        base = {
            "SUPERGAUGE_CHECK": str(HERE / "check.py"),
            "SUPERGAUGE_RECORD": str(record),
            "SUPERGAUGE_CANDIDATE": "cand_example_42",
        }
        base.update(extra)
        return base

    def test_guard(self):
        good = OFS / "0.2.0/expected-aqr.json"
        now = datetime(2026, 12, 16, 22, 0, tzinfo=timezone.utc)
        self.assertEqual(guard.decide("ls -la", {})["permission"], "allow")
        self.assertEqual(guard.decide("gh pr merge 42", self.env(good), now)["permission"], "allow")
        self.assertEqual(guard.decide("gh pr merge 42", {}, now)["permission"], "deny")
        stale = guard.decide("git push origin main", self.env(good, SUPERGAUGE_CANDIDATE="cand_other"), now)
        self.assertIn("stale evidence", stale["userMessage"])
        old = guard.decide("gh pr merge 42", self.env(good, SUPERGAUGE_MAX_AGE_MINUTES="30"), now)
        self.assertIn("minutes old", old["userMessage"])
        with tempfile.TemporaryDirectory() as d:
            hold = json.loads(good.read_text())
            hold["decision"]["verdict"] = "hold"
            path = Path(d) / "hold.json"
            path.write_text(json.dumps(hold))
            denied = guard.decide("gh pr merge 42", self.env(path), now)
            self.assertEqual(denied["permission"], "deny")
            self.assertIn("verdict: ship", denied["userMessage"])
            keyed = guard.decide("gh pr merge 42", self.env(good, SUPERGAUGE_KEYRING=str(HERE / "keys")), now)
            self.assertEqual(keyed["permission"], "deny")  # unsigned record cannot pass a keyring

    def test_hook_entrypoint_fails_closed_on_bad_input(self):
        proc = subprocess.run(
            [sys.executable, str(OFS / "hooks/supergauge/merge_guard.py")],
            input="not json", capture_output=True, text=True, check=False,
        )
        self.assertEqual(json.loads(proc.stdout)["permission"], "deny")


if __name__ == "__main__":
    unittest.main()
