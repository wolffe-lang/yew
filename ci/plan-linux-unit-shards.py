#!/usr/bin/env python3
"""Draft a Linux unit partition from a complete measured cost ledger.

Ledger columns: head, file, wolf_test_wall_s, native_wall_s. Each row is
measured at the named head. Multiple times for a file keep the larger time
in each lane. This tool neither starts jobs nor changes the CI planner.
"""
import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import json
from pathlib import Path
import re


def load(ledgers, head, expected):
    times = {}
    for ledger in ledgers:
        with ledger.open() as fd:
            reader = csv.DictReader(fd, delimiter='\t')
            if reader.fieldnames is None or not {'head', 'file', 'wolf_test_wall_s', 'native_wall_s'}.issubset(reader.fieldnames):
                raise ValueError(f'{ledger}: missing timing columns')
            for number, row in enumerate(reader, 2):
                path = row['file']
                if row['head'] != head or path not in expected:
                    raise ValueError(f'{ledger}:{number}: wrong head or unknown file {path!r}')
                try:
                    a, b = (Decimal(row[x]) for x in ('wolf_test_wall_s', 'native_wall_s'))
                except (InvalidOperation, TypeError):
                    raise ValueError(f'{ledger}:{number}: unreadable file time') from None
                if any(not x.is_finite() or not 0 < x <= 86400 for x in (a, b)):
                    raise ValueError(f'{ledger}:{number}: file times must be positive and finite')
                c, d = times.get(path, (0, 0))
                times[path] = max(a, c), max(b, d)
    missing = expected - times.keys()
    if missing:
        raise ValueError(f'missing timing rows for {len(missing)} files: {", ".join(sorted(missing)[:8])}')
    return times


def balance(times, *, limit, setup, padding_percent, first, last):
    if not 1 <= first <= last <= len(times) or limit < 1 or setup < 0 or padding_percent < 0:
        raise ValueError('invalid timeout, overhead, padding, or shard range')
    ceiling = 2 * limit // 3
    padding = Decimal(100 + padding_percent) / 100
    weights = {path: int((Decimal(a + b) * padding).to_integral_value(rounding=ROUND_CEILING))
               for path, (a, b) in times.items()}
    by_cost = sorted(weights, key=lambda path: (-weights[path], path))
    for count in range(first, last + 1):
        groups = [[] for _ in range(count)]
        costs = [setup] * count
        for path in by_cost:
            at = min(range(count), key=lambda i: (costs[i], i))
            groups[at].append(path)
            costs[at] += weights[path]
        if max(costs) <= ceiling:
            # The test driver visits subdirectories before top-level files.
            return [dict(shard=i, budget_seconds=cost, files=sorted(group, key=lambda p: (-p.count('/'), p)))
                    for i, (group, cost) in enumerate(zip(groups, costs), 1)]
    raise ValueError(f'{last} shards cannot fit the two-thirds ceiling ({ceiling}s) with this measured ledger')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--head', required=True)
    p.add_argument('--ledger', type=Path, action='append', required=True)
    p.add_argument('--limit-seconds', type=int, default=162 * 60)
    p.add_argument('--setup-seconds', type=int, default=60)
    p.add_argument('--padding-percent', type=int, default=20)
    p.add_argument('--min-shards', type=int, default=8)
    p.add_argument('--max-shards', type=int, default=16)
    ns = p.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', ns.head):
        p.error('--head must be a full lowercase commit SHA')
    files = {str(f.relative_to(ns.repo)) for pat in ('src/*/*_test.lu', 'src/*_test.lu')
             for f in ns.repo.glob(pat) if f.is_file()}
    try:
        times = load(ns.ledger, ns.head, files)
        plan = balance(times, limit=ns.limit_seconds, setup=ns.setup_seconds, padding_percent=ns.padding_percent,
                       first=ns.min_shards, last=ns.max_shards)
    except (OSError, ValueError) as err:
        p.error(str(err))
    print(json.dumps(dict(head=ns.head, files=len(files), limit_seconds=ns.limit_seconds,
                          modeled_ceiling_seconds=2 * ns.limit_seconds // 3, setup_seconds=ns.setup_seconds,
                          padding_percent=ns.padding_percent, shards=plan), indent=2))


if __name__ == '__main__':
    main()
