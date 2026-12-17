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
    return match.group(1) if match else ''


def plan(event, labels='', profile='full', schedule='37 9 * * 0'):
    env = {k: v for k, v in os.environ.items() if k not in ('EVENT', 'LABELS', 'PROFILE', 'SCHEDULE', 'LEGS_TOKEN', 'GITHUB_SHA', 'GITHUB_REPOSITORY')}
    env.update(PROFILE=profile, SCHEDULE=schedule)
    env['LABELS'] = labels
    result = subprocess.run([sys.executable, str(ROOT / 'ci/legs.py'), '--event', event, '--json'], env=env, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)

def campaign_commands(job):
    """Read the selected oracle campaign commands in workflow order."""
    campaigns = []
    for step in re.split(r'^      - name: ', block(job), flags=re.M)[1:]:
        match = re.match(r"goldens, campaign (01|03|04|07)(?: \(| on the native tier |'s recorder,)", step)
        if match:
            body = step.partition('        run: |\n')[2]
            commands = [line.rstrip() for line in body.splitlines()
                        if line.strip() and not line.lstrip().startswith('#')]
            campaigns.append((match[1], commands))
    return campaigns


ordinary = plan('pull_request')
labelled = plan('pull_request', 'full-matrix')
night = plan('schedule')
dispatch = plan('workflow_dispatch')
smoke = block('macos-smoke')
oracle_commands = [(campaign, [line.replace('target/release/yew', 'target/native/yew') for line in commands])
                   for campaign, commands in campaign_commands('oracle')]
checks = {
    'yew-macos-smoke-selected-on-ordinary-pr': ordinary.get('macos_smoke') is True,
    'yew-macos-smoke-only-on-ordinary-pr': all(data.get('macos_smoke') is False for data in (
        labelled, plan('push'), night, plan('schedule', schedule='37 9 * * 1-6'),
        dispatch, plan('workflow_dispatch', profile='nightly'))),
    'yew-macos-smoke-workflow-wiring': (
        'macos_smoke: ${{ steps.legs.outputs.macos_smoke }}' in block('legs')
        and 'if: ${{ needs.legs.outputs.macos_smoke == \'true\' }}' in smoke
        and 'needs: legs' in smoke and 'runs-on: macos-latest' in smoke
        and 'not the merge gate' in smoke and 'timeout-minutes: 45' in smoke
        and 'tools/oracle --cc clang --build-only' in smoke and 'tools/fetch-toolchain' in smoke
        and 'tools/build --native' in smoke and 'tools/build-demo --native' in smoke
        and '--release' not in smoke and 'target/release/' not in smoke),
    'yew-macos-smoke-uses-oracle-commands-on-native-tier': (
        [name for name, _ in oracle_commands] == ['01', '03', '04', '07']
        and all(commands for _, commands in oracle_commands)
        and campaign_commands('macos-smoke') == oracle_commands),
    'yew-perf-selector-ordinary-pr': ordinary['macos_perf'] is False,
    'yew-perf-selector-opt-in-pr': labelled['macos_perf'] is True,
    'yew-perf-selector-weekly-dispatch': night['macos_perf'] is True and dispatch['macos_perf'] is True,
    'yew-perf-selector-hard-oracle-on-full': (
        not any(leg['os'] == 'macos-latest' for leg in ordinary['matrix_oracle'])
        and labelled['matrix_oracle'] == night['matrix_oracle'] == dispatch['matrix_oracle']
        and any(leg['os'] == 'macos-latest' for leg in labelled['matrix_oracle'])
        and "tools/run-perf-cmdcomp --build-only" in block('macos-cmdcomp')),
    'yew-perf-selector-label-wiring': "LABELS: ${{ join(github.event.pull_request.labels.*.name, ',') }}" in block('legs') and 'types: [opened, synchronize, reopened, labeled, unlabeled]' in workflow,
    'yew-perf-selector-setup-hard': 'continue-on-error: true\n    steps:' not in block('macos-perf') and 'Restore and verify this head' in block('macos-perf'),
    'yew-perf-selector-nightly-alert': 'macos-perf' in block('nightly-red') and "github.event_name == 'schedule'" in block('nightly-red'),
}
for name, ok in checks.items():
    print(('PASS ' if ok else 'FAIL ') + name)
sys.exit(not all(checks.values()))
