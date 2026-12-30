#!/usr/bin/env python3
"""The contrast exceptions are measured bounds: each is needed, none is loose."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bundled import EXCEPTIONS, PORTS
from palette import inventory, judge

given = inventory()
for (name, pair, tier), (floor, reason) in EXCEPTIONS.items():
    assert name in PORTS and tier in ('truecolor', '256') and reason == 'upstream colour kept'
    assert not judge(name, *given, EXCEPTIONS), name
    without = {key: value for key, value in EXCEPTIONS.items() if key != (name, pair, tier)}
    raised = dict(EXCEPTIONS)
    raised[name, pair, tier] = (floor + .0001, reason)
    for table in (without, raised):
        assert any(f'{tier} {pair}=' in e for e in judge(name, *given, table)), (name, pair, tier)
    print(f'PASS theme-bundled-exception {name} {pair} {tier}')
