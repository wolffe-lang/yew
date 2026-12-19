#!/usr/bin/env python3
"""A scratch keystroke must paint while the workspace autosave fsync is held."""
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import runpy
import select
import signal
import struct
import sys
import termios
import time

repo = Path(__file__).resolve().parents[2]
VT = runpy.run_path(str(repo/'tests/selection/terminal.py'))['VT']


def scratch_active(vt):
    rows = vt.rows()
    return 'untitled' in rows[0] and '[no name]' in rows[23]


def screen_selftest(path):
    data = Path(path).read_bytes()
    first = data.index(b'\x1b[?25h') + len(b'\x1b[?25h')
    before, after = VT(), VT()
    before.feed(data[:first])
    after.feed(data)
    assert not scratch_active(before) and scratch_active(after), (before.rows(), after.rows())
    assert 'untitled' not in after.rows()[23], 'fixture no longer distinguishes the two labels'
    print('PASS workspace-scratch-frame-from-recorded-terminal', flush=True)


if sys.argv[1:2] == ['--screen-selftest']:
    screen_selftest(sys.argv[2])
    sys.exit(0)
binary, shim, root = [Path(value).resolve() for value in sys.argv[1:]]
root.mkdir(parents=True, exist_ok=False)
for name in ('home','tmp','work'):
    (root/name).mkdir()
source = root/'work'/'source.txt'
seed = b'saved fixture\n'
source.write_bytes(seed)
held, release = root/'held', root/'release'
state = root/'home'/'state'
mark = b'workspaceAutosaveInput'


class Editor:
    def __init__(self, label=''):
        self.artifacts = root/label
        self.artifacts.mkdir(exist_ok=True)
        self.raw = bytearray()
        self.inputs = bytearray()
        self.vt, self.eof, self.status = VT(), False, None
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
            os.chdir(root/'work')
            env = dict(PATH='/usr/bin:/bin', HOME=str(root/'home'), TMPDIR=str(root/'tmp'),
                       XDG_STATE_HOME=str(state), XDG_CONFIG_HOME=str(root/'home/config'),
                       XDG_CACHE_HOME=str(root/'home/cache'), TERM='xterm-256color', LANG='C.UTF-8',
                       SHELL='/bin/sh', YEW_LOG=str(root/'yew.log'), YEW_RUNTIME_DIR=str(repo/'runtime'),
                       YEW_CLIPBOARD='none', YEW_OSC52='off', LD_PRELOAD=str(shim),
                       YEW_AUTOSAVE_GATE_HELD=str(held), YEW_AUTOSAVE_GATE_RELEASE=str(release),
                       YEW_AUTOSAVE_GATE_EVENTS=str(root/'sync-events'),
                       YEW_AUTOSAVE_GATE_ENOSPC=str(root/'enospc'))
            os.execve(str(binary), [str(binary), '--no-workspace-config', str(source)], env)

    def send(self, keys):
        assert not self.eof and os.write(self.fd, keys) == len(keys)
        self.inputs.extend(keys)

    def read(self, millis):
        if self.eof or not select.select([self.fd], [], [], millis/1000)[0]:
            return
        try:
            data = os.read(self.fd, 65536)
        except OSError as error:
            if error.errno != errno.EIO:
                raise
            data = b''
        if not data:
            self.eof = True
            return
        self.raw.extend(data)
        vt = VT()
        try:
            vt.feed(bytes(self.raw))
        except (ValueError,IndexError):
            return  # A later read can finish the terminal sequence.
        self.vt = vt

    def wait(self, predicate, seconds=3):
        end = time.monotonic()+seconds
        while not predicate() and not self.eof and time.monotonic() < end:
            self.read(20)
        return bool(predicate())

    def mode(self, m):
        return self.vt.rows()[23].startswith(f' {m} ')

    def visible(self):
        return any(mark.decode() in row for row in self.vt.rows()[1:23])

    def close(self):
        try:
            if not self.eof:
                if not self.mode('L'):
                    self.send(b'\x1b')
                if self.wait(lambda: self.mode('L'), 1):
                    self.send(b':')
                    if self.wait(lambda: self.vt.rows()[23].startswith(':'), 1):
                        self.send(b'q!\r')
            end = time.monotonic()+5
            while time.monotonic() < end:
                pid, status = os.waitpid(self.pid, os.WNOHANG)
                if pid:
                    self.status = status
                    return os.waitstatus_to_exitcode(status)
                self.read(20)
                if self.eof:
                    time.sleep(.02)
            os.kill(self.pid, signal.SIGKILL)
            _,self.status = os.waitpid(self.pid, 0)
            return os.waitstatus_to_exitcode(self.status)
        finally:
            os.close(self.fd)
            (self.artifacts/'terminal.raw').write_bytes(self.raw)
            (self.artifacts/'input.raw').write_bytes(self.inputs)


def run():
    s = Editor()
    result = False
    try:
        assert s.wait(lambda: s.mode('L') and 'saved fixture' in s.vt.rows()[1]), 'source startup missing'
        s.send(b'tt')
        assert s.wait(lambda: s.mode('L') and scratch_active(s.vt)), 'new scratch tab missing'
        s.send(b'i')
        assert s.wait(lambda: s.mode('I')), 'scratch Insert not armed'
        assert s.wait(lambda: held.is_file() and held.stat().st_size > 0, 5), 'state temp sync was never held'
        writer, path = held.read_text().strip().split(' ',1)
        assert path.startswith(str(state)+'/yew/workspaces/') and Path(path).name.startswith('.yew-state.fl-')
        assert not release.exists() and not s.visible()
        print(f'PASS workspace-temp-sync-held writer={writer}', flush=True)
        s.send(mark)
        result = s.wait(s.visible, 1.2)
        screen = '\n'.join(s.vt.rows())
        (root/'while-held.txt').write_text(screen+'\n')
        assert not release.exists(), 'sync released before the observation'
        release.touch()
        assert s.wait(s.visible, 4), 'input not drawn even after release'
        print('PASS workspace-input-visible-after-release', flush=True)
        assert source.read_bytes() == seed, 'test modified the named file'
        (root/'observation.json').write_text(json.dumps(dict(writer=int(writer), temp=path,
            painted_before_release=result), indent=2)+'\n')
    finally:
        release.touch()
        exit_code = s.close()
    assert exit_code == 0 and b'\x1b[?1049l' in s.raw, 'editor did not quit and restore the terminal'
    print('PASS workspace-fixture-terminal-restored', flush=True)
    print(('PASS' if result else 'FAIL')+' workspace-autosave-input-while-sync-held', flush=True)
    return 0 if result else 1


if __name__ == '__main__':
    try:
        sys.exit(run())
    except (AssertionError, OSError, ValueError) as error:
        print('ERROR workspace-autosave-input-while-sync-held '+str(error), flush=True)
        sys.exit(2)
