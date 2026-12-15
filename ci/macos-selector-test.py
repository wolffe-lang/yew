#!/usr/bin/env python3
"""Named macOS perf selection and hard-gate preservation checks."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
workflow = (ROOT / '.github/workflows/ci.yml').read_text()

def block(name):
    match = re.search(r'^  ' + re.escape(name) + r':\s*\n(.*?)(?=^  [\w-]+:\s*$|\Z)', workflow, re.M | re.S)
    assert match, name
    return match.group(1)

def plan(event, labels=''):
    env = {k: v for k, v in os.environ.items() if k not in ('EVENT', 'LABELS', 'PROFILE', 'SCHEDULE', 'LEGS_TOKEN', 'GITHUB_SHA', 'GITHUB_REPOSITORY')}
    env.update(PROFILE='full', SCHEDULE='37 9 * * 0')
    env['LABELS'] = labels
    result = subprocess.run([sys.executable, str(ROOT / 'ci/legs.py'), '--event', event, '--json'], env=env, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)

ordinary = plan('pull_request')
labelled = plan('pull_request', 'full-matrix')
night = plan('schedule')
dispatch = plan('workflow_dispatch')
checks = {
    'yew-perf-selector-ordinary-pr': ordinary['macos_perf'] is False,
    'yew-perf-selector-opt-in-pr': labelled['macos_perf'] is True,
    'yew-perf-selector-weekly-dispatch': night['macos_perf'] is True and dispatch['macos_perf'] is True,
    # The hard oracle and its perf_cmdcomp harness build run at the label (the
    # merge gate) and wherever the full sweep runs; an ordinary pull request
    # runs the macOS smoke in their place.
    'yew-perf-selector-hard-oracle-at-label': any(leg['os'] == 'macos-latest' for leg in labelled['matrix_oracle']) and not any(leg['os'] == 'macos-latest' for leg in ordinary['matrix_oracle']) and ordinary.get('macos_smoke') is True and labelled.get('macos_smoke') is False and "tools/run-perf-cmdcomp --build-only" in block('macos-cmdcomp'),
    'yew-perf-selector-label-wiring': "LABELS: ${{ join(github.event.pull_request.labels.*.name, ',') }}" in block('legs') and 'types: [opened, synchronize, reopened, labeled, unlabeled]' in workflow,
    'yew-perf-selector-setup-hard': 'continue-on-error: true\n    steps:' not in block('macos-perf') and 'Restore and verify this head' in block('macos-perf'),
    'yew-perf-selector-nightly-alert': 'macos-perf' in block('nightly-red') and "github.event_name == 'schedule'" in block('nightly-red'),
}
for name, ok in checks.items():
    print(('PASS ' if ok else 'FAIL ') + name)
sys.exit(not all(checks.values()))
