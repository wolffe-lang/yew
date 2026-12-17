#!/usr/bin/env python3
"""Check the planner's actual outputs against the CI matrix and job wiring."""
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / '.github/workflows/ci.yml'
U, M, A = 'ubuntu-24.04', 'macos-latest', 'ubuntu-24.04-arm'
# Before plant selection: the original runnable cells, by workflow job ID.
# The step bodies (commands and their conditions) have a separate immutable
# witness in build-memory-test.py.
PR = {
    'legs': [None],
    'port': [U, A],
    'unit': list(range(1, 9)),
    'fuzz': ['port', 'port-2', 'against-c-1', 'against-c-2', 'against-c-3', 'against-c-4', 'against-c-5'],
    'checked-cases': list(range(1, 17)),
    'oracle': [U, M, A],
    'oracle-cmdcomp': [None],
    'macos-cmdcomp': [None],
}
FULL = dict(PR, **{'macos-perf': ['editor', 'components']})
PUSH = dict(FULL, **{'macos-fuzz': ['against-c-1', 'against-c-2', 'against-c-3', 'against-c-4']})
ALL = dict(PUSH, port=[U, M, A], **{'macos-unit': list(range(1, 9))})
# The scheduled profiles: Monday to Saturday nights, and a dispatch with
# profile=nightly, run every Linux cell and no macOS runner; Sunday, a full
# dispatch and a full-matrix pull request run every cell (ALL).
LINUX = dict({job: cells for job, cells in PR.items() if job != 'macos-cmdcomp'}, oracle=[U, A])
WEEKDAY, SUNDAY = '37 9 * * 1-6', '37 9 * * 0'
AXES = {'unit': 'shard', 'macos-unit': 'shard', 'checked-cases': 'shard',
        'fuzz': 'family', 'macos-fuzz': 'family', 'macos-perf': 'family'}
SELECT = "contains(fromJSON(needs.legs.outputs.suites || '[]'), '%s')"
EXCLUDE = "${{ fromJSON(needs.legs.outputs.exclude || '[]') }}"


def check(name, test):
    try:
        detail = test()
    except (AssertionError, KeyError, ValueError, subprocess.SubprocessError) as e:
        print(f'FAIL {name}: {e}', flush=True)
        return False
    print(f'PASS {name}' + (f' {detail}' if detail else ''), flush=True)
    return True


def jobs(text):
    blocks = re.split(r'^  ([a-z][a-z0-9-]*):\n', text.split('\njobs:\n', 1)[1], flags=re.M)
    return dict(zip(blocks[1::2], blocks[2::2]))


def field(block, key, indent=4, default=None):
    values = re.findall(r'^' + ' ' * indent + re.escape(key) + r': (.*)$', block, re.M)
    assert len(values) <= 1, f'duplicate {key}'
    return values[0] if values else default


def dependencies(block):
    needs = field(block, 'needs', default='')
    return tuple(needs.strip('[]').split(', ')) if needs else ()


def wiring(blocks):
    assert set(blocks) == set(ALL) | {'nightly-red'}, 'workflow jobs changed'
    lg = blocks['legs']
    assert 'ci/fanout-test.py' in lg and lg.index('ci/fanout-test.py') < lg.index('ci/legs.py --github-output'), 'tests must run before planning'
    for output in ('suites', 'exclude'):
        assert f'      {output}: ${{{{ steps.legs.outputs.{output} }}}}\n' in lg, f'missing output {output}'
    for job in ALL.keys() - {'legs'}:
        block = blocks[job]
        condition = SELECT % job
        needs = ('legs',)
        if job in ('oracle-cmdcomp', 'macos-cmdcomp'):
            condition = "!cancelled() && needs.legs.result == 'success' && " + condition
            needs += ('port',)
        elif job == 'macos-perf':
            needs += ('oracle', 'macos-cmdcomp')
        assert field(block, 'if') == '${{ ' + condition + ' }}', f'{job}: wrong admission condition'
        assert dependencies(block) == needs, f'{job}: wrong dependencies'
        if job in AXES:
            assert field(block, 'exclude', 8) == EXCLUDE, f'{job}: missing cell selector'
        if job in ('port', 'oracle'):
            assert field(block, 'include', 8) == "${{ fromJSON(needs.legs.outputs.matrix_" + job + " || '[]') }}", job


def leaves(blocks, plan, night_red=False):
    selected = set(plan['suites'])
    assert selected <= ALL.keys() - {'legs'}, f'bad suite set: {selected}'
    assert len(selected) == len(plan['suites']), 'duplicate suite'
    result = {'legs': [None]}
    for job in sorted(selected):
        block = blocks[job]
        if job in ('port', 'oracle'):
            cells = [row['os'] for row in plan['matrix_' + job]]
        elif job in AXES:
            key = AXES[job]
            values = field(block, key, 8, default='')
            assert re.fullmatch(r'\[[a-z0-9, -]+\]', values), f'{job}: invalid {key} list'
            cells = [int(v) if v.isdecimal() else v for v in values[1:-1].split(', ')]
            cells = [v for v in cells if {key: v} not in plan['exclude']]
        else:
            cells = [None]
        assert cells and len(cells) == len(set(cells)), f'{job}: empty or duplicate cell list'
        result[job] = cells
    if night_red:
        result['nightly-red'] = [None]
    return result


def validate_leaves(got, want):
    for job in sorted(got.keys() | want.keys()):
        if got.get(job) != want.get(job):
            missing = set(want.get(job, [])) - set(got.get(job, []))
            extra = set(got.get(job, [])) - set(want.get(job, []))
            raise AssertionError(f'{job}: missing={sorted(map(str, missing))} unexpected={sorted(map(str, extra))}; '
                                 f"observed={got.get(job)} expected={want.get(job)}")
    return f'runnable={sum(map(len, got.values()))}'


def limit(block, selected, job):
    value = field(block, 'max-parallel', 6, default='')
    assert value, f'{job}: missing max-parallel'
    if value.isdecimal():
        assert int(value) > 0, f'{job}: invalid max-parallel'
        return int(value)
    dynamic = re.fullmatch(r"\$\{\{ " + re.escape(SELECT).replace('%s', '([a-z-]+)') + r" && 1 \|\| 2 \}\}", value)
    assert dynamic, f'{job}: unknown max-parallel expression {value}'
    return 1 if dynamic[1] in selected else 2


def peak(blocks, cells):
    # A dependency (even one that fails) cannot run concurrently with its
    # dependent. The maximum weighted antichain bounds even a non-FIFO queue.
    def ancestors(job):
        return {p for dep in dependencies(blocks[job]) for p in (dep, *ancestors(dep))}
    before = {j: ancestors(j) for j in cells}
    runners = {j: min(len(v), limit(blocks[j], cells, j)) if j in AXES or j in ('port', 'oracle') else 1
               for j, v in cells.items()}
    return max(sum(runners[j] for j in group)
               for size in range(1, len(cells) + 1)
               for group in itertools.combinations(cells, size)
               if not any(a in before[b] or b in before[a] for a, b in itertools.combinations(group, 2)))


def bounded(blocks, cells, cap):
    slots = peak(blocks, cells)
    assert slots <= cap, f'{slots} concurrent runners exceeds {cap}'
    return f'peak<={slots}'


def payload(branch='test-plant-checked-cases--1', *, draft=True, base='work', fork=False,
            title='Plant for #42 (do not merge)'):
    repo = {'full_name': 'example/yew', 'default_branch': 'trunk'}
    return {'repository': repo, 'pull_request': {'title': title, 'draft': draft,
            'base': {'ref': base, 'repo': repo},
            'head': {'ref': branch, 'repo': {'full_name': 'fork/yew'} if fork else repo}}}


def plan(event='pull_request', data=None, label='', code=0, schedule='', profile=''):
    with tempfile.TemporaryDirectory(prefix='fanout-') as tmp:
        event_path = Path(tmp) / 'event.json'
        event_path.write_text(json.dumps(data or {}))
        output = Path(tmp) / 'output'
        env = {'PATH': os.environ['PATH'], 'HOME': tmp, 'SHELL': '/bin/sh', 'EVENT': event,
               'LABELS': label, 'GITHUB_EVENT_PATH': str(event_path), 'SCHEDULE': schedule, 'PROFILE': profile}
        child = subprocess.run([sys.executable, '-I', str(ROOT / 'ci/legs.py'), '--github-output', str(output)],
                               cwd=ROOT, env=env, capture_output=True, text=True, timeout=15)
        assert child.returncode == code, f'{event}: exit {child.returncode}, expected {code}: {child.stderr}'
        if code:
            assert not output.exists(), 'a refused plant published a plan'
            return child.stderr
        assert output.read_text() == child.stdout, 'plan/output mismatch'
        return {key: json.loads(raw) for key, raw in (line.split('=', 1) for line in child.stdout.splitlines())}


def event_case(blocks, event, expected, *, label='', data=None, cap=10, schedule='', profile=''):
    selected = plan(event, data, label, schedule=schedule, profile=profile)
    actual = leaves(blocks, selected, night_red=(event == 'schedule'))
    count = validate_leaves(actual, expected)
    return count + ' ' + bounded(blocks, actual, cap)


def plant_cases(blocks):
    # Every legal job and cell, including macOS artifact producers, is
    # checked end-to-end through GITHUB_OUTPUT, not just through a selector
    # helper. Multiple declared cells use the same job cap as the full run.
    for job, values in ALL.items():
        for cell in [None] + [v for v in values if v is not None]:
            target = job + (f'--{cell}' if cell is not None else '')
            want = {'legs': [None]}
            if job != 'legs':
                want[job] = [cell] if cell is not None else values
            if job == 'macos-perf':
                want.update(oracle=[M], **{'macos-cmdcomp': [None]})
            result = plan(data=payload(branch='test-plant-' + target), label='full-matrix')
            validate_leaves(leaves(blocks, result), want)
    for suffix in ('test-plant-checked-cases--16-ab12cd34', 'test-plant-checked-cases--16'):
        event_case(blocks, 'pull_request', {'legs': [None], 'checked-cases': [16]}, data=payload(branch=suffix), cap=1)
    return 'all suites and cells; a checked-case plant is 2 runnable jobs, 1 at a time'


def refusal_cases():
    for target in ('normal', 'test-plant-', 'test-plant-unknown', 'test-plant-checked-cases--17',
                   'test-plant-oracle--linux', 'test-plant-macos-cmdcomp--anything', 'test-plant-legs--1',
                   'test-plant-unit--', 'test-plant-unit--1--2'):
        assert 'plant' in plan(data=payload(branch=target), code=2), target
    return 'no output for missing, malformed or unknown targets'


def cap_control(blocks):
    uncapped = dict(blocks)
    job = 'checked-cases'
    original = uncapped[job]
    uncapped[job] = re.sub(r'^      max-parallel: .*$', '      max-parallel: 16', original, count=1, flags=re.M)
    assert uncapped[job] != original, 'could not plant the cap control'
    cells = leaves(uncapped, plan(label='full-matrix'))
    try:
        bounded(uncapped, cells, 10)
    except AssertionError as e:
        assert 'concurrent runners exceeds 10' in str(e), e
        return str(e)
    raise AssertionError('an effectively uncapped checked-cases matrix was accepted')


def main():
    text = WORKFLOW.read_text()
    blocks = jobs(text)
    checks = [
        ('fanout-workflow-wiring', lambda: wiring(blocks)),
        ('fanout-ordinary-pr-leaves', lambda: event_case(blocks, 'pull_request', PR)),
        ('fanout-full-pr-leaves', lambda: event_case(blocks, 'pull_request', ALL, label='full-matrix')),
        ('fanout-trunk-leaves', lambda: event_case(blocks, 'push', PUSH)),
        ('fanout-nightly-leaves', lambda: event_case(blocks, 'schedule', dict(LINUX, **{'nightly-red': [None]}),
                                                     schedule=WEEKDAY)),
        ('fanout-sunday-leaves', lambda: event_case(blocks, 'schedule', dict(ALL, **{'nightly-red': [None]}),
                                                    schedule=SUNDAY)),
        ('fanout-dispatch-leaves', lambda: event_case(blocks, 'workflow_dispatch', ALL, data=payload())),
        ('fanout-dispatch-nightly-leaves', lambda: event_case(blocks, 'workflow_dispatch', LINUX, data=payload(),
                                                              profile='nightly')),
        ('fanout-plant-single-suite', lambda: plant_cases(blocks)),
        ('fanout-plant-invalid', refusal_cases),
        ('fanout-uncapped-control-refused', lambda: cap_control(blocks)),
    ]
    for name, data in [('ready', payload(draft=False)), ('default-target', payload(base='trunk')),
                       ('fork', payload(fork=True)), ('ordinary-title', payload(title='An actual change'))]:
        checks.append((f'fanout-not-plant-{name}', lambda data=data: event_case(blocks, 'pull_request', ALL,
                                                                               data=data, label='full-matrix')))
    return 0 if all([check(name, test) for name, test in checks]) else 1


if __name__ == '__main__':
    sys.exit(main())
