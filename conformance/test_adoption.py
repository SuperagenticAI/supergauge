"""Adoption surfaces: GitHub Action, OTel v2 pin, AIUC-1 Q4 and Art. 50 fields."""

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).parent
REPO = HERE.parent
ACTION = REPO / ".github/actions/aqr-check"
sys.path.insert(0, str(HERE))
import check  # noqa: E402

EXPORT = HERE / "examples/l2-assurance-export.yaml"
BT = chr(96)


def levels(record):
    report = check.evaluate(record)
    return report["result"].level, report["result"].failures


class EvidenceFieldTests(unittest.TestCase):
    def base(self):
        return yaml.safe_load(EXPORT.read_text())

    def test_export_example_carries_new_fields_and_stays_l2(self):
        record = self.base()
        self.assertEqual(record["assurance"]["third_party"][0]["scope"], ["security"])
        self.assertIn("transparency", record["export"])
        self.assertEqual(record["export"]["profiles"][0]["standard_cut"], "2026-10-15")
        self.assertEqual(levels(record)[0], "L2")

    def test_third_party_must_bind_to_a_subject_digest(self):
        record = self.base()
        record["assurance"]["third_party"][0]["subject_digest"] = "sha256:" + "ab" * 32
        level, failures = levels(record)
        self.assertEqual(level, "L1")
        self.assertTrue(any("third_party[0].subject_digest" in f for f in failures["L2"]))

    def test_third_party_shape_is_schema_checked(self):
        record = self.base()
        record["assurance"]["third_party"][0]["provider"] = "Independent Lab"
        self.assertIsNone(levels(record)[0])
        record = self.base()
        record["assurance"]["third_party"][0]["scope"] = ["vibes"]
        self.assertIsNone(levels(record)[0])

    def test_model_change_regression_needs_bound_baseline(self):
        record = self.base()
        entry = {"id": "reliability.model_change_regression", "value": True, "n": 12,
                 "baseline": {"id": "example-model-a", "value": 0.8, "measure": "task.completion", "candidate_value": 0.83, "regressions": []}}
        record["measures"].append(entry)
        level, failures = levels(record)
        self.assertTrue(any("without assurance.model_change" in f for f in failures["L2"]))
        change = {"change_kind": "fine-tune", "baseline_model": {"id": "example-model-a"},
                  "candidate_model": {"id": "example-model-a-ft"}, "baseline_results_digest": "sha256:" + "cd" * 32,
                  "manifest_digest": "sha256:" + "ef" * 32}
        record["assurance"]["model_change"] = change
        level, failures = levels(record)
        self.assertTrue(any("differs from task_set.manifest_digest" in f for f in failures["L2"]))
        change["manifest_digest"] = record["task_set"]["manifest_digest"]
        record["gates"].append({"id": "reliability.model_change_regression", "result": "pass"})
        self.assertEqual(levels(record)[0], "L2")

    def test_transparency_fields(self):
        record = self.base()
        record["export"]["transparency"]["delegation"]["principal"] = "someone"
        self.assertIsNone(levels(record)[0])
        record = self.base()
        record["export"]["transparency"]["surfaces"][0]["disclosure"] = "maybe"
        self.assertIsNone(levels(record)[0])

    def test_semconv_pin_field(self):
        record = self.base()
        record["assurance"]["evidence"]["semconv"] = "genai/v0.1.0"
        self.assertEqual(levels(record)[0], "L2")

    def test_new_evidence_blocks_are_not_measures(self):
        registered = check.registered_measures()
        for block in ("assurance.third_party", "assurance.model_change", "export.transparency"):
            self.assertNotIn(block, registered)
        self.assertIn("reliability.model_change_regression", registered)
        self.assertNotIn("reliability.model_change_regression", check.MODEL_GRADED)


class SpecCountTests(unittest.TestCase):
    WORDS = {39: "Thirty-nine", 40: "Forty", 41: "Forty-one", 36: "thirty-six", 37: "thirty-seven", 38: "thirty-eight"}

    def test_spec_measure_count_matches_registry(self):
        files = [f for f in sorted((REPO / "measures").glob("*.md")) if f.name != "README.md"]
        det = sum(1 for f in files if re.search(r"^type:\s*deterministic", f.read_text(), re.M))
        spec = (REPO / "SPEC.md").read_text()
        self.assertIn(f"{self.WORDS[len(files)]} measures, {self.WORDS[det]} of them deterministic.", spec)
        for f in files:
            self.assertIn(BT + f.stem + BT, spec, f.stem)


class DocsPinTests(unittest.TestCase):
    def test_otel_v2_pin(self):
        text = (REPO / "rfcs/0001-otel-evidence-mapping.md").read_text()
        self.assertIn("semantic-conventions-genai/releases/tag/v0.1.0", text)
        self.assertIn("d0e74ba6c48bcc4ded473b1828a8212f06b23753", text)
        self.assertIn("gen_ai.invoke_agent.internal", text)
        self.assertIn("Replaces " + BT + "gen_ai.workflow.name", text)
        self.assertIn("**Development**", text)

    def test_aiuc_q4_rows(self):
        text = (REPO / "packs/aiuc-1.md").read_text()
        for needle in ('standard_cut: "2026-10-15"', 'next_cut: "2027-01-15"', "A009", "E018", "C002.4", "D003.4",
                       "assurance.third_party", "reliability.model_change_regression", "https://standard.aiuc-1.com/changelog"):
            self.assertIn(needle, text)

    def test_no_em_dashes_in_new_files(self):
        for path in (ACTION / "action.yml", ACTION / "run_check.py", ACTION / "selftest/aqr-action-selftest.yml",
                     REPO / "measures/reliability.model_change_regression.md", REPO / "packs/aiuc-1.md", REPO / "packs/eu-art50.md"):
            self.assertNotIn("\u2014", path.read_text(), str(path))


class ActionTests(unittest.TestCase):
    def run_action(self, **inputs):
        with tempfile.TemporaryDirectory() as d:
            env = {k: v for k, v in os.environ.items() if not k.startswith("SG_")}
            env.update({"SG_ROOT": str(REPO), "GITHUB_OUTPUT": f"{d}/out", "GITHUB_STEP_SUMMARY": f"{d}/summary"})
            env.update({f"SG_{k.upper()}": v for k, v in inputs.items()})
            proc = subprocess.run([sys.executable, str(ACTION / "run_check.py")], env=env, cwd=REPO,
                                  capture_output=True, text=True, check=False)
            outp, summ = Path(f"{d}/out"), Path(f"{d}/summary")
            out = dict(line.split("=", 1) for line in outp.read_text().splitlines()) if outp.exists() else {}
            summary = summ.read_text() if summ.exists() else ""
        return proc.returncode, out, summary

    def test_pass_fail_and_malformed(self):
        code, out, summary = self.run_action(record="examples/ofs/0.2.0/expected-aqr.json", require_ship="true", profile="auto")
        self.assertEqual((code, out["level"]), (0, "L3"))
        self.assertIn("**Result: met**", summary)
        code, out, summary = self.run_action(record="conformance/fixtures/signing/invalid/tampered-after-signing.json",
                                             level="L4", keyring="conformance/fixtures/signing/keyring.json", require_verified="true")
        self.assertEqual((code, out["signature-status"]), (1, "invalid"))
        self.assertIn("does not verify", summary)
        code, out, _ = self.run_action(record="conformance/fixtures/malformed/superqode-aqr_factory_l4-assurance-string.json")
        self.assertEqual((code, out["exit-code"]), (3, "3"))
        code, _, _ = self.run_action(record="")
        self.assertEqual(code, 3)

    def test_action_definition(self):
        action = yaml.safe_load((ACTION / "action.yml").read_text())
        self.assertEqual(action["runs"]["using"], "composite")
        for step in action["runs"]["steps"]:
            self.assertNotIn("$" + "{{ inputs", step.get("run", ""), "inputs must reach scripts through env")
        self.assertEqual(set(action["outputs"]), {"exit-code", "level", "record-digest", "signature-status"})
        wf = yaml.safe_load((ACTION / "selftest/aqr-action-selftest.yml").read_text())
        uses = [s.get("uses") for s in wf["jobs"]["selftest"]["steps"]]
        self.assertGreaterEqual(uses.count("./.github/actions/aqr-check"), 4)


if __name__ == "__main__":
    unittest.main()
