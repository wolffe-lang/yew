#!/usr/bin/env python3
"""Controls for the measured Linux unit partition."""
from pathlib import Path
import runpy
import tempfile
import unittest

PATH = Path(__file__).with_name('plan-linux-unit-shards.py')
PLAN = runpy.run_path(str(PATH))
HEAD = '1' * 40


class PartitionTest(unittest.TestCase):
    def test_capacity_partition_preserves_every_file(self):
        times = {'a': (8, 4), 'b': (7, 7), 'c': (4, 2), 'd': (3, 2)}
        plan = PLAN['balance'](times, limit=30, setup=1, padding_percent=0, first=1, last=4)
        self.assertEqual(len(plan), 2)
        self.assertEqual(sorted(f for row in plan for f in row['files']), sorted(times))
        self.assertLessEqual(max(row['budget_seconds'] for row in plan), 20)
        self.assertEqual(plan, PLAN['balance'](dict(reversed(list(times.items()))),
                                               limit=30, setup=1, padding_percent=0, first=1, last=4))

    def test_wide_file_and_total_capacity_refuse(self):
        for times in ({'a': (11, 10)}, {'a': (8, 4), 'b': (7, 7)}):
            with self.assertRaisesRegex(ValueError, 'two-thirds'):
                PLAN['balance'](times, limit=30, setup=1, padding_percent=0, first=1, last=1)

    def test_padding_and_setup_count(self):
        plan = PLAN['balance']({'a': (4, 6)}, limit=30, setup=3, padding_percent=20, first=1, last=1)
        self.assertEqual(plan[0]['budget_seconds'], 15)

    def test_missing_wrong_head_and_invalid_times_refuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'timings.tsv'
            hdr = 'head\tfile\twolf_test_wall_s\tnative_wall_s\n'
            for text in (f'{HEAD}\ta\t1\t2\n',
                         f'{HEAD}\ta\t1\t2\n{"2"*40}\tb\t3\t4\n',
                         f'{HEAD}\ta\tNaN\t2\n{HEAD}\tb\t3\t4\n'):
                p.write_text(hdr + text)
                with self.assertRaises(ValueError):
                    PLAN['load']([p], HEAD, {'a', 'b'})
            p.write_text(hdr + f'{HEAD}\ta\t1\t2\n{HEAD}\tb\t3\t4\n{HEAD}\ta\t5\t1\n')
            self.assertEqual(PLAN['load']([p], HEAD, {'a', 'b'}), {'a': (5, 2), 'b': (3, 4)})


if __name__ == '__main__':
    unittest.main()
