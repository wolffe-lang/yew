#!/usr/bin/env python3
"""The Linux weighted roster is complete, measured, and bounded."""
import copy
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parent.parent
LAYOUT = runpy.run_path(str(ROOT / 'ci/linux-unit-layout.py'))


class LayoutTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / 'ci/linux-unit-plan.json').read_text())

    def test_landed_roster_is_partitioned_once(self):
        plan = LAYOUT['verified'](ROOT, self.data)
        files = [f for shard in plan['shards'] for f in shard['files']]
        self.assertEqual(len(files), len(set(files)))
        self.assertEqual(len(files), plan['files'])
        self.assertLessEqual(max(s['budget_seconds'] for s in plan['shards']), 2 * plan['limit_seconds'] // 3)

    def test_duplicate_cannot_replace_a_different_file(self):
        old, nxt, *_ = self.data['shards']
        nxt['files'][0] = old['files'][0]
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            LAYOUT['verified'](ROOT, self.data)

    def test_missing_file_and_over_budget_are_distinct(self):
        broken = copy.deepcopy(self.data)
        broken['shards'][-1]['files'].pop()
        with self.assertRaisesRegex(ValueError, 'missing'):
            LAYOUT['verified'](ROOT, broken)
        self.data['shards'][0]['budget_seconds'] = self.data['modeled_ceiling_seconds'] + 1
        with self.assertRaisesRegex(ValueError, 'two-thirds'):
            LAYOUT['verified'](ROOT, self.data)

    def test_selection_refuses_wrong_denominator_and_out_of_range(self):
        group = self.data['shards'][0]['files']
        total = len(self.data['shards'])
        self.assertEqual(LAYOUT['select'](self.data, f'1/{total}'), group)
        for selector in ('0/8', f'{total + 1}/{total}', f'1/{total - 1}'):
            with self.assertRaises(ValueError):
                LAYOUT['select'](self.data, selector)


if __name__=='__main__':
    unittest.main()
