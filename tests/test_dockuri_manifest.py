# SPDX-License-Identifier: Apache-2.0
"""Tests for operations/dockuri.json read-only catalog manifest."""

from __future__ import annotations

import importlib.util
import inspect
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STANDARD_DIR = ROOT / "standard"
MANIFEST_PATH = ROOT / "operations" / "dockuri.json"
SECRET_PATTERN = re.compile(
    r"(?:"
    + "gh"
    + r"p_|"
    + "github_"
    + r"pat_|"
    + "sk"
    + r"-[A-Za-z0-9_-]{12,}|"
    + "AK"
    + r"IA[0-9A-Z]{16}|"
    + "PRIV"
    + r"ATE KEY|"
    + r"bearer\s+[A-Za-z0-9._-]{16,})",
    re.IGNORECASE,
)


def _load_strict(path: Path) -> dict:
    def unique_object(pairs: list[tuple[str, object]]) -> dict:
        result: dict = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def _load_module_from_path(rel_path: str):
    if str(STANDARD_DIR) not in sys.path:
        sys.path.insert(0, str(STANDARD_DIR))
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(f"uribench_manifest_{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class UribenchDockuriManifestTests(unittest.TestCase):
    def _assert_no_refs(self, node: object, path: str = "$") -> None:
        if isinstance(node, dict):
            for forbidden in ("$ref", "$recursiveRef", "$dynamicRef"):
                self.assertNotIn(forbidden, node, f"{path}: forbidden {forbidden}")
            for key, value in node.items():
                self._assert_no_refs(value, f"{path}.{key}")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                self._assert_no_refs(item, f"{path}[{idx}]")

    def _assert_closed_schema(self, schema: object, path: str) -> None:
        self.assertIsInstance(schema, dict, f"{path}: schema must be an object")
        assert isinstance(schema, dict)
        if "anyOf" in schema:
            branches = schema["anyOf"]
            self.assertIsInstance(branches, list, f"{path}.anyOf must be a list")
            self.assertTrue(branches, f"{path}.anyOf must be non-empty")
            for idx, branch in enumerate(branches):
                self._assert_closed_schema(branch, f"{path}.anyOf[{idx}]")
            return
        if "oneOf" in schema:
            branches = schema["oneOf"]
            self.assertIsInstance(branches, list, f"{path}.oneOf must be a list")
            self.assertTrue(branches, f"{path}.oneOf must be non-empty")
            for idx, branch in enumerate(branches):
                self._assert_closed_schema(branch, f"{path}.oneOf[{idx}]")
            return

        stype = schema.get("type")
        if stype == "object":
            additional = schema.get("additionalProperties")
            self.assertTrue(
                additional is False or (isinstance(additional, dict) and bool(additional)),
                f"{path}: object schema must explicitly set additionalProperties=false or typed map",
            )
            props = schema.get("properties")
            if isinstance(props, dict) and props:
                for key, sub in props.items():
                    self._assert_closed_schema(sub, f"{path}.properties.{key}")
            if isinstance(additional, dict):
                self._assert_closed_schema(additional, f"{path}.additionalProperties")
        elif stype == "array":
            items = schema.get("items")
            self.assertIsInstance(items, dict, f"{path}: array schema requires items object")
            self._assert_closed_schema(items, f"{path}.items")
        else:
            self.assertIsNotNone(stype, f"{path}: schema must declare type or anyOf/oneOf")

    def _validate(self, value: object, schema: dict, path: str = "$") -> None:
        if "oneOf" in schema:
            matches = 0
            errors: list[str] = []
            for idx, branch in enumerate(schema["oneOf"]):
                try:
                    self._validate(value, branch, f"{path}.oneOf[{idx}]")
                    matches += 1
                except AssertionError as exc:
                    errors.append(str(exc))
            self.assertEqual(matches, 1, f"{path}: expected 1 oneOf match, got {matches}: {errors}")
            return
        if "const" in schema:
            self.assertEqual(value, schema["const"], path)
        if "enum" in schema:
            self.assertIn(value, schema["enum"], path)
        stype = schema.get("type")
        types = [stype] if isinstance(stype, str) else (stype or [])
        if types:
            ok = any(
                (t == "null" and value is None)
                or (t == "boolean" and type(value) is bool)
                or (t == "integer" and type(value) is int)
                or (t == "number" and type(value) in (int, float))
                or (t == "string" and isinstance(value, str))
                or (t == "array" and isinstance(value, list))
                or (t == "object" and isinstance(value, dict))
                for t in types
            )
            self.assertTrue(ok, f"{path}: {value!r} not in {types}")
        if isinstance(value, str):
            if "minLength" in schema:
                self.assertGreaterEqual(len(value), schema["minLength"], path)
            if "pattern" in schema:
                self.assertRegex(value, schema["pattern"], path)
        if type(value) in (int, float):
            if "minimum" in schema:
                self.assertGreaterEqual(value, schema["minimum"], path)
            if "maximum" in schema:
                self.assertLessEqual(value, schema["maximum"], path)
        if isinstance(value, dict):
            props = schema.get("properties") or {}
            ap = schema.get("additionalProperties")
            for req in schema.get("required") or []:
                self.assertIn(req, value, f"{path}.{req} missing")
            if ap is False:
                extra = sorted(set(value.keys()) - set(props.keys()))
                self.assertEqual(extra, [], f"{path}: unexpected keys {extra}")
            for key, item in value.items():
                if key in props:
                    self._validate(item, props[key], f"{path}.{key}")
                elif isinstance(ap, dict):
                    self._validate(item, ap, f"{path}.{key}")
        if isinstance(value, list):
            if "minItems" in schema:
                self.assertGreaterEqual(len(value), schema["minItems"], path)
            if "items" in schema:
                for idx, item in enumerate(value):
                    self._validate(item, schema["items"], f"{path}[{idx}]")

    def test_manifest_is_closed_read_only_and_secret_free(self) -> None:
        raw_text = MANIFEST_PATH.read_text(encoding="utf-8")
        self.assertIsNone(SECRET_PATTERN.search(raw_text))

        manifest = _load_strict(MANIFEST_PATH)
        self._assert_no_refs(manifest)
        self.assertEqual(manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest["app"], "wellmanifest-uribench")
        self.assertEqual(manifest["repository"], "https://github.com/wellmanifest/uribench")
        self.assertEqual(manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(manifest["grants_execution_authority"], False)

        ops = manifest["operations"]
        self.assertEqual(len(ops), 5)
        ids = [op["id"] for op in ops]
        uris = [op["uri"] for op in ops]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(uris), len(set(uris)))

        for op in ops:
            self.assertTrue(op["uri"].startswith("proc://wellmanifest-uribench/"))
            self.assertTrue(op["uri"].endswith("/v1"))
            self.assertTrue(op["effects"])
            self.assertTrue(set(op["effects"]).issubset({"pure", "read"}))
            self._assert_closed_schema(op["inputSchema"], f"{op['id']}.inputSchema")
            self._assert_closed_schema(op["outputSchema"], f"{op['id']}.outputSchema")

    def test_nested_input_schemas_validate_examples_and_reject_empty_or_authority_escalation(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        ops_by_id = {op["id"]: op for op in manifest["operations"]}
        cfg = json.loads((ROOT / "examples" / "uribench-policy.json").read_text(encoding="utf-8"))
        cmp_doc = json.loads(
            (ROOT / "examples" / "benchmark-comparison.json").read_text(encoding="utf-8")
        )
        valid_binding = next(run["binding"] for run in cmp_doc["runs"] if run.get("binding") is not None)
        first_record = cmp_doc["runs"][0]["record"]

        # Valid live inputs pass closed input schemas.
        self._validate({"doc": cfg}, ops_by_id["check_config"]["inputSchema"], "check_config")
        self._validate(
            {
                "record": first_record,
                "binding": valid_binding,
                "expected": cmp_doc["expected"],
                "accepted_verifiers": cmp_doc["accepted_verifiers"],
            },
            ops_by_id["assess_benchmark_record"]["inputSchema"],
            "assess_benchmark_record[bound]",
        )
        self._validate(
            {
                "record": first_record,
                "binding": None,
                "expected": cmp_doc["expected"],
                "accepted_verifiers": cmp_doc["accepted_verifiers"],
            },
            ops_by_id["assess_benchmark_record"]["inputSchema"],
            "assess_benchmark_record[unbound]",
        )
        self._validate({"document": cmp_doc}, ops_by_id["compare_benchmarks"]["inputSchema"], "compare_benchmarks")
        self._validate({"signals": {}}, ops_by_id["classify_anomaly"]["inputSchema"], "classify_anomaly[empty]")
        self._validate(
            {"signals": {"schema_errors": 2, "halt_reasons": ["missing_tool"]}, "policy": cfg},
            ops_by_id["classify_anomaly"]["inputSchema"],
            "classify_anomaly[full]",
        )
        self._validate(
            {"candidate": valid_binding},
            ops_by_id["audit_binding_conformance"]["inputSchema"],
            "audit_binding_conformance",
        )

        # Empty {} rejected on all 6 required nested input objects.
        empty_targets = [
            ("check_config.doc", ops_by_id["check_config"]["inputSchema"]["properties"]["doc"]),
            ("assess_benchmark_record.record", ops_by_id["assess_benchmark_record"]["inputSchema"]["properties"]["record"]),
            ("assess_benchmark_record.binding", ops_by_id["assess_benchmark_record"]["inputSchema"]["properties"]["binding"]),
            ("assess_benchmark_record.expected", ops_by_id["assess_benchmark_record"]["inputSchema"]["properties"]["expected"]),
            ("compare_benchmarks.document", ops_by_id["compare_benchmarks"]["inputSchema"]["properties"]["document"]),
            ("audit_binding_conformance.candidate", ops_by_id["audit_binding_conformance"]["inputSchema"]["properties"]["candidate"]),
        ]
        for label, schema in empty_targets:
            with self.subTest(empty_target=label):
                with self.assertRaises(AssertionError):
                    self._validate({}, schema, label)

        # Authority escalation key rejected on every nested input object incl. signals & policy.
        escalation_targets = empty_targets + [
            ("classify_anomaly.signals", ops_by_id["classify_anomaly"]["inputSchema"]["properties"]["signals"]),
            ("classify_anomaly.policy", ops_by_id["classify_anomaly"]["inputSchema"]["properties"]["policy"]),
        ]
        for label, schema in escalation_targets:
            with self.subTest(escalation_target=label):
                with self.assertRaises(AssertionError):
                    self._validate({"grants_execution_authority": True}, schema, label)

    def test_runtime_refs_resolve_match_signatures_and_smoke_invoke(self) -> None:
        manifest = _load_strict(MANIFEST_PATH)
        ops_by_id = {op["id"]: op for op in manifest["operations"]}
        resolved: dict[str, object] = {}
        for op in manifest["operations"]:
            rel_path, symbol = op["runtimeRef"].split(":", 1)
            self.assertTrue(rel_path.startswith("standard/"), rel_path)
            module = _load_module_from_path(rel_path)
            target = getattr(module, symbol, None)
            self.assertTrue(callable(target), f"{op['runtimeRef']} is not callable")
            params = set(inspect.signature(target).parameters)
            declared = set(op["inputSchema"]["properties"])
            required = set(op["inputSchema"]["required"])
            self.assertTrue(required.issubset(params))
            self.assertTrue(declared.issubset(params))
            resolved[op["id"]] = target

        cfg = json.loads((ROOT / "examples" / "uribench-policy.json").read_text(encoding="utf-8"))
        cmp_doc = json.loads(
            (ROOT / "examples" / "benchmark-comparison.json").read_text(encoding="utf-8")
        )
        check_fn = resolved["check_config"]
        assess_fn = resolved["assess_benchmark_record"]
        compare_fn = resolved["compare_benchmarks"]
        classify_fn = resolved["classify_anomaly"]
        audit_fn = resolved["audit_binding_conformance"]
        assert (
            callable(check_fn)
            and callable(assess_fn)
            and callable(compare_fn)
            and callable(classify_fn)
            and callable(audit_fn)
        )

        self.assertEqual(check_fn(cfg), [])
        bad_findings = check_fn({})
        self.assertTrue(bad_findings)
        finding_req = set(ops_by_id["check_config"]["outputSchema"]["items"]["required"])
        for finding in bad_findings:
            self.assertEqual(set(finding), finding_req)

        compare_schema = ops_by_id["compare_benchmarks"]["outputSchema"]
        result = compare_fn(cmp_doc)
        self.assertEqual(set(result), set(compare_schema["required"]))
        item_schema = compare_schema["properties"]["results"]["items"]
        self.assertTrue(result["results"])
        for row in result["results"]:
            self.assertEqual(set(row), set(item_schema["required"]))
            self.assertEqual(row["schema"], item_schema["properties"]["schema"]["const"])
            self.assertEqual(row["authority"], item_schema["properties"]["authority"]["const"])
            self.assertIs(row["grants_execution_authority"], False)
            self.assertIn(row["status"], item_schema["properties"]["status"]["enum"])
            if row["model"] is not None:
                model_req = set(item_schema["properties"]["model"]["anyOf"][1]["required"])
                self.assertEqual(set(row["model"]), model_req)
        self.assertTrue(all(isinstance(item, str) for item in result["ranking"]))

        # Verify assess_benchmark_record with unbound record matches closed BindingResult schema
        first_entry = cmp_doc["runs"][0]["record"]
        assess_schema = ops_by_id["assess_benchmark_record"]["outputSchema"]
        assessed = assess_fn(
            first_entry,
            None,
            cmp_doc["expected"],
            cmp_doc["accepted_verifiers"],
        )
        self.assertEqual(set(assessed), set(assess_schema["required"]))
        self.assertEqual(assessed["status"], "unbound")
        self.assertIs(assessed["grants_execution_authority"], False)

        # Verify classify_anomaly matches closed anomaly-classification schema
        anomaly_schema = ops_by_id["classify_anomaly"]["outputSchema"]
        anomaly = classify_fn({})
        self.assertEqual(set(anomaly), set(anomaly_schema["required"]))
        self.assertEqual(anomaly["schema"], anomaly_schema["properties"]["schema"]["const"])
        self.assertEqual(anomaly["authority"], anomaly_schema["properties"]["authority"]["const"])
        self.assertIs(anomaly["grants_execution_authority"], False)
        self.assertIs(anomaly["execution_allowed"], False)
        self.assertEqual(anomaly["production_gate"], "HOLD")

        # Verify audit_binding_conformance on valid binding and twin-bench envelope
        audit_schema = ops_by_id["audit_binding_conformance"]["outputSchema"]
        valid_binding = next(run["binding"] for run in cmp_doc["runs"] if run.get("binding") is not None)
        audit_ok = audit_fn(valid_binding)
        self.assertEqual(set(audit_ok), set(audit_schema["required"]))
        self.assertEqual(audit_ok["schema"], audit_schema["properties"]["schema"]["const"])
        self.assertEqual(audit_ok["target_schema"], audit_schema["properties"]["target_schema"]["const"])
        self.assertEqual(audit_ok["authority"], audit_schema["properties"]["authority"]["const"])
        self.assertIs(audit_ok["grants_execution_authority"], False)
        self.assertIs(audit_ok["execution_allowed"], False)
        self.assertEqual(audit_ok["production_gate"], "HOLD")
        self.assertIn(audit_ok["status"], audit_schema["properties"]["status"]["enum"])
        self.assertEqual(audit_ok["status"], "conformant")

        audit_bad = audit_fn({"comparability": "synthetic", "reports": []})
        self.assertEqual(set(audit_bad), set(audit_schema["required"]))
        self.assertEqual(audit_bad["status"], "non_conformant")
        self.assertIs(audit_bad["compatible"], False)
        self.assertIn(audit_bad["status"], audit_schema["properties"]["status"]["enum"])


if __name__ == "__main__":
    unittest.main()
