"""Tests for the binding of execution records to their benchmark conditions."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'standard'))

import benchmark_binding as bb  # noqa: E402

EXAMPLE = ROOT / 'examples' / 'benchmark-comparison.json'


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.document = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        self.expected = self.document['expected']
        self.verifiers = self.document['accepted_verifiers']

    def run_with(self, record=None, **binding):
        """The first example run with changes; the record digest follows the record."""
        run = copy.deepcopy(self.document['runs'][0])
        run['record'].update(record or {})
        run['binding']['record_digest'] = bb.digest(run['record'])
        for name, value in binding.items():
            if isinstance(value, dict):
                run['binding'][name].update(value)
            else:
                run['binding'][name] = value
        return run

    def assess(self, run):
        return bb.assess(run['record'], run['binding'], self.expected, self.verifiers)

    def check(self, status, detail=None, **changes):
        result = self.assess(self.run_with(**changes))
        self.assertEqual((result['status'], result['detail']), (status, detail))
        self.assertIsNone(result['quality_score'])
        self.assertEqual(bb.rank([result]), [])

    def test_example_is_reproduced(self):
        first, second = bb.compare(self.document), bb.compare(copy.deepcopy(self.document))
        self.assertEqual(first, second)
        self.assertEqual([r['status'] for r in first['results']], ['eligible', 'eligible', 'model_substituted', 'unbound'])
        a, b = (r['record_digest'] for r in first['results'][:2])
        self.assertEqual(first['ranking'], [a, b])
        self.document['runs'].reverse()
        self.assertEqual(bb.compare(self.document)['ranking'], [a, b])
        for result in first['results']:
            self.assertIs(result['grants_execution_authority'], False)

    def test_minimal_old_record_is_readable_but_not_eligible(self):
        record = {'schema': bb.RECORD_SCHEMA, 'ticket_id': 't', 'paradigm': 'p', 'verdict': 'fixed'}
        self.assertEqual(bb.assess(record, None, self.expected, self.verifiers)['status'], 'unbound')

    def test_every_condition_must_match(self):
        other = {'scope': 'scope://github.com/example/other', 'source_revision': 'f' * 40, 'gap': 'urn:uritime:gap:other'}
        for name in bb.CONDITIONS:
            value = other.get(name, 'sha256:' + 'f' * 64)
            record = {'git_head': value} if name == 'source_revision' else {}
            with self.subTest(name=name):
                self.check('stale_or_foreign', name, record=record, conditions={name: value})

    def test_binding_belongs_to_one_record(self):
        run = self.run_with()
        run['record']['quality_score'] = 100
        self.assertEqual(self.assess(run)['status'], 'record_mismatch')
        self.check('record_mismatch', record={'git_head': 'f' * 40})

    def test_verification_is_independent_and_accepted_by_the_caller(self):
        self.check('unverified', verified_by='urn:example:verifier:unknown')
        self.check('unverified', producer=self.verifiers[0])

    def test_model_identity(self):
        self.check('model_unknown', model={'answered': None})
        self.check('model_unknown', model={'installed_digest': None})
        self.check('model_substituted', model={'answered': 'other-model'})
        self.check('model_substituted', record={'model': 'other-model'})
        self.check('model_substituted', record={'model': None})

    def test_quality_gate_and_unknown_metrics(self):
        for change in ({'verdict': 'not_fixed'}, {'complexity_smuggled': True}, {'ruff_delta': 1}):
            with self.subTest(change=change):
                self.check('quality_gate_failed', record=change)
        for name in ('quality_score', 'cost_usd', 'duration_s', 'ruff_delta', 'complexity_smuggled'):
            with self.subTest(name=name):
                self.check('metric_unknown', name, record={name: None})
        self.check('metric_unknown', 'cost_usd', record={'cost_usd': -1})
        self.check('metric_unknown', 'quality_score', record={'quality_score': True})

    def test_quality_then_cost_and_never_speed(self):
        def result(quality, cost, duration):
            return self.assess(self.run_with(record={'quality_score': quality, 'cost_usd': cost, 'duration_s': duration}))
        best, cheap, dear = result(95, 9, 900), result(90, 1, 800), result(90, 2, 1)
        self.assertEqual(bb.rank([dear, cheap, best, best]), [best, cheap, dear])

    def test_mixed_conditions_are_not_compared(self):
        run = self.run_with(conditions={'case_digest': 'sha256:' + 'f' * 64})
        other = bb.assess(run['record'], run['binding'], run['binding']['conditions'], self.verifiers)
        self.assertEqual(other['status'], 'eligible')
        with self.assertRaises(bb.BindingError):
            bb.rank([self.assess(self.run_with()), other])

    def test_unknown_timing_does_not_decide_eligibility(self):
        self.assertEqual(self.assess(self.run_with(timing_ms={'cold_load': None, 'warm': None}))['status'], 'eligible')

    def test_malformed_input_and_authority_are_refused(self):
        for changes in (
            {'record': {'grants_execution_authority': True}}, {'record': {'authority': 'execute'}},
            {'record': {'schema': 'other'}}, {'record': {'ticket_id': ' '}}, {'authority': 'execute'},
            {'schema': 'v0'}, {'extra': 1}, {'evidence': 'not a uri'}, {'timing_ms': {'warm': -1}},
            {'timing_ms': {'total': 1}}, {'model': {'family': 'x'}}, {'model': {'requested': None}},
            {'conditions': {'source_revision': 'main'}}, {'conditions': {'gap': 'urn:gap:x'}},
        ):
            with self.subTest(changes=changes), self.assertRaises(bb.BindingError):
                self.assess(self.run_with(**changes))
        run = self.run_with()
        run['record']['cost_usd'] = float('nan')
        with self.assertRaises(bb.BindingError):
            self.assess(run)
        with self.assertRaises(bb.BindingError):
            bb.assess(run['record'], None, self.expected, self.verifiers[0])

    def test_schema_and_code_describe_the_same_binding(self):
        schema = json.loads((ROOT / 'models' / 'uribench-benchmark-binding.schema.json').read_text(encoding='utf-8'))
        conditions = schema['properties']['conditions']
        self.assertEqual(set(schema['required']), set(schema['properties']))
        self.assertEqual(set(schema['properties']), bb._BINDING_FIELDS)
        self.assertEqual(set(conditions['required']), set(bb.CONDITIONS))
        for name, pattern in bb.CONDITIONS.items():
            rule = conditions['properties'][name]
            rule = schema['$defs']['digest'] if '$ref' in rule else rule
            self.assertEqual(rule['pattern'], f'^{pattern.pattern}$', name)
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest('jsonschema is not installed')
        record_schema = json.loads((ROOT / 'models' / 'uribench-execution-record.schema.json').read_text(encoding='utf-8'))
        for run in self.document['runs']:
            Draft202012Validator(record_schema).validate(run['record'])
            if run['binding'] is not None:
                Draft202012Validator(schema).validate(run['binding'])

    def test_command_line(self):
        command = [sys.executable, str(ROOT / 'standard' / 'benchmark_binding.py')]
        good = subprocess.run([*command, str(EXAMPLE)], capture_output=True, text=True, check=False)
        self.assertEqual((good.returncode, len(json.loads(good.stdout)['ranking'])), (0, 2))
        bad = subprocess.run([*command, str(ROOT / 'examples' / 'uribench-policy.json')], capture_output=True, text=True, check=False)
        self.assertEqual((bad.returncode, json.loads(bad.stdout)['ok']), (1, False))


if __name__ == '__main__':
    unittest.main()
