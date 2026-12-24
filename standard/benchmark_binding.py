"""Bind an execution record to the question, conditions and models it was measured with.

The `uribench.execution-record/v1` record is not changed. A record without a binding stays
readable but is never eligible as evidence. Results are observations: they start no work,
and the caller, not the record, decides which verifiers are accepted.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Collection, Iterable, Mapping

RECORD_SCHEMA = 'uribench.execution-record/v1'
BINDING_SCHEMA = 'wellmanifest.uribench/benchmark-binding/v1'
RESULT_SCHEMA = 'wellmanifest.uribench/binding-result/v1'
AUTHORITY = 'observation_only_no_execution_grant'

_DIGEST = re.compile(r'sha256:[0-9a-f]{64}')
_URI = re.compile(r'[A-Za-z][A-Za-z0-9+.-]*:[!#-;=?-\[\]_a-z~]+')
_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}')
# What was asked and under which conditions. Runs are comparable only when all of it is equal.
CONDITIONS = {
    'scope': re.compile(r'scope://[a-z0-9.-]+(?:/[a-z0-9-]+){2,4}'),
    'source_revision': re.compile(r'[0-9a-f]{40}'),
    'gap': re.compile(r'urn:uritime:gap:[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?'),
    'gap_digest': _DIGEST,  # the exact gap revision, and so the hypothesis it states
    'case_digest': _DIGEST,
    'context_digest': _DIGEST,
    'environment_digest': _DIGEST,
    'harness_digest': _DIGEST,
}
_BINDING_FIELDS = {'schema', 'authority', 'record_digest', 'conditions', 'model', 'timing_ms',
                   'evidence', 'producer', 'verified_by'}
_MODEL_FIELDS = {'requested', 'answered', 'installed_digest'}
_TIMING_FIELDS = {'cold_load', 'warm'}


class BindingError(ValueError):
    """The input is malformed, claims authority or mixes different conditions."""


def digest(value: Any) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (TypeError, ValueError) as error:
        raise BindingError(f'not canonical JSON: {error}') from None
    return 'sha256:' + hashlib.sha256(text.encode('utf-8')).hexdigest()


def _closed(value: Any, fields: Collection[str], label: str) -> None:
    if not isinstance(value, Mapping) or set(value) != set(fields):
        raise BindingError(f'{label} requires exactly: {", ".join(sorted(fields))}')


def _match(pattern: re.Pattern[str], value: Any, label: str) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise BindingError(f'invalid {label}')


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_conditions(conditions: Any, label: str) -> None:
    _closed(conditions, CONDITIONS, label)
    for name, pattern in CONDITIONS.items():
        _match(pattern, conditions[name], f'{label}.{name}')


def _check_record(record: Any) -> None:
    if not isinstance(record, Mapping) or record.get('schema') != RECORD_SCHEMA:
        raise BindingError(f'record schema must be {RECORD_SCHEMA}')
    if record.get('authority', AUTHORITY) != AUTHORITY or record.get('grants_execution_authority', False) is not False:
        raise BindingError('a record cannot grant authority')
    for name in ('ticket_id', 'paradigm', 'verdict'):
        if not isinstance(record.get(name), str) or not record[name].strip():
            raise BindingError(f'record requires {name}')


def _check_binding(binding: Any) -> None:
    _closed(binding, _BINDING_FIELDS, 'binding')
    if binding['schema'] != BINDING_SCHEMA:
        raise BindingError(f'binding schema must be {BINDING_SCHEMA}')
    if binding['authority'] != AUTHORITY:
        raise BindingError('a binding cannot grant authority')
    _match(_DIGEST, binding['record_digest'], 'record_digest')
    _check_conditions(binding['conditions'], 'conditions')
    for name in ('evidence', 'producer', 'verified_by'):
        _match(_URI, binding[name], name)
    _closed(binding['model'], _MODEL_FIELDS, 'model')
    _match(_NAME, binding['model']['requested'], 'model.requested')
    for name, pattern in (('answered', _NAME), ('installed_digest', _DIGEST)):
        if binding['model'][name] is not None:
            _match(pattern, binding['model'][name], f'model.{name}')
    _closed(binding['timing_ms'], _TIMING_FIELDS, 'timing_ms')
    for name, value in binding['timing_ms'].items():
        if value is not None and not (_number(value) and value >= 0):
            raise BindingError(f'invalid timing_ms.{name}')


def _status(record: Mapping[str, Any], binding: Mapping[str, Any], expected: Mapping[str, Any],
            accepted_verifiers: Collection[str]) -> tuple[str, str | None]:
    if binding['record_digest'] != digest(record) or record.get('git_head') != binding['conditions']['source_revision']:
        return 'record_mismatch', None
    for name in CONDITIONS:
        if binding['conditions'][name] != expected[name]:
            return 'stale_or_foreign', name
    if binding['verified_by'] == binding['producer'] or binding['verified_by'] not in accepted_verifiers:
        return 'unverified', None
    model = binding['model']
    if model['answered'] is None or model['installed_digest'] is None:
        return 'model_unknown', None
    if model['answered'] != model['requested'] or record.get('model') != model['answered']:
        return 'model_substituted', None
    ruff = record.get('ruff_delta')
    if record['verdict'] != 'fixed' or record.get('complexity_smuggled') is True or (_number(ruff) and ruff > 0):
        return 'quality_gate_failed', None
    for name in ('quality_score', 'cost_usd', 'duration_s', 'ruff_delta'):
        if not _number(record.get(name)):
            return 'metric_unknown', name
    if record.get('complexity_smuggled') is not False:
        return 'metric_unknown', 'complexity_smuggled'
    for name in ('cost_usd', 'duration_s'):
        if record[name] < 0:
            return 'metric_unknown', name
    return 'eligible', None


def assess(record: Any, binding: Any, expected: Any, accepted_verifiers: Collection[str]) -> dict[str, Any]:
    """Say whether one record may be used as evidence for exactly the expected conditions."""
    _check_record(record)
    _check_conditions(expected, 'expected')
    if isinstance(accepted_verifiers, str):
        raise BindingError('accepted_verifiers must be a collection of URIs')
    if binding is None:
        status, detail = 'unbound', None
    else:
        _check_binding(binding)
        status, detail = _status(record, binding, expected, accepted_verifiers)
    eligible = status == 'eligible'
    return {
        'schema': RESULT_SCHEMA,
        'authority': AUTHORITY,
        'grants_execution_authority': False,
        'status': status,
        'detail': detail,
        'record_digest': digest(record),
        'conditions_digest': digest(expected),
        'model': dict(binding['model']) if eligible else None,
        'quality_score': record['quality_score'] if eligible else None,
        'cost_usd': record['cost_usd'] if eligible else None,
    }


def rank(results: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Order eligible results by quality, then cost. Speed is never used."""
    items = list(results)
    if len({item['conditions_digest'] for item in items}) > 1:
        raise BindingError('results of different conditions cannot be compared')
    unique = {item['record_digest']: item for item in items if item['status'] == 'eligible'}
    return sorted(unique.values(), key=lambda item: (-item['quality_score'], item['cost_usd'], item['record_digest']))


def compare(document: Any) -> dict[str, Any]:
    """Assess and rank every run of one comparison file."""
    _closed(document, ('expected', 'accepted_verifiers', 'runs'), 'comparison')
    if not isinstance(document['accepted_verifiers'], list) or not isinstance(document['runs'], list):
        raise BindingError('accepted_verifiers and runs must be lists')
    results = []
    for run in document['runs']:
        _closed(run, ('record', 'binding'), 'run')
        results.append(assess(run['record'], run['binding'], document['expected'], document['accepted_verifiers']))
    return {'results': results, 'ranking': [item['record_digest'] for item in rank(results)]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Assess and rank the runs of one benchmark comparison')
    parser.add_argument('comparison_file', type=Path)
    args = parser.parse_args(argv)
    try:
        result = compare(json.loads(args.comparison_file.read_text(encoding='utf-8')))
    except (OSError, ValueError) as error:
        print(json.dumps({'ok': False, 'error': str(error)}, indent=2))
        return 1
    print(json.dumps({'ok': True, **result}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
