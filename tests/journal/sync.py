#!/usr/bin/env python3
"""Real-terminal witnesses for `journal.sync` (yew#261), Linux only.

    sync.py run REPO EDITOR SHIM OUT LABEL SCENARIO...
    sync.py compare BASE_OUT HEAD_OUT
    sync.py selftest REPO SHIM WORK

`run` starts EDITOR in a 24x80 terminal per scenario, with SHIM (built from
tests/journal/sync_gate.c) preloaded: it logs every crash journal fsync by
role (the editor, or the workspace helper) and can hold or fail them. Each
scenario prints `JSYNC LABEL SCENARIO ok` or `JSYNC LABEL SCENARIO FAIL why`
and keeps its terminal, log and events under OUT/SCENARIO/. Scenarios:

  sequence-absent, sequence-inline, sequence-background
      one scripted session (first key, 20 keys, Enter, 5 keys, Escape,
      undo, redo, :w) with no option, `inline` or `background`; the journal
      fsyncs of each step by role and kind, and the journal's records
      before :w, go to OUT/SCENARIO/sequence.json. inline (and absent):
      the issue's 1 at the first key, 2 at Enter, 1 at Escape. background:
      the editor syncs the journal only to create it, every boundary's
      sync is the helper's, never two at once.
  held-inline, held-background   every journal fsync held for 2 s from
      just before Enter: inline, Enter's frame only after the hold;
      background, Enter and each of 10 keys drawn in under 100 ms.
  cap          the helper's and the editor's journal syncs held: of 40
      characters typed (a motion after the tenth), 32 are applied, the
      rest refused with the notice and one log line; after the hold
      ends, the next key is applied.
  kill9-inline, kill9-background  16 unsynced edits (background: the
      helper held), the editor killed with SIGKILL, a new editor recovers
      all 16.
  failure      the helper's journal sync fails: one log line, the next
      edit refused, the text kept, :journal-retry then lets edits in.
  no-helper    no workspace state (a file where its directory would go), so no
      helper, with `background`: one log line, boundaries synced by the
      editor, no refusal.
  switch-inline  `background`, 5 unsynced records, the helper held:
      `:set journal.sync inline` makes exactly one editor journal sync.
  quit-descriptors  between requests and after :q!, the helper holds no
      journal descriptor, and the journal's owner lock is free.

`compare` prints `P1 absent equal|DIFFERENT` (base absent against head
absent) and `P1 inline equal|DIFFERENT` (base absent against head inline):
the per-step journal fsyncs and the journal's records; a missing sequence is
MISSING. `selftest` checks the gate, the terminal, the wait past the
editor's lone-Escape deadline, the parsers and both verdict paths on
stand-ins, with planted failures that each must report. A FAIL raised as
HarnessError is the driver's, not the scenario's.
"""
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import runpy
import select
import shutil
import signal
import struct
import subprocess
import sys
import termios
import time
import traceback

NOTICE = 'crash journal waiting for disk: edit not applied'
STALL = 'crash journal waiting for disk'
STAYS = 'crash journal syncs stay on the input thread'
FAILED = 'cannot sync crash journal'
ORIGINAL = b'alpha!\n'


def safe_split(buf):
    """The longest prefix of `buf` that ends outside an escape sequence and a
    UTF-8 character; the rest waits for the next read."""
    cut = len(buf)
    esc = buf.rfind(b'\x1b')
    if esc >= 0:
        rest = buf[esc + 1:]
        complete = False
        if not rest:
            complete = False
        elif rest[:1] == b'[':
            complete = any(0x40 <= c <= 0x7e for c in rest[1:])
        elif rest[:1] in (b']', b'P'):
            complete = b'\x07' in rest or b'\x1b\\' in buf[esc + 1:]
        elif rest[:1] in (b'(', b')'):
            complete = len(rest) >= 2
        else:
            complete = True
        if not complete:
            cut = esc
    # A UTF-8 lead byte without all its continuation bytes.
    i = cut - 1
    back = 0
    while i >= 0 and back < 4 and 0x80 <= buf[i] < 0xc0:
        i -= 1
        back += 1
    if i >= 0 and buf[i] >= 0xc0:
        need = 2 if buf[i] < 0xe0 else 3 if buf[i] < 0xf0 else 4
        if cut - i < need:
            cut = i
    return cut


class Screen:
    def __init__(self, vt_class):
        self.VT = vt_class
        self.vt = vt_class()
        self.pending = b''
        self.raw = bytearray()

    def feed(self, data):
        self.raw.extend(data)
        buf = self.pending + data
        cut = safe_split(buf)
        self.pending = buf[cut:]
        try:
            self.vt.feed(buf[:cut])
        except (ValueError, IndexError):
            # Start again from everything read, as the recorded stream is.
            vt = self.VT()
            try:
                vt.feed(bytes(self.raw[:len(self.raw) - len(self.pending)]))
                self.vt = vt
            except (ValueError, IndexError):
                pass

    def rows(self):
        return self.vt.rows()


class HarnessError(AssertionError):
    """The driver could not do what a scenario asked: never the scenario's own verdict."""


class Editor:
    # The editor reads Escape and a key within its lone-Escape deadline
    # (ESC_TIMEOUT_MS, 25 ms, src/term/input.lu) as one Alt key, so `ex` waits
    # this long after Escape before `:`.
    esc_gap = 0.1

    def __init__(self, ctx, root, args, extra=None, name='editor'):
        self.root = root
        self.dir = root / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.screen = Screen(ctx.VT)
        self.inputs = bytearray()
        self.eof = False
        self.status = None
        env = ctx.env(root)
        env.update(extra or {})
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            try:
                fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
                os.chdir(root / 'work')
                os.execve(ctx.exe, [ctx.exe] + args + ['fixture.txt'], env)
            finally:
                os._exit(127)
        print('PID %s %s %s %d' % (ctx.label, root.name, name, self.pid), flush=True)

    def read(self, millis):
        if self.eof or not select.select([self.fd], [], [], millis / 1000)[0]:
            return False
        try:
            data = os.read(self.fd, 65536)
        except OSError as error:
            if error.errno != errno.EIO:
                raise
            data = b''
        if not data:
            self.eof = True
            return False
        self.screen.feed(data)
        return True

    def rows(self):
        return self.screen.rows()

    def doc(self):
        return [r[6:].rstrip() for r in self.rows()[1:22]]

    def footer(self):
        return self.rows()[23]

    def wait(self, predicate, seconds=3.0):
        end = time.monotonic() + seconds
        while not predicate() and not self.eof and time.monotonic() < end:
            self.read(10)
        return bool(predicate())

    def mode(self, m):
        return self.footer().startswith(' %s ' % m)

    def send(self, keys):
        assert not self.eof, 'editor gone before input'
        assert os.write(self.fd, keys) == len(keys)
        self.inputs.extend(keys)

    def settle(self, seconds):
        end = time.monotonic() + seconds
        while not self.eof and time.monotonic() < end:
            self.read(10)

    def escape(self):
        self.send(b'\x1b')
        # Already in L nothing redraws, so wait out the deadline before the next key.
        self.settle(self.esc_gap)
        return self.wait(lambda: self.mode('L'), 2)

    def ex(self, command, check=None):
        assert self.escape(), 'not in L before :%s' % command
        self.send(b':')
        if not self.wait(lambda: self.footer().startswith(':'), 2):
            raise HarnessError('no command line for :%s' % command)
        self.send(command.encode() + b'\r')
        if check is not None:
            assert self.wait(check, 3), 'after :%s footer=%r' % (command, self.footer())
        else:
            self.wait(lambda: not self.footer().startswith(':'), 2)

    def alive(self):
        if self.status is None:
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.status = status
        return self.status is None

    def kill9(self):
        os.kill(self.pid, signal.SIGKILL)
        _, self.status = os.waitpid(self.pid, 0)
        return os.waitstatus_to_exitcode(self.status)

    def close(self):
        try:
            if self.alive() and not self.eof:
                try:
                    self.ex('q!')
                except AssertionError:
                    pass
            end = time.monotonic() + 5
            while self.alive() and time.monotonic() < end:
                self.read(20)
            if self.alive():
                os.kill(self.pid, signal.SIGKILL)
                _, self.status = os.waitpid(self.pid, 0)
        finally:
            os.close(self.fd)
            (self.dir / 'terminal.raw').write_bytes(bytes(self.screen.raw))
            (self.dir / 'input.raw').write_bytes(bytes(self.inputs))
            (self.dir / 'screen.txt').write_text('\n'.join(self.rows()) + '\n')
        return os.waitstatus_to_exitcode(self.status) if self.status is not None else None


def events(root):
    """The gate's lines: (what, role, pid, kind, ns, target)."""
    path = root / 'events'
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        parts = line.split(' ', 5)
        if len(parts) != 6:
            raise ValueError('bad event line %r' % line)
        what, role, pid, kind, ns, target = parts
        out.append({'what': what, 'role': role, 'pid': int(pid), 'kind': kind, 'ns': int(ns),
                    'target': target})
    return out


def syncs(evs, role=None, kind=None):
    return [e for e in evs if e['what'] == 'begin' and (role is None or e['role'] == role)
            and (kind is None or e['kind'] == kind)]


def overlapping(evs):
    """Whether two journal fsyncs were ever in progress at once."""
    open_ = 0
    for e in sorted((e for e in evs if e['kind'] in ('journal', 'failed')), key=lambda e: e['ns']):
        if e['what'] == 'begin':
            open_ += 1
            if open_ > 1:
                return True
        elif e['what'] == 'end':
            open_ -= 1
    return False


def journal_records(data):
    """The record bytes after a v2 header: 60 bytes around the realpath."""
    if len(data) < 16 or data[:4] != b'YEWJ':
        raise ValueError('not a journal')
    plen = int.from_bytes(data[8:16], 'little')
    at = 60 + plen
    if at > len(data):
        raise ValueError('short header')
    out = []
    while at + 21 <= len(data):
        size = int.from_bytes(data[at + 9:at + 17], 'little')
        if at + 21 + size > len(data):
            raise ValueError('torn record')
        out.append(data[at:at + 21 + size].hex())
        at += 21 + size
    if at != len(data):
        raise ValueError('trailing bytes')
    return out


def log_count(root, level, sub):
    path = root / 'yew.log'
    if not path.exists():
        return 0
    tag = ' %s: ' % level
    return sum(1 for line in path.read_text(errors='replace').splitlines() if tag in line and sub in line)


def doc_text(ed):
    return '\n'.join(ed.doc())


class Ctx:
    def __init__(self, repo, exe, shim, out, label):
        self.repo, self.exe, self.shim, self.out, self.label = repo, str(exe), str(shim), out, label
        self.VT = runpy.run_path(str(repo / 'tests/selection/terminal.py'))['VT']

    def env(self, root):
        home = root / 'home'
        return dict(PATH='/usr/bin:/bin', SHELL='/bin/sh', HOME=str(home), TMPDIR=str(home / 'tmp'),
                    XDG_STATE_HOME=str(root / 'state'), XDG_CONFIG_HOME=str(home / 'config'),
                    XDG_CACHE_HOME=str(home / 'cache'), YEW_RUNTIME_DIR=str(self.repo / 'runtime'),
                    LANG='C.UTF-8', TERM='xterm-256color', YEW_LOG_LEVEL='debug',
                    YEW_LOG=str(root / 'yew.log'), YEW_CLIPBOARD='none', YEW_OSC52='off',
                    LD_PRELOAD=self.shim, YEW_JSYNC_EVENTS=str(root / 'events'),
                    YEW_JSYNC_ARM=str(root / 'arm'), YEW_JSYNC_HELD=str(root / 'held'),
                    YEW_JSYNC_RELEASE=str(root / 'release'), YEW_JSYNC_FAIL=str(root / 'fail'),
                    YEW_JSYNC_DURABLE=str(root / 'durable'))

    def fixture(self, name):
        root = self.out / name
        if root.exists():
            raise SystemExit('exists: %s' % root)
        for d in ('work', 'home/tmp', 'home/config', 'home/cache', 'state'):
            (root / d).mkdir(parents=True)
        (root / 'work/fixture.txt').write_bytes(ORIGINAL)
        return root


def started(ed):
    assert ed.wait(lambda: ed.mode('L') and 'alpha!' in doc_text(ed), 5), 'editor did not open the fixture'


def set_sync(ed, value):
    ed.ex('set journal.sync %s' % value)
    assert ed.mode('L'), 'not back in L after :set'


def journal_file(root):
    found = list((root / 'state/yew/journal').glob('*.yewj'))
    assert len(found) == 1, 'journals: %r' % found
    return found[0]


def helper_answered(root, before):
    """A helper journal sync ended after the first `before` events."""
    return any(e['what'] == 'end' and e['role'] == 'helper' for e in events(root)[before:])


# P1, P2: one scripted session; per step, the journal fsyncs by role and kind.
def sequence(ctx, variant):
    root = ctx.fixture('sequence-' + variant)
    ed = Editor(ctx, root, [])
    steps = []
    journal = []
    try:
        started(ed)
        if variant != 'absent':
            set_sync(ed, variant)
        mark = len(events(root))

        def step(name, keys, check, settle=0.25):
            nonlocal mark
            ed.send(keys)
            assert ed.wait(check, 5), 'step %s: footer=%r doc=%r' % (name, ed.footer(), ed.doc()[:3])
            ed.settle(settle)
            evs = events(root)
            steps.append({'step': name, 'syncs': ['%s %s' % (e['role'], e['kind']) for e in evs[mark:]
                                                  if e['what'] == 'begin']})
            mark = len(evs)

        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        step('first-key', b'a', lambda: ed.doc()[0] == 'aalpha!')
        step('20-keys', b'b' * 20, lambda: ed.doc()[0] == 'a' + 'b' * 20 + 'alpha!')
        step('enter', b'\r', lambda: ed.doc()[1] == 'alpha!')
        step('5-keys', b'c' * 5, lambda: ed.doc()[1] == 'cccccalpha!')
        step('escape', b'\x1b', lambda: ed.mode('L'))
        step('undo', b'u', lambda: ed.doc()[1] == 'alpha!')
        step('redo', b'\x12', lambda: ed.doc()[1] == 'cccccalpha!')
        journal = journal_records(journal_file(root).read_bytes())
        ed.send(b':')
        if not ed.wait(lambda: ed.footer().startswith(':'), 2):
            raise HarnessError('no command line for :w')
        step('write', b'w\r', lambda: (root / 'work/fixture.txt').read_bytes().startswith(b'a' + b'b' * 20)
             and not ed.footer().startswith(':'), settle=0.4)
    finally:
        code = ed.close()
    evs = events(root)
    record = {'variant': variant, 'steps': steps, 'records': journal, 'exit': code,
              'overlap': overlapping(evs),
              'helper_journal_syncs': len(syncs(evs, 'helper', 'journal'))}
    (root / 'sequence.json').write_text(json.dumps(record, indent=1) + '\n')
    assert code == 0, 'editor exit %r' % code
    by = {s['step']: s['syncs'] for s in steps}
    count = lambda name, what: by[name].count(what)
    if variant in ('absent', 'inline'):
        assert count('first-key', 'editor journal') == 1, by['first-key']
        assert count('enter', 'editor journal') == 2, by['enter']
        assert count('escape', 'editor journal') == 1, by['escape']
        assert record['helper_journal_syncs'] == 0, 'helper synced a journal with %s' % variant
    else:
        editor_journal = [s for s in steps for x in s['syncs'] if x == 'editor journal']
        assert count('first-key', 'editor journal') == 1, by['first-key']
        assert len(editor_journal) == 1, 'editor journal syncs outside setup: %r' % by
        assert record['helper_journal_syncs'] >= 1, 'no helper journal sync'
        assert not record['overlap'], 'two journal syncs at once'
    return 'records=%d steps=%s' % (len(journal), ','.join('%s:%d' % (s['step'], len(s['syncs'])) for s in steps))


def arm(root, role):
    (root / 'arm').write_text(role + '\n')


def release(root):
    (root / 'release').touch()


# P3: a held journal sync holds the input thread only with `inline`.
def held(ctx, variant):
    root = ctx.fixture('held-' + variant)
    ed = Editor(ctx, root, [])
    times = []
    try:
        started(ed)
        if variant == 'background':
            set_sync(ed, 'background')
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        ed.send(b'x')
        assert ed.wait(lambda: ed.doc()[0] == 'xalpha!', 3), 'first key not drawn'
        ed.settle(0.3)
        arm(root, 'any')
        t0 = time.monotonic()
        ed.send(b'\r')
        drawn = ed.wait(lambda: ed.doc()[1] == 'alpha!', 2.0)
        enter_ms = (time.monotonic() - t0) * 1000
        if variant == 'inline':
            assert not drawn, 'Enter drawn after %.0f ms with its sync held' % enter_ms
            assert (root / 'held').exists(), 'no sync was held'
            release(root)
            assert ed.wait(lambda: ed.doc()[1] == 'alpha!', 3), 'Enter never drawn'
            enter_ms = (time.monotonic() - t0) * 1000
            assert enter_ms >= 2000, 'Enter drawn after %.0f ms' % enter_ms
            return 'enter_ms=%.0f' % enter_ms
        assert drawn and enter_ms < 100, 'Enter drawn=%s after %.0f ms' % (drawn, enter_ms)
        assert ed.wait(lambda: (root / 'held').exists(), 1.5), 'the helper sync was never held'
        line = ''
        for ch in b'klmnopqrst':
            line += chr(ch)
            t1 = time.monotonic()
            ed.send(bytes([ch]))
            ok = ed.wait(lambda: ed.doc()[1] == line + 'alpha!', 1.0)
            times.append(round((time.monotonic() - t1) * 1000, 1))
            assert ok, 'key %r not drawn' % chr(ch)
        assert not (root / 'release').exists()
        held_by = (root / 'held').read_text().split()
        assert held_by[0] == 'helper', 'held: %r' % held_by
        assert max(times) < 100, 'key-to-frame ms while held: %r' % times
        return 'enter_ms=%.0f keys_ms=%s' % (enter_ms, times)
    finally:
        release(root)
        (root / 'times.json').write_text(json.dumps(times) + '\n')
        ed.close()


# P4: the cap, with every journal sync held after the first is answered.
def cap(ctx):
    root = ctx.fixture('cap')
    ed = Editor(ctx, root, [])
    try:
        started(ed)
        set_sync(ed, 'background')
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        before = len(events(root))
        ed.send(b'x')
        assert ed.wait(lambda: ed.doc()[0] == 'xalpha!', 3), 'first key not drawn'
        assert ed.escape(), 'no L after the first key'
        assert ed.wait(lambda: helper_answered(root, before), 3), 'first boundary never synced by the helper'
        ed.settle(0.2)
        arm(root, 'any')
        ed.send(b'a')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert for the run'
        applied = 0
        refused = 0
        for n in range(40):
            if n == 10:
                ed.send(b'\x1b[C')
                ed.settle(0.1)
            want = applied + 1
            ed.send(b'k')
            ok = ed.wait(lambda: ed.doc()[0].count('k') == want or NOTICE in ed.footer(), 1.0)
            if ed.doc()[0].count('k') == want:
                applied += 1
            elif ok:
                refused += 1
            else:
                break
        # Nothing refused may land later.
        ed.settle(0.5)
        late = ed.doc()[0].count('k') - applied
        stalls = log_count(root, 'warn', STALL)
        records = len(journal_records(journal_file(root).read_bytes()))
        detail = 'applied=%d refused=%d late=%d records=%d stalls=%d' % (applied, refused, late, records, stalls)
        assert applied == 32 and refused == 8 and late == 0 and records == 33 and stalls == 1, detail
        assert NOTICE in ed.footer(), 'footer %r' % ed.footer()
        mark = len(events(root))
        release(root)
        assert ed.wait(lambda: helper_answered(root, mark), 3), 'no answer after release'
        ed.settle(0.2)
        ed.send(b'k')
        assert ed.wait(lambda: ed.doc()[0].count('k') == 33, 2), 'next key refused after the answer'
        return detail
    finally:
        release(root)
        ed.close()


def pid_gone(pid, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not Path('/proc/%d' % pid).exists():
            return True
        try:
            if Path('/proc/%d/stat' % pid).read_text().split(') ', 1)[1].startswith('Z'):
                return True
        except (OSError, IndexError):
            return True
        time.sleep(0.02)
    return False


# P5: SIGKILL with 16 unsynced edits; a new editor recovers all of them.
def kill9(ctx, variant):
    root = ctx.fixture('kill9-' + variant)
    ed = Editor(ctx, root, [])
    try:
        started(ed)
        if variant == 'background':
            set_sync(ed, 'background')
            arm(root, 'helper')
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        for ch in b'abcdefghijklmnop':
            ed.send(bytes([ch]))
        assert ed.wait(lambda: ed.doc()[0] == 'abcdefghijklmnopalpha!', 3), 'typing not drawn'
        if variant == 'background':
            assert ed.wait(lambda: (root / 'held').exists(), 1.5), 'the helper sync was never held'
        code = ed.kill9()
        assert code == -signal.SIGKILL, code
    finally:
        release(root)
        ed.close()
    helpers = {e['pid'] for e in events(root) if e['role'] == 'helper'}
    for pid in helpers:
        assert pid_gone(pid, 5), 'helper %d outlived the editor' % pid
    again = Editor(ctx, root, [], name='reopen')
    try:
        assert again.wait(lambda: '[r]ecover' in again.footer(), 5), 'no recovery prompt: %r' % again.footer()
        again.send(b'r')
        ok = again.wait(lambda: again.doc()[0] == 'abcdefghijklmnopalpha!', 3)
        assert ok, 'recovered %r' % again.doc()[:2]
        return 'recovered=16'
    finally:
        again.close()


# P6: a failed helper sync fails the journal as an inline failure does.
def failure(ctx):
    root = ctx.fixture('failure')
    ed = Editor(ctx, root, [])
    try:
        started(ed)
        set_sync(ed, 'background')
        (root / 'fail').touch()
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        ed.send(b'x')
        assert ed.wait(lambda: ed.doc()[0] == 'xalpha!', 3), 'first key not drawn'
        ed.send(b'\x1b')
        assert ed.wait(lambda: log_count(root, 'error', FAILED) >= 1, 3), 'no failure logged'
        assert ed.wait(lambda: 'crash journal failed' in ed.footer(), 2), 'footer %r' % ed.footer()
        ed.send(b'i')
        ed.send(b'y')
        ed.settle(0.4)
        assert ed.doc()[0] == 'xalpha!', 'edit applied after the failure: %r' % ed.doc()[0]
        (root / 'fail').unlink()
        ed.ex('journal-retry', lambda: 'crash recovery ready' in ed.footer())
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert after retry'
        ed.send(b'z')
        assert ed.wait(lambda: 'z' in ed.doc()[0] and 'x' in ed.doc()[0], 3), 'edit refused after retry'
        failed = log_count(root, 'error', FAILED)
        assert failed == 1, 'failure lines %d' % failed
        return 'failed_lines=1'
    finally:
        ed.close()


# P7: no helper at all: one log line, the editor syncs. Not `--clean`: it loads only the panic
# keymap, which has no `i`. A file where the workspace state directory would go leaves the
# session without state, so no helper is started, and the keymap whole.
def no_helper(ctx):
    root = ctx.fixture('no-helper')
    (root / 'state/yew').mkdir(parents=True)
    (root / 'state/yew/workspaces').write_bytes(b'')
    ed = Editor(ctx, root, [])
    try:
        started(ed)
        set_sync(ed, 'background')
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        for ch in b'xyz':
            ed.send(bytes([ch]))
        assert ed.wait(lambda: ed.doc()[0] == 'xyzalpha!', 3), 'typing not drawn'
        mark = len(events(root))
        assert ed.escape()
        ed.settle(0.3)
        evs = events(root)
        at_escape = len(syncs(evs[mark:], 'editor', 'journal'))
        detail = 'escape_editor_syncs=%d helper=%d stays=%d' % (
            at_escape, len(syncs(evs, 'helper')), log_count(root, 'warn', STAYS))
        assert at_escape == 1 and not syncs(evs, 'helper') and log_count(root, 'warn', STAYS) == 1, detail
        assert log_count(root, 'warn', 'this session keeps no state') >= 1, 'workspace state not refused'
        assert log_count(root, 'warn', STAYS + ': no workspace helper in this session') == 1, 'another reason'
        assert NOTICE not in ed.footer()
        return detail
    finally:
        ed.close()


# P8: back to inline with 5 records waiting on a held helper: one sync.
def switch_inline(ctx):
    root = ctx.fixture('switch-inline')
    ed = Editor(ctx, root, [])
    try:
        started(ed)
        set_sync(ed, 'background')
        arm(root, 'helper')
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        ed.send(b'abcde')
        assert ed.wait(lambda: ed.doc()[0] == 'abcdealpha!', 3), 'typing not drawn'
        assert ed.wait(lambda: (root / 'held').exists(), 1.5), 'the helper sync was never held'
        assert ed.escape()
        ed.settle(0.2)
        mark = len(events(root))
        set_sync(ed, 'inline')
        ed.settle(0.2)
        n = len(syncs(events(root)[mark:], 'editor', 'journal'))
        assert n == 1, 'editor journal syncs during the switch: %d' % n
        return 'switch_syncs=1'
    finally:
        release(root)
        ed.close()


def journal_fds(pid):
    out = []
    try:
        for fd in os.listdir('/proc/%d/fd' % pid):
            try:
                target = os.readlink('/proc/%d/fd/%s' % (pid, fd))
            except OSError:
                continue
            if '/yew/journal/' in target:
                out.append(target)
    except OSError:
        return None
    return out


# P9: the helper holds no journal descriptor; the owner lock is free after quit.
def quit_descriptors(ctx):
    root = ctx.fixture('quit-descriptors')
    ed = Editor(ctx, root, [])
    try:
        started(ed)
        set_sync(ed, 'background')
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        before = len(events(root))
        ed.send(b'xyz')
        assert ed.wait(lambda: ed.doc()[0] == 'xyzalpha!', 3), 'typing not drawn'
        assert ed.escape()
        assert ed.wait(lambda: helper_answered(root, before), 3), 'no helper sync'
        ed.settle(0.2)
        helper = [e['pid'] for e in events(root) if e['role'] == 'helper'][-1]
        during = journal_fds(helper)
        assert during == [], 'helper journal descriptors between requests: %r' % during
        stream = journal_file(root)
        code = ed.close()
        assert code == 0, 'exit %r' % code
    finally:
        if ed.status is None:
            ed.close()
    after = journal_fds(helper)
    assert after in (None, []), 'helper journal descriptors after quit: %r' % after
    owner = Path(str(stream) + '.owner')
    free = True
    if owner.exists():
        fd = os.open(owner, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            free = False
        finally:
            os.close(fd)
    assert free, 'owner lock still held'
    return 'helper=%d alive_after=%s owner=%s' % (helper, after is not None,
                                                  'present' if owner.exists() else 'removed')


SCENARIOS = {
    'sequence-absent': lambda c: sequence(c, 'absent'),
    'sequence-inline': lambda c: sequence(c, 'inline'),
    'sequence-background': lambda c: sequence(c, 'background'),
    'held-inline': lambda c: held(c, 'inline'),
    'held-background': lambda c: held(c, 'background'),
    'cap': cap,
    'kill9-inline': lambda c: kill9(c, 'inline'),
    'kill9-background': lambda c: kill9(c, 'background'),
    'failure': failure,
    'no-helper': no_helper,
    'switch-inline': switch_inline,
    'quit-descriptors': quit_descriptors,
}


def run(argv):
    repo, exe, shim, out = (Path(a).resolve() for a in argv[:4])
    label = argv[4]
    names = argv[5:]
    for n in names:
        if n not in SCENARIOS:
            raise SystemExit('unknown scenario %s' % n)
    out.mkdir(parents=True, exist_ok=True)
    ctx = Ctx(repo, exe, shim, out, label)
    bad = 0
    for n in names:
        try:
            detail = SCENARIOS[n](ctx)
            print('JSYNC %s %s ok %s' % (label, n, detail), flush=True)
        except Exception as error:  # Every scenario runs; each reports its own.
            bad += 1
            (out / (n + '.trace')).write_text(traceback.format_exc())
            why = ' '.join(str(error).split())[:300]
            print('JSYNC %s %s FAIL %s: %s' % (label, n, type(error).__name__, why), flush=True)
    print('JSYNC %s TOTAL %d FAIL %d' % (label, len(names), bad), flush=True)
    return 1 if bad else 0


def compare(base_out, head_out):
    def load(out, name):
        path = Path(out) / name / 'sequence.json'
        return json.loads(path.read_text()) if path.exists() else None
    base = load(base_out, 'sequence-absent')
    if base is None:
        print('P1 base MISSING sequence-absent', flush=True)
        return 1
    bad = 0
    for variant in ('absent', 'inline'):
        head = load(head_out, 'sequence-' + variant)
        if head is None:
            print('P1 %s MISSING' % variant, flush=True)
            bad += 1
            continue
        same_steps = [(s['step'], s['syncs']) for s in base['steps']] == \
            [(s['step'], s['syncs']) for s in head['steps']]
        same_records = base['records'] == head['records'] and len(base['records']) > 0
        ok = same_steps and same_records
        bad += 0 if ok else 1
        print('P1 %s %s steps=%s records=%s' % (variant, 'equal' if ok else 'DIFFERENT',
                                                'same' if same_steps else 'differ',
                                                'same' if same_records else 'differ'), flush=True)
    bg = load(head_out, 'sequence-background')
    same = bg is not None and bg['records'] == base['records']
    print('P2 background records %s' % ('equal' if same else 'MISSING' if bg is None else 'DIFFERENT'),
          flush=True)
    return 1 if bad or not same else 0


# A stand-in with the editor's lone-Escape deadline: Escape and a key within
# 25 ms are one Alt key, which it ignores; `:` opens a command line; `q!` exits 0.
ESC_STANDIN = '''import os, select, sys, tty
tty.setraw(0)
def draw(footer):
    os.write(1, b'\\x1b[2J\\x1b[1;1Hready alpha!\\x1b[24;1H' + footer)
draw(b' L ')
cmd = None
while True:
    b = os.read(0, 1)
    if not b:
        sys.exit(4)
    if b == b'\\x1b':
        if select.select([0], [], [], 0.025)[0]:
            os.read(0, 1)
        elif cmd is not None:
            cmd = None
            draw(b' L ')
    elif cmd is not None:
        if b != b'\\r':
            cmd += b
        elif cmd == b'q!':
            sys.exit(0)
        else:
            draw(b' L  ran ' + cmd)
            cmd = None
    elif b == b':':
        cmd = b''
        draw(b':')
'''


def selftest_escape(repo, work):
    """`ex` from L on the stand-in, and the planted run without the gap that must fail."""
    (work / 'work').mkdir(parents=True)
    (work / 'standin.py').write_text(ESC_STANDIN)
    ctx = Ctx(repo, sys.executable, '', work / 'out', 'self')
    ed = Editor(ctx, work, ['-I', str(work / 'standin.py')])
    assert ed.wait(lambda: ed.mode('L') and ed.rows()[0].startswith('ready'), 5), ed.rows()[:2]
    ed.send(b'\x1b:')
    ed.settle(0.3)
    assert ed.mode('L'), 'the stand-in opened a command line for Escape and : together'
    ed.esc_gap = 0
    try:
        ed.ex('set x')
        raise AssertionError('ex without the gap reached a command line')
    except HarnessError:
        pass
    ed.esc_gap = Editor.esc_gap
    ed.ex('set y', lambda: ed.footer().startswith(' L  ran '))
    assert ed.close() == 0, 'stand-in exit %r' % ed.status
    print('SELF PASS escape gap: Escape and : together are one key; ex waits the deadline out', flush=True)


def selftest(argv):
    """Stand-ins for everything the kit relies on, with planted failures."""
    repo, shim, work = (Path(a).resolve() for a in argv[:3])
    work.mkdir(parents=True, exist_ok=False)
    VT = runpy.run_path(str(repo / 'tests/selection/terminal.py'))['VT']
    # The splitter keeps every partial sequence back, and the screen is whole.
    stream = b'\x1b[2J\x1b[1;1Habc\x1b[2;3Hd\xc3\xa9f\x1b]0;t\x07\x1b[24;1H L '
    for cut in range(len(stream) + 1):
        s = Screen(VT)
        s.feed(stream[:cut])
        s.feed(stream[cut:])
        assert s.rows()[0].startswith('abc') and s.rows()[23].startswith(' L '), cut
    print('SELF PASS splitter every cut', flush=True)
    # The gate: role, kind, hold and release, failure, events.
    state = work / 'state'
    jdir = state / 'yew/journal'
    jdir.mkdir(parents=True)
    child = work / 'child.py'
    child.write_text(
        'import os, sys\n'
        'fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)\n'
        'os.write(fd, b"x")\n'
        'try:\n'
        '    os.fsync(fd)\n'
        '    print("synced")\n'
        'except OSError as e:\n'
        '    print("errno", e.errno)\n')
    env = dict(os.environ, LD_PRELOAD=str(shim), XDG_STATE_HOME=str(state),
               YEW_JSYNC_EVENTS=str(work / 'events'), YEW_JSYNC_ARM=str(work / 'arm'),
               YEW_JSYNC_HELD=str(work / 'held'), YEW_JSYNC_RELEASE=str(work / 'release'),
               YEW_JSYNC_FAIL=str(work / 'fail'))
    target = jdir / 'a.yewj'
    r = subprocess.run([sys.executable, '-I', str(child), str(target)], env=env, capture_output=True,
                       text=True, timeout=10)
    assert r.stdout.strip() == 'synced', r
    (work / 'fail').touch()
    r = subprocess.run([sys.executable, '-I', str(child), str(target), '--yew-state-worker'], env=env,
                       capture_output=True, text=True, timeout=10)
    assert r.stdout.strip() == 'errno 5', r
    (work / 'fail').unlink()
    (work / 'arm').write_text('helper\n')
    p = subprocess.Popen([sys.executable, '-I', str(child), str(target), '--yew-state-worker'], env=env,
                         stdout=subprocess.PIPE, text=True)
    end = time.monotonic() + 5
    while not (work / 'held').exists() and time.monotonic() < end:
        time.sleep(0.01)
    assert (work / 'held').exists() and p.poll() is None, 'gate did not hold the helper'
    assert journal_fds(p.pid) == [str(target)], journal_fds(p.pid)
    (work / 'release').touch()
    assert p.wait(timeout=5) == 0 and p.stdout.read().strip() == 'synced'
    r = subprocess.run([sys.executable, '-I', str(child), str(work / 'outside')], env=env,
                       capture_output=True, text=True, timeout=10)
    assert r.stdout.strip() == 'synced'
    evs = events(work)
    roles = [(e['what'], e['role'], e['kind']) for e in evs]
    want = [('begin', 'editor', 'journal'), ('end', 'editor', 'journal'),
            ('begin', 'helper', 'journal'), ('end', 'helper', 'failed'),
            ('begin', 'helper', 'journal'), ('end', 'helper', 'journal')]
    assert roles == want, roles
    assert not overlapping(evs)
    assert overlapping([dict(evs[0], ns=1), dict(evs[2], ns=2), dict(evs[1], ns=3), dict(evs[3], ns=4)])
    print('SELF PASS gate role kind hold fail events overlap', flush=True)
    # The journal parser, on a hand-built stream, and its refusal of a torn one.
    path = b'/w/f'
    head = b'YEWJ' + (2).to_bytes(4, 'little') + len(path).to_bytes(8, 'little') + path + bytes(44)
    rec = bytes([1]) + (0).to_bytes(8, 'little') + (1).to_bytes(8, 'little') + b'k' + bytes(4)
    assert journal_records(head + rec + rec) == [rec.hex(), rec.hex()]
    try:
        journal_records(head + rec[:-1])
        raise AssertionError('torn record accepted')
    except ValueError:
        pass
    print('SELF PASS journal records', flush=True)
    # A terminal: the pty, the screen, the exit status.
    sh = work / 'sh'
    sh.mkdir()
    (sh / 'work').mkdir()
    ctx = Ctx(repo, '/bin/sh', '', work / 'sh-out', 'self')
    ed = Editor(ctx, sh, ['-c', 'printf "\\033[2J\\033[1;1Hready\\033[24;1H L "; read x; exit 3'])
    assert ed.wait(lambda: ed.rows()[0].startswith('ready') and ed.mode('L'), 5), ed.rows()[:2]
    ed.send(b'\n')
    end = time.monotonic() + 5
    while ed.alive() and time.monotonic() < end:
        ed.read(20)
    assert os.waitstatus_to_exitcode(ed.status) == 3
    os.close(ed.fd)
    print('SELF PASS terminal', flush=True)
    selftest_escape(repo, work / 'esc')
    # The lock check, free and held.
    lock = work / 'lockfile'
    lock.write_text('')
    holder = subprocess.Popen([sys.executable, '-I', '-c', 'import fcntl,os,sys,time\n'
                               'fd=os.open(sys.argv[1],os.O_RDWR)\n'
                               'fcntl.flock(fd,fcntl.LOCK_EX)\nprint("held",flush=True)\ntime.sleep(30)',
                               str(lock)], stdout=subprocess.PIPE, text=True)
    assert holder.stdout.readline().strip() == 'held'
    fd = os.open(lock, os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raise AssertionError('lock check missed a held lock')
    except BlockingIOError:
        pass
    finally:
        os.close(fd)
    holder.kill()
    holder.wait()
    assert pid_gone(holder.pid, 2)
    print('SELF PASS lock check', flush=True)
    # compare, with one planted difference it must report.
    a, b = work / 'cmp-a', work / 'cmp-b'
    seq = {'steps': [{'step': 'first-key', 'syncs': ['editor journal', 'editor dir']}],
           'records': ['00']}
    for out, variants in ((a, ('absent',)), (b, ('absent', 'inline', 'background'))):
        for v in variants:
            (out / ('sequence-' + v)).mkdir(parents=True)
            body = dict(seq)
            if out == b and v == 'inline':
                body = dict(seq, steps=[{'step': 'first-key', 'syncs': ['editor journal']}])
            (out / ('sequence-' + v) / 'sequence.json').write_text(json.dumps(body))
    r = subprocess.run([sys.executable, '-I', __file__, 'compare', str(a), str(b)], capture_output=True,
                       text=True, timeout=30)
    lines = r.stdout.splitlines()
    assert r.returncode == 1 and 'P1 absent equal steps=same records=same' in lines and \
        'P1 inline DIFFERENT steps=differ records=same' in lines, r.stdout
    print('SELF PASS compare reports the planted difference', flush=True)
    print('SELF TOTAL ok', flush=True)
    return 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 6 and a[0] == 'run':
        sys.exit(run(a[1:]))
    if len(a) == 3 and a[0] == 'compare':
        sys.exit(compare(a[1], a[2]))
    if len(a) == 4 and a[0] == 'selftest':
        sys.exit(selftest(a[1:]))
    raise SystemExit(__doc__)
