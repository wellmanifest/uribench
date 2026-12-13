"""Tests for wellmanifest/uribench S1 conformance checker."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'standard'))

import uribench_check  # noqa: E402


class UriBenchCheckTests(unittest.TestCase):
    def _base(self) -> dict:
        return json.loads((ROOT / 'examples' / 'uribench-policy.json').read_text(encoding='utf-8'))

    def test_valid_example_passes(self):
        self.assertEqual(uribench_check.check_config(self._base()), [])

    def test_negative_codes_001_to_007(self):
        cases = [
            ('URIBENCH-001', {'schema': 'wrong'}),
            ('URIBENCH-002', {'objective': 'speed_first'}),
            ('URIBENCH-003', {'grants_execution_authority': True}),
            ('URIBENCH-004', {'fail_closed_halt_classes': []}),
            ('URIBENCH-005', {'service_url': 'http://0.0.0.0:18795'}),
            ('URIBENCH-006', {'lock_path': '/tmp/uribench.lock'}),
            ('URIBENCH-007', {'continuous': {'enabled': True, 'isolated_worktrees': False, 'max_tickets_per_cycle': 99}}),
        ]
        for expected_code, patch in cases:
            doc = self._base()
            doc.update(patch)
            codes = {f['code'] for f in uribench_check.check_config(doc)}
            self.assertIn(expected_code, codes, f'expected {expected_code}, got {codes}')


if __name__ == '__main__':
    unittest.main()
