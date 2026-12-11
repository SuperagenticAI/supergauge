"""Shared app-profile vectors, including imported records."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import check


class ApplicationProfileTests(unittest.TestCase):
    def test_profile_vectors(self):
        cases = json.loads(
            (Path(__file__).parent / "fixtures/app-verification.json").read_text()
        )
        for case in cases:
            with self.subTest(case=case["name"]):
                result = check.Result()
                for validate in (
                    check.check_l1,
                    check.check_l2,
                    check.check_l3,
                    check.check_l4,
                ):
                    validate(case["record"], result)
                self.assertEqual(result.level, case["level"], result.failures)


def test_checker_identifies_development_version():
    result = subprocess.run(
        [sys.executable, str(Path(__file__).parent / "check.py"), "--version"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "0.3.0.dev0" in result.stdout
