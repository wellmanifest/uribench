# SPDX-License-Identifier: Apache-2.0
"""Tests for wellmanifest/uribench deterministic 9-class anomaly classifier (URIBENCH-ANOM-002)."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "standard"))

import anomaly_classifier as ac


class AnomalyClassifierTests(unittest.TestCase):
    def _policy(self) -> dict:
        return json.loads((ROOT / "examples" / "uribench-policy.json").read_text(encoding="utf-8"))

    def _assert_hold(self, result: dict) -> None:
        self.assertEqual(result["schema"], ac.ANOMALY_RESULT_SCHEMA)
        self.assertEqual(result["authority"], ac.AUTHORITY)
        self.assertIs(result["grants_execution_authority"], False)
        self.assertIs(result["execution_allowed"], False)
        self.assertEqual(result["production_gate"], "HOLD")

    def test_all_nine_classes_individually(self) -> None:
        cases = (
            ({"tool_missing": True}, "environment_or_tool_unevaluable", True, "halt_and_remediate_env"),
            ({"complexity_smuggled": True}, "complexity_smuggling", False, "reject_and_decompose"),
            ({"schema_errors": 2}, "contract_or_schema_drift", False, "reconcile_contract_schema"),
            ({"out_of_scope_files": 1}, "scope_creep_drift", False, "narrow_scope_to_ticket"),
            ({"failing_tests": 3}, "behavioral_test_regression", False, "fix_regressed_behavior"),
            ({"missing_tests": True}, "missing_test_or_unreproduced", False, "add_reproducing_test"),
            ({"ruff_delta": 1}, "lint_or_style_regression", False, "fix_lint_regression"),
            ({"cyclomatic_complexity_max": 16}, "complexity_hotspot", False, "refactor_hotspot"),
            ({"duplicate_blocks_delta": 2}, "duplicate_or_coupling_bloat", False, "deduplicate_and_decouple"),
        )
        for signals, expected_class, expected_halt, expected_action in cases:
            with self.subTest(expected_class=expected_class):
                res = ac.classify_anomaly(signals)
                self._assert_hold(res)
                self.assertEqual(res["primary_class"], expected_class)
                self.assertEqual(res["matched_classes"], [expected_class])
                self.assertIs(res["fail_closed_halt"], expected_halt)
                self.assertEqual(res["recommended_action"], expected_action)
                self.assertTrue(res["classification_digest"].startswith("sha256:"))

    def test_environment_unevaluable_takes_highest_precedence(self) -> None:
        res = ac.classify_anomaly({
            "failing_tests": 4,
            "ruff_delta": 5,
            "complexity_smuggled": True,
            "halt_reasons": ["pytest unavailable"],
        })
        self._assert_hold(res)
        self.assertEqual(res["primary_class"], "environment_or_tool_unevaluable")
        self.assertIs(res["fail_closed_halt"], True)
        self.assertEqual(res["recommended_action"], "halt_and_remediate_env")
        self.assertEqual(
            res["matched_classes"],
            [
                "environment_or_tool_unevaluable",
                "complexity_smuggling",
                "behavioral_test_regression",
                "lint_or_style_regression",
            ],
        )

    def test_policy_integration_and_custom_halt_class(self) -> None:
        policy = self._policy()
        policy["fail_closed_halt_classes"] = [
            *policy["fail_closed_halt_classes"],
            "complexity_smuggling",
        ]
        res = ac.classify_anomaly({"complexity_smuggled": True}, policy=policy)
        self._assert_hold(res)
        self.assertIs(res["fail_closed_halt"], True)
        self.assertEqual(res["recommended_action"], "halt_per_policy")

        bad_policy = self._policy()
        bad_policy["objective"] = "speed_first"
        with self.assertRaises(ac.AnomalyError):
            ac.classify_anomaly({}, policy=bad_policy)

    def test_clean_signals_report_no_anomaly(self) -> None:
        for signals in ({}, {"ruff_delta": 0, "failing_tests": 0, "cyclomatic_complexity_max": 10}):
            with self.subTest(signals=signals):
                res = ac.classify_anomaly(signals)
                self._assert_hold(res)
                self.assertIsNone(res["primary_class"])
                self.assertEqual(res["matched_classes"], [])
                self.assertIs(res["fail_closed_halt"], False)
                self.assertEqual(res["recommended_action"], "no_anomaly_detected")

    def test_invalid_signals_rejected(self) -> None:
        invalid_cases = (
            [],
            {"grants_execution_authority": True},
            {"unknown_field": 1},
            {"ruff_delta": True},
            {"failing_tests": -1},
            {"schema_errors": "1"},
            {"missing_tests": 1},
            {"halt_reasons": ["   "]},
        )
        for bad in invalid_cases:
            with self.subTest(bad=bad), self.assertRaises(ac.AnomalyError):
                ac.classify_anomaly(bad)  # type: ignore[arg-type]

    def test_determinism_and_immutability(self) -> None:
        signals = {"failing_tests": 1, "halt_reasons": ["missing binary"]}
        before = copy.deepcopy(signals)
        first = ac.classify_anomaly(signals)
        second = ac.classify_anomaly(copy.deepcopy(signals))
        self.assertEqual(signals, before)
        self.assertEqual(first, second)

    def test_normative_policy_doc_names_every_class(self) -> None:
        policy_doc = (ROOT / "docs" / "standard" / "POLICY.md").read_text(encoding="utf-8")
        self.assertEqual(len(ac.ANOMALY_CLASSES), 9)
        for anomaly_class in ac.ANOMALY_CLASSES:
            with self.subTest(anomaly_class=anomaly_class):
                self.assertIn(anomaly_class, policy_doc)

    def test_cli_roundtrip_and_failure(self) -> None:
        script = str(ROOT / "standard" / "anomaly_classifier.py")
        policy_path = str(ROOT / "examples" / "uribench-policy.json")
        with tempfile.TemporaryDirectory() as tmp:
            good_file = Path(tmp) / "signals.json"
            good_file.write_text(json.dumps({"dependency_error": True}), encoding="utf-8")
            ok = subprocess.run(
                [sys.executable, script, str(good_file), "--policy", policy_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(ok.returncode, 0, ok.stderr)
            payload = json.loads(ok.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["primary_class"], "environment_or_tool_unevaluable")
            self.assertEqual(payload["recommended_action"], "halt_and_remediate_env")

            bad_file = Path(tmp) / "bad.json"
            bad_file.write_text(json.dumps({"grants_execution_authority": True}), encoding="utf-8")
            fail = subprocess.run(
                [sys.executable, script, str(bad_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(fail.returncode, 1)
            self.assertFalse(json.loads(fail.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()
