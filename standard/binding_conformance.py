# SPDX-License-Identifier: Apache-2.0
"""Fail-closed conformance audit for external advisory benchmark reports.

Checks whether a candidate document conforms to normative
``wellmanifest.uribench/benchmark-binding/v1`` without mutating inputs or
granting execution, merge, or production authority.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from benchmark_binding import (
    AUTHORITY,
    BINDING_SCHEMA,
    CONDITIONS,
    BindingError,
    _BINDING_FIELDS,
    _check_binding,
    digest,
)

CONFORMANCE_RESULT_SCHEMA = "wellmanifest.uribench/binding-conformance-audit/v1"
TARGET_SCHEMA = BINDING_SCHEMA
EXPECTED_BINDING_FIELDS = tuple(sorted(_BINDING_FIELDS))
EXPECTED_CONDITION_FIELDS = tuple(sorted(CONDITIONS))


def _load_strict_json(path: Path) -> Any:
    def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def _reject_constant(token: str) -> Any:
        raise ValueError(f"non-finite JSON constant: {token}")

    raw = path.read_text(encoding="utf-8")
    return json.loads(raw, object_pairs_hook=_reject_duplicates, parse_constant=_reject_constant)


def _finalize(
    *,
    missing_required_fields: list[str],
    unexpected_fields: list[str],
    missing_condition_fields: list[str],
    hold_reasons: set[str],
    validation_error: str | None,
) -> dict[str, Any]:
    reasons = sorted(hold_reasons)
    compatible = len(reasons) == 0
    body = {
        "schema": CONFORMANCE_RESULT_SCHEMA,
        "target_schema": TARGET_SCHEMA,
        "authority": AUTHORITY,
        "grants_execution_authority": False,
        "execution_allowed": False,
        "production_gate": "HOLD",
        "compatible": compatible,
        "status": "conformant" if compatible else "non_conformant",
        "missing_required_fields": missing_required_fields,
        "unexpected_fields": unexpected_fields,
        "missing_condition_fields": missing_condition_fields,
        "hold_reasons": reasons,
        "validation_error": validation_error,
    }
    return {**body, "audit_digest": digest(body)}


def audit_binding_conformance(candidate: Any) -> dict[str, Any]:
    """Audit a candidate binding document against ``benchmark-binding/v1`` fail-closed."""
    if not isinstance(candidate, Mapping):
        return _finalize(
            missing_required_fields=list(EXPECTED_BINDING_FIELDS),
            unexpected_fields=[],
            missing_condition_fields=list(EXPECTED_CONDITION_FIELDS),
            hold_reasons={"NOT_A_MAPPING"},
            validation_error=None,
        )

    keys = set(candidate.keys())
    missing_required_fields = sorted(_BINDING_FIELDS - keys)
    unexpected_fields = sorted(keys - _BINDING_FIELDS)

    cond = candidate.get("conditions")
    if isinstance(cond, Mapping):
        missing_condition_fields = sorted(set(CONDITIONS) - set(cond.keys()))
    else:
        missing_condition_fields = list(EXPECTED_CONDITION_FIELDS)

    hold_reasons: set[str] = set()
    if missing_required_fields:
        hold_reasons.add("MISSING_REQUIRED_FIELDS")
    if unexpected_fields:
        hold_reasons.add("UNEXPECTED_FIELDS")
    if missing_condition_fields:
        hold_reasons.add("MISSING_CONDITION_FIELDS")
    if "schema" in candidate and candidate.get("schema") != TARGET_SCHEMA:
        hold_reasons.add("SCHEMA_MISMATCH")
    if (
        candidate.get("grants_execution_authority") is True
        or candidate.get("execution_allowed") is True
        or ("authority" in candidate and candidate.get("authority") != AUTHORITY)
    ):
        hold_reasons.add("AUTHORITY_ESCALATION_FORBIDDEN")

    validation_error: str | None = None
    if (
        not missing_required_fields
        and not unexpected_fields
        and "AUTHORITY_ESCALATION_FORBIDDEN" not in hold_reasons
    ):
        try:
            _check_binding(candidate)
        except BindingError as err:
            hold_reasons.add("BINDING_VALIDATION_FAILED")
            validation_error = str(err)

    return _finalize(
        missing_required_fields=missing_required_fields,
        unexpected_fields=unexpected_fields,
        missing_condition_fields=missing_condition_fields,
        hold_reasons=hold_reasons,
        validation_error=validation_error,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit a candidate document against wellmanifest.uribench/benchmark-binding/v1"
    )
    parser.add_argument("candidate_file", type=Path)
    args = parser.parse_args(argv)
    try:
        candidate = _load_strict_json(args.candidate_file)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1
    result = audit_binding_conformance(candidate)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["compatible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
