#!/usr/bin/env python3
"""Validate the measured Linux unit partition and offer one ordered shard."""
import json
from pathlib import Path
import re
import runpy
import sys

ROOT = Path(__file__).resolve().parent.parent


def verified(repo, data=None):
    if data is None:
        data = json.loads((repo / 'ci/linux-unit-plan.json').read_text())
    paths = {str(f.relative_to(repo)) for pat in ('src/*/*_test.lu', 'src/*_test.lu')
             for f in repo.glob(pat) if f.is_file()}
    groups = data['shards']
    if not groups or [s['shard'] for s in groups] != list(range(1, len(groups) + 1)) or any(not s['files'] for s in groups):
        raise ValueError('missing or unordered Linux unit shard')
    planned = [f for group in groups for f in group['files']]
    if len(planned) != len(set(planned)):
        raise ValueError('duplicate Linux unit file in weighted plan')
    missing, extra = paths - set(planned), set(planned) - paths
    if missing or extra or len(paths) != data['files']:
        raise ValueError(f'Linux unit coverage missing={sorted(missing)}, unexpected={sorted(extra)}')
    if data['limit_seconds'] != 162 * 60 or data['modeled_ceiling_seconds'] != 108 * 60 or any(
            not 0 < group['budget_seconds'] <= data['modeled_ceiling_seconds'] for group in groups):
        raise ValueError('Linux unit shard exceeds the two-thirds ceiling of the 162-minute limit')
    planner = runpy.run_path(str(repo / 'ci/plan-linux-unit-shards.py'))
    if not re.fullmatch('[a-f0-9]{40}', data['head']):
        raise ValueError('invalid measured source head')
    times = planner['load']([repo / 'ci/linux-unit-costs.tsv'], data['head'], paths)
    reproduced = planner['balance'](times, limit=data['limit_seconds'], setup=data['setup_seconds'],
                                    padding_percent=data['padding_percent'], first=8, last=16)
    if reproduced != groups:
        raise ValueError('weighted Linux unit plan differs from the measured ledger')
    return data


def select(data, selector):
    match = re.fullmatch(r'([1-9][0-9]*)/([1-9][0-9]*)', selector)
    total = len(data['shards'])
    if not match or int(match[2]) != total or not 1 <= int(match[1]) <= total:
        raise ValueError(f'weighted Linux shard must be I/{total}, 1 <= I <= {total}')
    return data['shards'][int(match[1]) - 1]['files']


def main(args):
    data = verified(ROOT)
    if args == ['--validate']:
        peak = max(s['budget_seconds'] for s in data['shards'])
        print(f'PASS linux-unit-plan files={data["files"]} shards={len(data["shards"])} '
              f'modeled_peak_seconds={peak} ceiling_seconds={data["modeled_ceiling_seconds"]}')
    elif len(args) == 2 and args[0] == '--select':
        print(*select(data, args[1]), sep='\n')
    else:
        raise ValueError('expected --validate or --select I/N')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f'FAIL linux-unit-plan: {err}', file=sys.stderr)
        raise SystemExit(1)
