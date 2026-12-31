"""Reproduce an outside file change across real 24x80 terminal sessions."""
import contextlib
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import time
import traceback

if len(sys.argv) != 5:
    raise SystemExit('terminal.py ROOT EDITOR WORK {red|fixed|plant}')
repo, exe, base = map(lambda s: Path(s).resolve(), sys.argv[1:4])
label = sys.argv[4]
assert label in ('red', 'fixed', 'plant')
fixed = label == 'fixed'
HERE = Path(__file__).resolve().parent
Session = runpy.run_path(str(repo/'tools/editing-row'))['Session']
VT = runpy.run_path(str(repo/'tests/selection/terminal.py'))['VT']
rows = ('rename', 'other-editor', 'checkout', 'commit', 'after-save', 'idle-clean', 'dirty', 'shared-owner', 'crash', 'retry', 'reload-again')
ORIGINAL = b'alpha!\n'
OUTSIDE = b'bravo!\n'


def git(path, *args):
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
               GIT_AUTHOR_NAME='Fixture', GIT_COMMITTER_NAME='Fixture',
               GIT_AUTHOR_EMAIL='fixture@invalid', GIT_COMMITTER_EMAIL='fixture@invalid')
    subprocess.run(['git', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', *args],
                   cwd=path, stdin=subprocess.DEVNULL, check=True, timeout=10, env=env)


def stamp(file):
    st = file.stat()
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)


def screen(s):
    vt = VT()
    try:
        vt.feed(bytes(s.raw))
    except (IndexError, ValueError):
        return [''] * 24
    return vt.rows()


def wait(s, want, what):
    end = time.monotonic() + 7
    while time.monotonic() < end and s.alive():
        lines = screen(s)
        if want(lines):
            return lines
        s.pump(0.04)
    raise AssertionError(f'waiting for {what}; row2={screen(s)[1]!r} footer={screen(s)[-1]!r} status={s.status}')


def mode(s, m):
    wait(s, lambda v: v[-1].startswith(f' {m} '), f'mode {m}')


def shows(lines, payload):
    return any(payload in line for line in lines[1:23])


@contextlib.contextmanager
def editor(root, which):
    home = root / which
    home.mkdir()
    for d in ('state', 'config', 'cache', 'tmp'):
        (home/d).mkdir()
    env = dict(PATH='/usr/bin:/bin', SHELL='/bin/sh', HOME=str(home), TMPDIR=str(home/'tmp'),
               XDG_CONFIG_HOME=str(home/'config'), XDG_CACHE_HOME=str(home/'cache'),
               XDG_STATE_HOME=str(root/'reader'/'state'), YEW_RUNTIME_DIR=str(repo/'runtime'),
               LANG='C.UTF-8', TERM='xterm-256color', YEW_LOG_LEVEL='debug',
               YEW_LOG=str(home/'yew.log'), YEW_CLIPBOARD='none', YEW_OSC52='off', ROW_SUFFIX='txt')
    binary = exe
    if root.name == 'suspended' and which == 'reader':
        binary = HERE/'jobcontrol.py'
        env.update(JOURNAL_JOB_CONTROL=str(root), JOURNAL_EDITOR=str(exe))
    if root.name in ('unsupported', 'lock-io', 'held-worker') and which == 'reader':
        env.update(LD_PRELOAD=os.environ['JOURNAL_TEST_SHIM'])
        if root.name == 'held-worker':
            env.update(YEW_AUTOSAVE_GATE_HELD=str(root/'held'), YEW_AUTOSAVE_GATE_RELEASE=str(root/'release'))
        else:
            env.update(JOURNAL_LOCK_FAULT=str(root/'fault'))
            if root.name == 'lock-io': env.update(JOURNAL_LOCK_IO='1')
    with (home/'pty.raw').open('wb') as log:
        s = Session(str(binary), str(root/'work'), env, log)
        print(f'PID {label} {root.name} {which} {s.pid}', flush=True)
        try:
            if which == 'reopen':
                wait(s, lambda v: 'recover unsaved' in v[-1] and '[r]ecover' in v[-1], 'recovery prompt')
            else:
                wait(s, lambda v: v[-1].startswith(' L ') and shows(v, 'alpha!'), 'opening alpha')
            yield s
        finally:
            (home/'screen.txt').write_text('\n'.join(screen(s)) + '\n')
            if s.status is not None and os.waitstatus_to_exitcode(s.status) == -signal.SIGKILL and root.name == 'crash':
                os.close(s.fd)
            else:
                gone = s.quit()
                assert gone and s.status == 0, ('quit', which, gone, s.status)


def save(s, path, ch):
    s.send(b'i' + ch)
    wait(s, lambda v: shows(v, ch.decode() + 'alpha!'), 'text ready for save')
    assert s.ex('w'), 'cannot issue :w'
    wait(s, lambda v: path.read_bytes() == ch + ORIGINAL and v[-1].startswith(' L '), 'saved bytes')


def trial(name):
    root = base/name
    work = root/'work'
    work.mkdir(parents=True)
    f = work/'fixture.txt'
    if name in ('commit', 'checkout'):
        git(work, 'init', '-q')
        if name == 'checkout':
            f.write_bytes(OUTSIDE)
            git(work, 'add', '--', f.name)
            git(work, 'commit', '-qm', 'Record the replacement')
    f.write_bytes(ORIGINAL)
    if name in ('commit', 'checkout'):
        git(work, 'add', '--', f.name)
        if name == 'checkout':
            git(work, 'commit', '-qm', 'Record the loaded file')
    if name == 'crash':
        with editor(root, 'reader') as s:
            s.send(b'iQ')
            wait(s, lambda v: shows(v, 'Qalpha!'), 'accepted byte')
            stream, = (root/'reader/state/yew/journal').glob('*.yewj')
            saved = stream.read_bytes()
            assert saved.startswith(b'YEWJ') and len(saved) > 60
            assert s.alive()
            pid = s.pid
            (root/'child.pid').write_text(str(pid))
            os.kill(pid, signal.SIGKILL)
            # Read meanwhile: on macOS a process with unread terminal output does not end.
            end = time.monotonic() + 10
            child = 0
            while child == 0 and time.monotonic() < end:
                s.pump(.05)
                child, s.status = os.waitpid(pid, os.WNOHANG)
            assert child == pid and os.waitstatus_to_exitcode(s.status) == -signal.SIGKILL
        with editor(root, 'reopen') as s:
            s.send(b'iX')
            v = screen(s)
            assert '[r]ecover' in v[-1] and not shows(v, 'Xalpha!') and stream.read_bytes() == saved
            s.send(b'r')
            wait(s, lambda v: shows(v, 'Qalpha!') and '[r]ecover' not in v[-1], 'recovered exact text')
            assert s.ex('w')
            wait(s, lambda v: f.read_bytes() == b'Q' + ORIGINAL, 'save after crash')
        assert f.read_bytes() == b'Q' + ORIGINAL
        return
    if name == 'retry':
        with editor(root, 'reader') as s:
            folder = root/'reader/state/yew/journal'
            folder.parent.mkdir(parents=True, exist_ok=True)
            if folder.exists():
                folder.rmdir()
            folder.write_bytes(b'blocker')
            s.send(b'iX')
            v = wait(s, lambda v: 'crash journal failed' in v[-1], 'open failure')
            assert shows(v, 'alpha!') and not shows(v, 'Xalpha!')
            if fixed:
                assert 'I/O' in v[-1] and 'journal-retry' in v[-1], v[-1]
            s.send(b'\x1b')
            mode(s, 'L')
            assert 'crash journal failed' not in screen(s)[-1]
            folder.unlink()
            assert s.ex('journal-retry')
            if fixed:
                mode(s, 'L')
                s.send(b'iY')
                wait(s, lambda v: shows(v, 'Yalpha!'), 'editing resumed')
                assert s.ex('w') and f.read_bytes() == b'Y' + ORIGINAL
            else:
                assert f.read_bytes() == ORIGINAL
                s.send(b'\x1b')
                mode(s, 'L')
                s.send(b'iY')
                wait(s, lambda v: 'crash journal failed' in v[-1], 'still blocked')
        return
    with editor(root, 'reader') as s:
        if name == 'after-save':
            save(s, f, b'P')
        old = f.read_bytes()
        before = stamp(f)
        if name == 'dirty':
            s.send(b'iKEEP: ')
            s.send(b'\x1b')
            wait(s, lambda v: shows(v, 'KEEP: alpha!') and v[-1].startswith(' L '), 'dirty file')
        elif name != 'idle-clean':
            s.send(b'i')
            mode(s, 'I')
        expect = OUTSIDE
        if name == 'shared-owner':
            with editor(root, 'writer') as w:
                w.send(b'iQ')
                wait(w, lambda v: shows(v, 'Qalpha!'), 'first live edit')
                folder = root/'reader'/'state'/'yew'/'journal'
                journal, = folder.glob('*.yewj')
                prior = journal.read_bytes()
                assert prior.startswith(b'YEWJ') and len(prior) > 60
                s.send(b'X')
                v = wait(s, lambda v: shows(v, 'Xalpha!') or 'another yew has this file open' in v[-1], 'second editor decision')
                current = journal.read_bytes()
                print('SHARED', label, len(prior), len(current), repr(v[1]), repr(v[-1]), flush=True)
                assert list(folder.glob('*.yewj')) == [journal]
                if fixed:
                    assert current == prior and '[r]ead-only' in v[-1] and '[e]dit' in v[-1]
                    assert f'({w.pid})' in v[-1] and 'recovery' in v[-1]
                    assert not shows(v, 'Xalpha!') and not shows(v, 'Qalpha!')
                    s.send(b'eY')
                    wait(s, lambda v: shows(v, 'Yalpha!'), 'editing without recovery')
                    assert journal.read_bytes() == prior
                else:
                    assert shows(v, 'Xalpha!') and not shows(v, 'Qalpha!')
                    assert current.startswith(prior) and len(current) == len(prior) + 22
            expect = old
        elif name == 'other-editor':
            with editor(root, 'writer') as w:
                save(w, f, b'B')
            expect = b'B' + ORIGINAL
        elif name == 'checkout':
            git(work, 'checkout', '-q', 'HEAD^', '--', f.name)
        elif name == 'commit':
            git(work, 'commit', '-qm', 'Commit already staged bytes')
            expect = old
        else:
            tmp = work/'replacement'
            tmp.write_bytes(OUTSIDE)
            tmp.replace(f)
        after = stamp(f)
        print('DISK', label, name, before, after, f.read_bytes(), flush=True)
        assert f.read_bytes() == expect
        if name == 'shared-owner':
            assert after == before
        elif name == 'commit':
            assert after == before
            s.send(b'X')
            wait(s, lambda v: shows(v, 'Xalpha!'), 'plain commit permits editing')
        elif name == 'dirty':
            v = wait(s, lambda v: 'file changed on disk' in v[-1] and ':reload!' in v[-1], 'dirty warning')
            assert shows(v, 'KEEP: alpha!') and not shows(v, 'bravo!')
        elif name == 'idle-clean':
            v = wait(s, lambda v: shows(v, 'bravo!') and 'reloaded from disk' in v[-1], 'idle reload')
            assert not shows(v, 'alpha!')
        else:
            assert before != after and old != expect
            if name in ('rename', 'after-save'):
                assert before[1] != after[1]
            mode(s, 'I')
            s.send(b'X')
            needle = 'file changed on disk' if fixed else 'crash journal failed'
            v = wait(s, lambda v: needle in v[-1], 'first edit decision')
            assert shows(v, old.decode().strip()) and not shows(v, 'X' + old.decode().strip())
            assert not any((root/'reader'/'state'/'yew'/'journal').glob('*.yewj'))
            print('FIRST', label, name, repr(v[1]), repr(v[-1]), flush=True)
            (root/'first.txt').write_text('\n'.join(v) + '\n')
            if fixed:
                assert '[k]eep' in v[-1] and '[r]eload' in v[-1] and 'journal' not in v[-1]
                if name == 'reload-again':
                    s.send(b'\x1b')
                    s.send(b'\x1b')
                    mode(s, 'L')
                    assert s.ex('reload')
                    wait(s, lambda v: shows(v, 'bravo!'), 'explicit reload')
                    s.send(b'iY')
                elif name == 'rename':
                    s.send(b'kY')
                else:
                    s.send(b'rY')
                wanted = old if name == 'rename' else expect
                # A prior save can leave the cursor one cell to the right.
                v = wait(s, lambda v: shows(v, 'Y' + wanted.decode().strip()) or
                         (name == 'after-save' and shows(v, 'bYravo!')), 'new edit after decision')
                assert 'journal failed' not in v[-1]
                journal, = (root/'reader/state/yew/journal').glob('*.yewj')
                assert journal.read_bytes().startswith(b'YEWJ')
                if name == 'rename':
                    assert s.ex('w')
                    wait(s, lambda v: any('file changed on disk' in x and 'verwrite' in x for x in v), 'overwrite guard')
                    s.send(b'\x1b')
            else:
                s.send(b'\x1b')
                mode(s, 'L')
                print('ESCAPE', label, name, repr(screen(s)[-1]), flush=True)
                if name == 'reload-again':
                    assert s.ex('reload')
                    wait(s, lambda v: shows(v, 'bravo!'), 'reload while blocked')
                s.send(b'iY')
                v = wait(s, lambda v: v[-1].startswith(' I ') and 'crash journal failed' in v[-1], 'second refusal')
            print('SECOND', label, name, repr(v[1]), repr(v[-1]), flush=True)
        assert f.read_bytes() == expect
    assert f.read_bytes() == expect
    log = root/'reader'/'yew.log'
    journal = [line for line in log.read_text(errors='replace').splitlines() if 'journal' in line.lower() and 'error:' in line.lower()] if log.exists() else []
    print('JOURNAL_ERRORS', label, name, len(journal), journal[:3], flush=True)
    if fixed and name == 'shared-owner':
        assert any('another yew has this file open' in x and str(f) in x for x in journal)
    else:
        assert not journal


if __name__ != '__main__':
    rows = ()
failures = []
for row in rows:
    try:
        trial(row)
    except Exception:
        traceback.print_exc()
        failures.append(row)
        print('FAIL', label, row, flush=True)
    else:
        print('PASS', label, row, flush=True)
if __name__ == '__main__':
    print('TOTAL', label, len(rows), 'FAILED', len(failures), *failures)
    sys.exit(int(bool(failures)))
