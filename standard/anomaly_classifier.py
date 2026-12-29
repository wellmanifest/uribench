# SPDX-License-Identifier: Apache-2.0
"""Zero-LLM deterministic 9-class anomaly classifier for wellmanifest/uribench.

Implements normative rule ``URIBENCH-ANOM-002`` from ``docs/standard/POLICY.md``.
Classifies observation signals without LLM calls, enforces fail-closed halting on
``environment_or_tool_unevaluable`` (and any policy-declared halt classes), and
never grants execution, merge, or production authority.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import uribench_check

ANOMALY_RESULT_SCHEMA = "wellmanifest.uribench/anomaly-classification/v1"
AUTHORITY = "recommendation_only_not_execution_grant"

# Ordered by fail-closed precedence (URIBENCH-ANOM-002).
ANOMALY_CLASSES: tuple[str, ...] = (
    "environment_or_tool_unevaluable",
    "complexity_smuggling",
    "contract_or_schema_drift",
    "scope_creep_drift",
    "behavioral_test_regression",
    "missing_test_or_unreproduced",
    "lint_or_style_regression",
    "complexity_hotspot",
    "duplicate_or_coupling_bloat",
)

RECOMMENDED_ACTIONS: dict[str | None, str] = {
    None: "no_anomaly_detected",
    "environment_or_tool_unevaluable": "halt_and_remediate_env",
    "complexity_smuggling": "reject_and_decompose",
    "contract_or_schema_drift": "reconcile_contract_schema",
    "scope_creep_drift": "narrow_scope_to_ticket",
    "behavioral_test_regression": "fix_regressed_behavior",
    "missing_test_or_unreproduced": "add_reproducing_test",
    "lint_or_style_regression": "fix_lint_regression",
    "complexity_hotspot": "refactor_hotspot",
    "duplicate_or_coupling_bloat": "deduplicate_and_decouple",
}

_BOOL_SIGNALS = frozenset({
    "environment_unevaluable",
    "tool_missing",
    "dependency_error",
    "complexity_smuggled",
    "contract_drift",
    "missing_tests",
    "unreproduced_defect",
})
_NONNEG_INT_SIGNALS = frozenset({
    "schema_errors",
    "out_of_scope_files",
    "failing_tests",
    "cyclomatic_complexity_max",
})
_SIGNED_INT_SIGNALS = frozenset({
    "ruff_delta",
    "complexity_delta",
    "duplicate_blocks_delta",
    "coupling_delta",
})
ALLOWED_SIGNAL_KEYS = _BOOL_SIGNALS | _NONNEG_INT_SIGNALS | _SIGNED_INT_SIGNALS | {"halt_reasons"}
COMPLEXITY_HOTSPOT_THRESHOLD = 15


class AnomalyError(ValueError):
    """Raised when observation signals or policy input are malformed."""


def _canonical_digest(value: Any) -> str:
    try:
        raw = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise AnomalyError(f"not canonical JSON: {exc}") from None
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _validate_signals(signals: Any) -> dict[str, Any]:
    if not isinstance(signals, Mapping):
        raise AnomalyError("signals must be a mapping")
    unknown = set(signals) - ALLOWED_SIGNAL_KEYS
    if unknown:
        raise AnomalyError(f"unknown or forbidden signal key(s): {', '.join(sorted(map(str, unknown)))}")

    out: dict[str, Any] = {}
    for key, value in signals.items():
        if key in _BOOL_SIGNALS:
            if type(value) is not bool:
                raise AnomalyError(f"{key} must be a bool")
            out[key] = value
        elif key in _NONNEG_INT_SIGNALS:
            if type(value) is not int or value < 0:
                raise AnomalyError(f"{key} must be a non-negative int")
            out[key] = value
        elif key in _SIGNED_INT_SIGNALS:
            if type(value) is not int:
                raise AnomalyError(f"{key} must be an int")
            out[key] = value
        elif key == "halt_reasons":
            if (
                not isinstance(value, list)
                or not all(isinstance(item, str) and bool(item.strip()) for item in value)
            ):
                raise AnomalyError("halt_reasons must be a list of non-empty strings")
            out[key] = list(value)
    return out


def _resolve_halt_classes(policy: Mapping[str, Any] | None) -> set[str]:
    base = {"environment_or_tool_unevaluable"}
    if policy is None:
        return base
    if not isinstance(policy, Mapping):
        raise AnomalyError("policy must be a mapping")
    findings = uribench_check.check_config(dict(policy))
    if findings:
        codes = ", ".join(sorted({f["code"] for f in findings}))
        raise AnomalyError(f"invalid uribench policy: {codes}")
    return base | set(policy["fail_closed_halt_classes"])


def _evaluate_matches(sig: Mapping[str, Any]) -> list[str]:
    checks: dict[str, bool] = {
        "environment_or_tool_unevaluable": bool(
            sig.get("environment_unevaluable")
            or sig.get("tool_missing")
            or sig.get("dependency_error")
            or sig.get("halt_reasons")
        ),
        "complexity_smuggling": bool(sig.get("complexity_smuggled")),
        "contract_or_schema_drift": bool(
            sig.get("contract_drift") or sig.get("schema_errors", 0) > 0
        ),
        "scope_creep_drift": sig.get("out_of_scope_files", 0) > 0,
        "behavioral_test_regression": sig.get("failing_tests", 0) > 0,
        "missing_test_or_unreproduced": bool(
            sig.get("missing_tests") or sig.get("unreproduced_defect")
        ),
        "lint_or_style_regression": sig.get("ruff_delta", 0) > 0,
        "complexity_hotspot": (
            sig.get("cyclomatic_complexity_max", 0) > COMPLEXITY_HOTSPOT_THRESHOLD
            or sig.get("complexity_delta", 0) > 0
        ),
        "duplicate_or_coupling_bloat": (
            sig.get("duplicate_blocks_delta", 0) > 0 or sig.get("coupling_delta", 0) > 0
        ),
    }
    return [cls for cls in ANOMALY_CLASSES if checks[cls]]


def classify_anomaly(
    signals: Mapping[str, Any],
    *,
    policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically classify failure signals across the 9 UriBench anomaly classes."""
    normalized = _validate_signals(signals)
    halt_classes = _resolve_halt_classes(policy)
    matched = _evaluate_matches(normalized)
    primary_class: str | None = matched[0] if matched else None
    fail_closed_halt = any(cls in halt_classes for cls in matched)

    if "environment_or_tool_unevaluable" in matched:
        recommended_action = "halt_and_remediate_env"
    elif fail_closed_halt:
        recommended_action = "halt_per_policy"
    else:
        recommended_action = RECOMMENDED_ACTIONS[primary_class]

    body = {
        "schema": ANOMALY_RESULT_SCHEMA,
        "authority": AUTHORITY,
        "grants_execution_authority": False,
        "execution_allowed": False,
        "production_gate": "HOLD",
        "primary_class": primary_class,
        "matched_classes": matched,
        "fail_closed_halt": fail_closed_halt,
        "recommended_action": recommended_action,
    }
    return {**body, "classification_digest": _canonical_digest(body)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Classify UriBench observation signals deterministically (URIBENCH-ANOM-002)"
    )
    parser.add_argument("signals_file", type=Path)
    parser.add_argument("--policy", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        signals = json.loads(args.signals_file.read_text(encoding="utf-8"))
        policy = (
            json.loads(args.policy.read_text(encoding="utf-8"))
            if args.policy is not None
            else None
        )
        result = classify_anomaly(signals, policy=policy)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1
    print(json.dumps({"ok": True, **result}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
