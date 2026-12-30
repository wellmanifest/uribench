# SPDX-License-Identifier: Apache-2.0
"""Tests for standard/binding_conformance.py."""

from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STANDARD_DIR = str(ROOT / "standard")
if STANDARD_DIR not in sys.path:
    sys.path.insert(0, STANDARD_DIR)

import binding_conformance as bc  # noqa: E402
from benchmark_binding import AUTHORITY, BINDING_SCHEMA, CONDITIONS, _BINDING_FIELDS  # noqa: E402


def _valid_binding() -> dict:
    cmp_doc = json.loads((ROOT / "examples" / "benchmark-comparison.json").read_text(encoding="utf-8"))
    for run in cmp_doc["runs"]:
        if isinstance(run.get("binding"), dict):
            return copy.deepcopy(run["binding"])
    raise AssertionError("examples/benchmark-comparison.json must include at least one binding")


class BindingConformanceTests(unittest.TestCase):
    def test_valid_native_binding_is_conformant_and_read_only(self) -> None:
        binding = _valid_binding()
        snapshot = copy.deepcopy(binding)
        res = bc.audit_binding_conformance(binding)
        self.assertEqual(binding, snapshot)
        self.assertEqual(res["schema"], bc.CONFORMANCE_RESULT_SCHEMA)
        self.assertEqual(res["target_schema"], BINDING_SCHEMA)
        self.assertEqual(res["authority"], AUTHORITY)
        self.assertIs(res["grants_execution_authority"], False)
        self.assertIs(res["execution_allowed"], False)
        self.assertEqual(res["production_gate"], "HOLD")
        self.assertIs(res["compatible"], True)
        self.assertEqual(res["status"], "conformant")
        self.assertEqual(res["missing_required_fields"], [])
        self.assertEqual(res["unexpected_fields"], [])
        self.assertEqual(res["missing_condition_fields"], [])
        self.assertEqual(res["hold_reasons"], [])
        self.assertIsNone(res["validation_error"])
        self.assertTrue(res["audit_digest"].startswith("sha256:"))

    def test_twin_bench_envelope_is_non_conformant_with_exact_gaps(self) -> None:
        envelope = {
            "comparability": "same dataset and cutoff only",
            "reports": [{"schema": "twin-bench.offline-advisory/v1"}],
        }
        res = bc.audit_binding_conformance(envelope)
        self.assertIs(res["compatible"], False)
        self.assertEqual(res["status"], "non_conformant")
        self.assertEqual(res["missing_required_fields"], sorted(_BINDING_FIELDS))
        self.assertEqual(res["unexpected_fields"], ["comparability", "reports"])
        self.assertEqual(res["missing_condition_fields"], sorted(CONDITIONS))
        self.assertEqual(
            res["hold_reasons"],
            ["MISSING_CONDITION_FIELDS", "MISSING_REQUIRED_FIELDS", "UNEXPECTED_FIELDS"],
        )
        self.assertIs(res["grants_execution_authority"], False)
        self.assertIs(res["execution_allowed"], False)
        self.assertEqual(res["production_gate"], "HOLD")

    def test_twin_bench_report_item_flags_schema_mismatch_and_missing_fields(self) -> None:
        report_item = {
            "schema": "twin-bench.offline-advisory/v1",
            "authority": AUTHORITY,
        }
        res = bc.audit_binding_conformance(report_item)
        self.assertIs(res["compatible"], False)
        self.assertIn("SCHEMA_MISMATCH", res["hold_reasons"])
        self.assertIn("MISSING_REQUIRED_FIELDS", res["hold_reasons"])
        self.assertEqual(res["missing_required_fields"], sorted(_BINDING_FIELDS - {"schema", "authority"}))

    def test_authority_escalation_payloads_are_refused(self) -> None:
        for bad in (
            {**_valid_binding(), "grants_execution_authority": True},
            {**_valid_binding(), "execution_allowed": True},
            {**_valid_binding(), "authority": "admin_grant"},
        ):
            res = bc.audit_binding_conformance(bad)
            self.assertIs(res["compatible"], False)
            self.assertIn("AUTHORITY_ESCALATION_FORBIDDEN", res["hold_reasons"])
            self.assertIs(res["grants_execution_authority"], False)
            self.assertIs(res["execution_allowed"], False)

    def test_non_mapping_inputs_fail_closed(self) -> None:
        for bad in ([], "bad", None, 42):
            res = bc.audit_binding_conformance(bad)
            self.assertIs(res["compatible"], False)
            self.assertEqual(res["status"], "non_conformant")
            self.assertEqual(res["hold_reasons"], ["NOT_A_MAPPING"])
            self.assertEqual(res["missing_required_fields"], sorted(_BINDING_FIELDS))
            self.assertEqual(res["missing_condition_fields"], sorted(CONDITIONS))

    def test_complete_keys_with_invalid_digest_fails_validation(self) -> None:
        bad = _valid_binding()
        bad["record_digest"] = "not-a-sha256-digest"
        res = bc.audit_binding_conformance(bad)
        self.assertIs(res["compatible"], False)
        self.assertEqual(res["hold_reasons"], ["BINDING_VALIDATION_FAILED"])
        self.assertIsInstance(res["validation_error"], str)
        self.assertIn("record_digest", res["validation_error"])

    def test_cli_exit_codes_and_strict_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            ok_file = td_path / "ok.json"
            ok_file.write_text(json.dumps(_valid_binding()), encoding="utf-8")
            bad_file = td_path / "bad.json"
            bad_file.write_text(json.dumps({"comparability": "x", "reports": []}), encoding="utf-8")
            dup_file = td_path / "dup.json"
            dup_file.write_text('{"a": 1, "a": 2}', encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_ok = bc.main([str(ok_file)])
            self.assertEqual(rc_ok, 0)
            self.assertEqual(json.loads(buf.getvalue())["status"], "conformant")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_bad = bc.main([str(bad_file)])
            self.assertEqual(rc_bad, 1)
            self.assertEqual(json.loads(buf.getvalue())["status"], "non_conformant")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_dup = bc.main([str(dup_file)])
            self.assertEqual(rc_dup, 1)
            self.assertIs(json.loads(buf.getvalue())["ok"], False)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_missing = bc.main([str(td_path / "missing.json")])
            self.assertEqual(rc_missing, 1)


if __name__ == "__main__":
    unittest.main()
