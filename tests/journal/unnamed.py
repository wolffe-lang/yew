"""PTY predictions for unnamed crash recovery, to be run against the unchanged editor first.

A rendered edit survives PTY close, HUP, TERM and KILL. Only its workspace
and one owner can recover it. Save and deliberate retirement remove it; a
failed save must not. Escape defers one, Ctrl-C defers the rest. A refused
journal write must not refuse text, and a later undo boundary catches up
when storage becomes available. An unedited or emptied document leaves no
journal. The named forced-quit and refusal controls must stay green.

Plants: suppress journaling, retain after Save As, skip the owner check,
refuse text on failure, take the wrong forced-quit action, retain after empty.
"""

import argparse
import contextlib
import fcntl
import os
from pathlib import Path
import pty
import resource
import runpy
import signal
import struct
import sys
import termios
import time
import traceback


PAYLOAD = b'words not on disk'
PROMPT = 'recover unsaved text'
WARNING = 'this text is not being kept for recovery:'
WAIT = 5


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('editor', type=Path)
    parser.add_argument('work', type=Path, help='new scratch directory')
    parser.add_argument('--case', choices=tuple(ROWS), action='append')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    global BASE_SESSION, SESSION_ERROR, VT
    helpers = runpy.run_path(str(root / 'tools/editing-row'))
    BASE_SESSION, SESSION_ERROR = helpers['Session'], helpers['SessionError']
    VT = runpy.run_path(str(root / 'tests/selection/terminal.py'))['VT']
    args.work.mkdir()
    fails = 0
    for name in args.case or ROWS:
        try:
            ROWS[name](Fixture(args.editor.resolve(), args.work.resolve() / name))
        except (AssertionError, OSError, RuntimeError, SESSION_ERROR):
            fails += 1
            print(f'FAIL {name}', flush=True)
            traceback.print_exc()
        else:
            print(f'PASS {name}', flush=True)
    return int(fails != 0)


class Fixture:
    def __init__(self, editor, root):
        self.editor, self.root = editor, root
        self.work = root / 'workspace'
        self.work.mkdir(parents=True)
        self.state = root / 'state'
        self.journal = self.state / 'yew/journal'
        self.count = 0

    @contextlib.contextmanager
    def open(self, *argv, work=None, size_limit=None):
        self.count += 1
        home = self.root / f'editor-{self.count}'
        home.mkdir()
        (home / 'tmp').mkdir()
        env = dict(PATH='/usr/bin:/bin', SHELL='/bin/sh', HOME=str(home),
                   XDG_STATE_HOME=str(self.state), TMPDIR=str(home / 'tmp'),
                   LANG='C.UTF-8', TERM='xterm-256color', YEW_LOG=str(home / 'log'),
                   YEW_CLIPBOARD='none', YEW_OSC52='off')
        with (home / 'pty.raw').open('wb') as log:
            s = BASE_SESSION.__new__(BASE_SESSION)
            s.raw, s.log, s.status = bytearray(), log, None
            pid, fd = pty.fork()
            if pid == 0:
                try:
                    if size_limit is not None:
                        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
                        resource.setrlimit(resource.RLIMIT_FSIZE, (size_limit, resource.RLIM_INFINITY))
                    os.chdir(work or self.work)
                    os.execve(self.editor, [str(self.editor), *argv], env)
                except BaseException as e:
                    os.write(2, f'fixture startup: {e}\n'.encode())
                    os._exit(125)
            s.pid, s.fd = pid, fd
            print(f'PID {self.root.name} {self.count} {pid}', flush=True)
            try:
                fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
                yield s
            finally:
                (home / 'screen').write_text('\n'.join(screen(s)) + '\n')
                if s.alive():
                    os.kill(s.pid, signal.SIGKILL)
                    await_exit(s)
                close_terminal(s)

    def journals(self):
        return sorted(self.journal.glob('unnamed-*.yewj'))

    def one(self):
        paths = self.journals()
        assert len(paths) == 1, f'expected one unnamed journal, found {paths}'
        return paths[0]


def screen(s):
    vt = VT()
    try:
        vt.feed(s.raw)
    except (IndexError, ValueError):
        return [''] * 24
    return vt.rows()


def expect(s, predicate, what):
    deadline = time.monotonic() + WAIT
    while s.alive() and time.monotonic() < deadline:
        rows = screen(s)
        if predicate(rows):
            return rows
        s.pump(0.04)
    raise AssertionError(f'expected {what}; screen={screen(s)!r}; wait status={s.status}')


def shows(rows, payload):
    return any(payload.decode('ascii') in row for row in rows[1:23])


def ready(s):
    expect(s, lambda rows: rows[-1].startswith(' L ') and PROMPT not in rows[-1].lower(), 'ordinary Line mode')


def ask(s):
    expect(s, lambda rows: PROMPT in rows[-1].lower() and '[r]ecover' in rows[-1].lower(), 'unnamed recovery prompt')


def type_text(s, payload):
    ready(s)
    s.send(b'i' + payload)
    expect(s, lambda rows: shows(rows, payload), 'accepted text')


def close_terminal(s):
    if s.fd != -1:
        os.close(s.fd)
        s.fd = -1


def await_exit(s):
    deadline = time.monotonic() + WAIT
    while s.alive() and time.monotonic() < deadline:
        if s.fd == -1:
            time.sleep(0.02)
        else:
            s.pump(0.04)
    assert not s.alive(), f'editor {s.pid} did not exit'
    return os.waitstatus_to_exitcode(s.status)


def end_editor(s, how):
    if how is None:
        close_terminal(s)
    else:
        os.kill(s.pid, how)
    code = await_exit(s)
    if how == signal.SIGKILL:
        assert code == -signal.SIGKILL, code


def ex(s, command):
    assert s.ex(command), f'could not submit :{command}'


def save_and_check(s, dest, data):
    ex(s, f'w {dest.name}')
    expect(s, lambda rows: dest.is_file() and dest.read_bytes() == data, f'committed exact bytes to {dest.name}')


def crash_with(f, payload=PAYLOAD, how=signal.SIGKILL):
    with f.open() as s:
        type_text(s, payload)
        end_editor(s, how)


def crash_row(f, how):
    crash_with(f, how=how)
    with f.open() as s:
        ask(s)
        s.send(b'r')
        expect(s, lambda rows: shows(rows, PAYLOAD), 'recovered exact text')
        save_and_check(s, f.work / 'recovered.txt', PAYLOAD)


def second_crash(f):
    crash_with(f)
    with f.open() as s:
        ask(s)
        s.send(b'r')
        expect(s, lambda rows: shows(rows, PAYLOAD), 'recovered exact text')
        end_editor(s, signal.SIGKILL)
    with f.open() as s:
        ask(s)
        s.send(b'r')
        save_and_check(s, f.work / 'recovered-again.txt', PAYLOAD)


def save_cleanup(f):
    with f.open() as s:
        type_text(s, PAYLOAD)
        stream = f.one()
        save_and_check(s, f.work / 'saved.txt', PAYLOAD)
        assert not stream.exists(), 'Save As left its unnamed record'
        end_editor(s, signal.SIGKILL)
    with f.open() as s:
        ready(s)


def failed_save(f):
    (f.work / 'directory').mkdir()
    with f.open() as s:
        type_text(s, PAYLOAD)
        stream = f.one()
        before = stream.read_bytes()
        ex(s, 'w directory')
        expect(s, lambda rows: any('could not inspect directory' in row for row in rows[-2:]),
               'save refused without closing the command prompt')
        assert stream.read_bytes() == before, 'failed write changed the recovery record'
        end_editor(s, signal.SIGKILL)
    with f.open() as s:
        ask(s)
        s.send(b'r')
        save_and_check(s, f.work / 'saved.txt', PAYLOAD)


def defer_and_discard(f):
    crash_with(f)
    stream = f.one()
    record = stream.read_bytes()
    with f.open() as s:
        ask(s)
        s.send(b'\x1b')
        ready(s)
        assert stream.read_bytes() == record, 'Escape changed deferred data'
    with f.open() as s:
        ask(s)
        s.send(b'd')
        ready(s)
        assert not stream.exists(), 'discard left journal'
    with f.open() as s:
        ready(s)


def two_waiting(f):
    older, newer = b'older unmatched text', b'newer unmatched text'
    crash_with(f, older)
    old = f.one()
    with f.open() as s:
        ask(s)
        s.send(b'\x1b')
        type_text(s, newer)
        end_editor(s, signal.SIGKILL)
    new, = set(f.journals()) - {old}
    # Give volumes with coarse mtime a strict ordering without sleeping.
    os.utime(new, ns=(old.stat().st_mtime_ns + 2_000_000_000,) * 2)
    before = {p: p.read_bytes() for p in (old, new)}
    with f.open() as s:
        ask(s)
        s.send(b'\x03')
        ready(s)
        assert all(p.read_bytes() == b for p, b in before.items()), 'Ctrl-C changed pending data'
    with f.open() as s:
        ask(s)
        s.send(b'r')
        ask(s)
        s.send(b'\x1b')
        ready(s)
        save_and_check(s, f.work / 'newer.txt', newer)
    assert not new.exists() and old.exists(), 'newest record was not offered first'
    with f.open() as s:
        ask(s)
        s.send(b'r')
        save_and_check(s, f.work / 'older.txt', older)


def live_owner(f):
    with f.open() as a:
        type_text(a, PAYLOAD)
        f.one()
        with f.open() as b:
            ready(b)
            type_text(b, b'distinct other editor')
            assert len(f.journals()) == 2, 'two live editors must have distinct journals'
            end_editor(b, signal.SIGKILL)
        with f.open() as b:
            ask(b)
            with f.open() as c:
                ready(c)  # A owns its live text; B holds the orphan at the prompt.
            b.send(b'r')
            ready(b)
            save_and_check(b, f.work / 'other.txt', b'distinct other editor')
        expect(a, lambda rows: shows(rows, PAYLOAD), 'first editor retains its own text')


def workspace(f):
    crash_with(f)
    other = f.root / 'elsewhere'
    other.mkdir()
    with f.open(work=other) as s:
        ready(s)
    alias = f.root / 'alias'
    alias.symlink_to(f.work, target_is_directory=True)
    with f.open('--workspace', str(alias), work=other) as s:
        ask(s)
        s.send(b'r')
        expect(s, lambda rows: shows(rows, PAYLOAD), 'canonical workspace shares its recovery')


def restored_workspace(f):
    named = f.work / 'resident.txt'
    named.write_bytes(b'existing named document\n')
    with f.open(named.name) as s:
        ready(s)
        ex(s, 'tabnew')
        expect(s, lambda rows: named.name in rows[0] and 'untitled' in rows[0], 'named and untitled tabs')
        type_text(s, PAYLOAD)
        end_editor(s, signal.SIGTERM)
    state, = (f.state / 'yew/workspaces').glob('*/state.fl')
    tabs = state.read_text().split('  tabs: [', 1)[1].split('  active_tab:', 1)[0]
    assert 'path: nil' in tabs and named.name in tabs, tabs
    with f.open() as s:
        ask(s)
        assert named.name in screen(s)[0], 'startup dropped the restored named tab'
        s.send(b'r')
        expect(s, lambda rows: shows(rows, PAYLOAD) and named.name in rows[0],
               'recovered document in a separate tab beside the restored file')
        save_and_check(s, f.work / 'recovered.txt', PAYLOAD)
    assert named.read_bytes() == b'existing named document\n'


def torn_tail(f):
    crash_with(f)
    stream = f.one()
    with stream.open('ab') as fd:
        fd.write(b'\x01\x00\x00\x00')
    with f.open() as s:
        ask(s)
        s.send(b'r')
        save_and_check(s, f.work / 'prefix.txt', PAYLOAD)


def untouched(f):
    with f.open() as s:
        ready(s)
        s.send(b'i\x1b')
        ready(s)
        assert not list(f.journal.glob('unnamed-*')), 'mode changes created an unnamed journal or lock'
        end_editor(s, signal.SIGKILL)
    assert not f.journals(), 'unedited document left a journal'


def empty(f):
    with f.open() as s:
        type_text(s, PAYLOAD)
        f.one()
        s.send(b'\x7f' * len(PAYLOAD) + b'\x1b')
        expect(s, lambda rows: rows[-1].startswith(' L ') and not shows(rows, PAYLOAD), 'deleted all text')
        end_editor(s, signal.SIGKILL)
    assert not f.journals(), 'empty document left a journal after the undo boundary'
    with f.open() as s:
        ready(s)


def quit_discard(f):
    with f.open() as s:
        type_text(s, PAYLOAD)
        f.one()
        ex(s, 'q')
        expect(s, lambda rows: '[d]iscard' in rows[-1], 'dirty quit prompt')
        s.send(b'd')
        assert await_exit(s) == 0
    assert not f.journals(), 'explicit discard on quit left an unnamed journal'
    with f.open() as s:
        ready(s)


def quit_force(f):
    with f.open() as s:
        type_text(s, PAYLOAD)
        f.one()
        ex(s, 'q!')
        assert await_exit(s) == 0
    assert not f.journals(), 'forced quit left unnamed recovery data'
    with f.open() as s:
        ready(s)


def unavailable(f):
    # Block the journal directory even if CI is running as root, then
    # repair it while the editor is still running, before the boundary.
    f.journal.parent.mkdir(parents=True)
    f.journal.write_bytes(b'not a directory')
    with f.open() as s:
        type_text(s, PAYLOAD)
        expect(s, lambda rows: WARNING in rows[-1].lower(), 'journal storage warning')
        f.journal.unlink()
        s.send(b'\x1b')
        ready(s)
        f.one()
        end_editor(s, signal.SIGKILL)
    with f.open() as s:
        ask(s)
        s.send(b'r')
        save_and_check(s, f.work / 'caught-up.txt', PAYLOAD)


def cannot_grow(f):
    # A per-file EFBIG is a deterministic write failure, with no disk fill.
    extra = b'oversized extra edit'
    with f.open(size_limit=768) as s:
        type_text(s, PAYLOAD)
        f.one()
        # Earlier bytes are journaled; many one-byte appends exhaust the file.
        s.send(b'x' * 30 + extra)
        expect(s, lambda rows: shows(rows, extra), 'typing survives failed append')
        expect(s, lambda rows: WARNING in rows[-1].lower(), 'journal append warning')
        save_and_check(s, f.work / 'export.txt', PAYLOAD + b'x' * 30 + extra)


def named_force(f):
    (f.work / 'named.txt').write_bytes(b'base\n')
    with f.open('named.txt') as s:
        type_text(s, PAYLOAD)
        ex(s, 'q!')
        assert await_exit(s) == 0
    assert (f.work / 'named.txt').read_bytes() == b'base\n'
    with f.open('named.txt') as s:
        expect(s, lambda rows: 'recover unsaved changes' in rows[-1].lower(), 'existing named-file forced-quit recovery')
        s.send(b'r')
        expect(s, lambda rows: shows(rows, PAYLOAD), 'named text remains recoverable')


def named_refusal(f):
    f.journal.parent.mkdir(parents=True)
    f.journal.write_bytes(b'not a directory')
    (f.work / 'named.txt').write_bytes(b'base\n')
    with f.open('named.txt') as s:
        ready(s)
        s.send(b'i' + PAYLOAD)
        rows = expect(s, lambda rows: 'journal' in rows[-1].lower(), 'existing named-file journal refusal')
        assert not shows(rows, PAYLOAD), 'named file unexpectedly accepted unprotected text'


ROWS = {
    'terminal-closed': lambda f: crash_row(f, None),
    'sighup': lambda f: crash_row(f, signal.SIGHUP),
    'sigterm': lambda f: crash_row(f, signal.SIGTERM),
    'sigkill': lambda f: crash_row(f, signal.SIGKILL),
    'second-crash': second_crash,
    'save-cleanup': save_cleanup,
    'failed-save': failed_save,
    'defer-and-discard': defer_and_discard,
    'two-waiting': two_waiting,
    'live-owner': live_owner,
    'workspace': workspace,
    'restored-workspace': restored_workspace,
    'torn-tail': torn_tail,
    'untouched': untouched,
    'empty': empty,
    'quit-discard': quit_discard,
    'quit-force': quit_force,
    'unavailable': unavailable,
    'cannot-grow': cannot_grow,
    'named-force': named_force,
    'named-refusal': named_refusal,
}


if __name__ == '__main__':
    sys.exit(main())
