"""Linux process and file-lock witnesses. Use only in disposable test containers."""
import fcntl
import os
from pathlib import Path
import runpy
import signal
import sys
import time
import traceback

if len(sys.argv) != 5:
    raise SystemExit('ownership.py ROOT EDITOR NEW_WORK {red|fixed|plant}')
ns = runpy.run_path(str(Path(__file__).with_name('terminal.py')))
editor, wait, shows, mode, base, fixed, label, trial = (
    ns[x] for x in ('editor', 'wait', 'shows', 'mode', 'base', 'fixed', 'label', 'trial'))


def fixture(name):
    root = base/name
    (root/'work').mkdir(parents=True)
    f = root/'work/fixture.txt'
    f.write_bytes(b'alpha!\n')
    return root, f


def blocked(path):
    with path.open('rb') as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def journal(root):
    stream, = (root/'reader/state/yew/journal').glob('*.yewj')
    owner = Path(str(stream) + '.owner')
    assert stream.read_bytes().startswith(b'YEWJ')
    if fixed:
        assert owner.exists() and blocked(owner), 'no active owner lock'
    else:
        assert not owner.exists(), 'unexpected baseline ownership'
    return stream, owner


def assert_cloexec(pid, owner):
    proc = Path('/proc')/str(pid)
    matches = []
    for fd in (proc/'fd').iterdir():
        try:
            if fd.samefile(owner):
                info = (proc/'fdinfo'/fd.name).read_text().splitlines()
                flags, = [int(x.split()[1], 8) for x in info if x.startswith('flags:')]
                matches.append(flags)
        except FileNotFoundError:
            pass
    assert len(matches) == 1 and matches[0] & os.O_CLOEXEC, matches


def active(name):
    root, f = fixture(name)
    with editor(root, 'reader') as a:
        a.send(b'iQ')
        wait(a, lambda v: shows(v, 'Qalpha!'), 'owner typing')
        stream, owner = journal(root)
        before = stream.read_bytes()
        pid = a.pid if name != 'suspended' else int((root/'editor.pid').read_text())
        if fixed:
            assert owner.read_text().strip() == str(pid)
            assert_cloexec(pid, owner)
        try:
            if name == 'suspended':
                a.send(b'\x1b')
                mode(a, 'L')
                a.send(b'\x1a')
                wait(a, lambda _: (root/'stopped').exists() and (root/'stopped').stat().st_size, 'Ctrl-Z')
                assert int((root/'stopped').read_text()) == signal.SIGTSTP
                if fixed: assert blocked(owner)
            with editor(root, 'second') as b:
                if not fixed:
                    wait(b, lambda v: '[r]ecover' in v[-1], 'baseline offers a live journal')
                    b.send(b'\x1b')
                b.send(b'iX')
                needle = 'another yew has this file open' if fixed else 'recovery data'
                v = wait(b, lambda v: needle in v[-1], 'first refusal')
                print('HELD', name, v[-1], flush=True)
                assert not shows(v, 'Xalpha!') and stream.read_bytes() == before
                if fixed:
                    assert '[r]ead-only' in v[-1] and '[e]dit' in v[-1] and f'({pid})' in v[-1]
                    b.send(b'rYZ')
                    v = wait(b, lambda v: 'read-only:' in v[-1], 'read-only without reprompt')
                    assert '[e]dit' not in v[-1] and not shows(v,'Yalpha!')
                    assert blocked(owner) and stream.read_bytes() == before
                else:
                    # Escape clears the recovery notice and leaves Insert on, so a second
                    # Escape is needed before the quit's ':' can open the command line
                    # instead of being typed (and refused) as text.
                    b.send(b'\x1b')
                    b.send(b'\x1b')
                    v = wait(b, lambda v: v[-1].startswith(' L '), 'mode L after the refusal')
                    assert not shows(v, 'Xalpha!') and stream.read_bytes() == before
        finally:
            if name == 'suspended':
                (root/'resume').touch()
                a.pump(.3)
        assert a.ex('w')
        wait(a, lambda v: f.read_bytes() == b'Qalpha!\n' and not stream.exists(), 'first writer committed')
        assert not owner.exists()


def fallback(name):
    root, f = fixture(name)
    with editor(root, 'reader') as a:
        for ch in (b'Q', b'X'):
            a.send(b'i' + ch)
            wait(a, lambda v: shows(v, ch.decode()), 'typing without lock')
            assert a.ex('w')
            wait(a, lambda _: ch in f.read_bytes(), 'saved on unsupported filesystem')
        log = root/'reader/yew.log'
        lines = log.read_text().splitlines() if log.exists() else []
        assert sum('journal locking unavailable' in line for line in lines) == int(fixed)
        if fixed:
            trace = (root/'fault').read_text().splitlines()
            assert len(trace) == 2 and all(line.startswith('try ') for line in trace), trace
        else:
            assert not (root/'fault').exists()
    assert b'Q' in f.read_bytes() and b'X' in f.read_bytes()


def worker():
    root, f = fixture('held-worker')
    try:
        with editor(root, 'reader') as a:
            a.send(b'iQ')
            wait(a, lambda v: shows(v, 'Qalpha!'), 'owner text')
            stream, owner = journal(root)
            wait(a, lambda _: (root/'held').exists() and (root/'held').stat().st_size, 'held workspace writer')
            worker_pid = int((root/'held').read_text().split()[0])
            assert worker_pid != a.pid
            if fixed: assert_cloexec(a.pid, owner)
        assert stream.exists() and not owner.exists()
        lease, = (root/'reader/state/yew/workspaces').glob('*/lock.owner')
        assert blocked(lease) and not (root/'release').exists()
        with editor(root, 'reopen') as b:
            b.send(b'r')
            v = wait(b, lambda v: shows(v, 'Qalpha!'), 'immediate recovery with helper alive')
            assert 'another yew has this file open' not in v[-1]
            assert blocked(lease) and Path('/proc', str(worker_pid)).exists()
            b.send(b'iY')
            wait(b, lambda v: shows(v, 'Yalpha!') or shows(v, 'YQalpha!'), 'edit after recovery')
            assert b.ex('w')
            assert f.read_bytes() in (b'YQalpha!\n', b'QYalpha!\n')
    finally:
        (root/'release').touch()


rows = ['active', 'suspended', 'unsupported', 'lock-io', 'held-worker', 'crash']
assert len(set(rows)) == 6
failures = []
for name in rows:
    try:
        if name in ('active', 'suspended'):
            active(name)
        elif name in ('unsupported', 'lock-io'):
            fallback(name)
        elif name == 'held-worker':
            worker()
        else:
            trial('crash')
    except Exception:
        traceback.print_exc()
        failures.append(name)
        print('FAIL', label, name, flush=True)
    else:
        print('PASS', label, name, flush=True)
print('OWNERSHIP', label, len(rows), 'FAILED', len(failures), *failures)
sys.exit(int(bool(failures)))
