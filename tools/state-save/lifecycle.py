#!/usr/bin/env python3
"""Workspace writer ordering, failure streak, and bounded-quit PTY controls."""
import fcntl
import json
from pathlib import Path
import runpy
import sys
import time

here = Path(__file__).resolve().parent
mode, binary, shim, output = sys.argv[1:]
sys.argv = [str(here/'responsive.py'), binary, shim, output]
fixture = runpy.run_path(str(here/'responsive.py'))
Editor = fixture['Editor']
root, held, release = (fixture[n] for n in ('root','held','release'))


def file_lines(path):
    return path.read_text().splitlines() if path.is_file() else []


def events():
    return file_lines(root/'sync-events')


def states():
    return list((root/'home/state/yew/workspaces').glob('*/state.fl'))


def state_has(needle):
    return any(needle in p.read_text() for p in states())


def start(label, ready=None):
    s = Editor(label)
    expected = ready or (lambda: s.mode('L') and 'saved fixture' in s.vt.rows()[1])
    return s, expected


def open_tab(s, name):
    (root/'work'/name).write_text(name+'\n')
    assert s.mode('L'), 'opening tab from outside Line mode'
    s.send(b':')
    assert s.wait(lambda: s.vt.rows()[23].startswith(':')), 'open command prompt not painted'
    s.send(f'ed.file.open {name}\r'.encode())
    assert s.wait(lambda: name in s.vt.rows()[1] and s.mode('L')), 'requested file did not open'


def quit_ok(s):
    assert s.close() == 0 and b'\x1b[?1049l' in s.raw, 'editor did not quit and restore'


def order():
    s, ready = start('editor')
    try:
        assert s.wait(ready)
        assert s.wait(lambda: held.is_file() and held.stat().st_size > 0, 5), 'first write not held'
        original = held.read_text().split(' ',1)[0]
        assert len(events()) == 1 and not states(), 'baseline write was not held before rename'
        open_tab(s, 'newer.txt')
        open_tab(s, 'latest.txt')
        s.wait(lambda: len(events()) > 1, 2.2)
        assert len(events()) == 1, 'another writer ran while generation one was blocked'
        release.touch()
        assert s.wait(lambda: state_has('latest.txt'), 5), 'latest generation was not published'
        attempts = events()
        assert len(attempts) == 2 and all(line.startswith(original+' ') for line in attempts), attempts
        assert state_has('newer.txt'), 'latest snapshot omitted an open tab'
        print('PASS workspace-one-writer-latest-generation', flush=True)
    finally:
        release.touch()
        quit_ok(s)


def failure():
    fail = root/'enospc'
    fail.touch()
    release.touch()
    s, ready = start('editor')
    def logs():
        return [line for line in file_lines(root/'yew.log') if 'cannot write ' in line and 'state.fl' in line]
    try:
        assert s.wait(ready)
        assert s.wait(lambda: len(logs()) == 1, 5), 'first autosave failure not reported'
        open_tab(s, 'more.txt')
        assert s.wait(lambda: len(events()) >= 2, 5), 'no second attempted generation'
        s.wait(lambda: len(logs()) > 1, .5)
        assert len(logs()) == 1 and not states(), 'failure streak repeated warning or committed a partial write'
        fail.unlink()
        open_tab(s, 'recovered.txt')
        assert s.wait(lambda: state_has('recovered.txt'), 5), 'state did not recover after write failure'
        fail.touch()
        open_tab(s, 'failedagain.txt')
        assert s.wait(lambda: len(logs()) == 2, 5), 'new failure after successful write was not reported'
        assert state_has('recovered.txt') and not state_has('failedagain.txt')
        print('PASS workspace-one-warning-per-failure-streak', flush=True)
    finally:
        fail.unlink(missing_ok=True)
        quit_ok(s)


def timeout():
    first, ready = start('first')
    second = None
    try:
        assert first.wait(ready)
        assert first.wait(lambda: held.is_file() and held.stat().st_size > 0, 5), 'write not held'
        t = time.monotonic()
        quit_ok(first)
        wait_ms = round((time.monotonic()-t)*1000)
        assert not release.exists() and 'workspace state did not finish saving' in first.raw.decode(errors='replace')
        assert len(events()) == 1 and not states(), 'quit wrote an overlapping snapshot'
        second, _ = start('second')
        assert second.wait(lambda: 'this session will not save it' in '\n'.join(second.vt.rows())), 'reopen did not report the held lease'
        open_tab(second, 'reader-can-open.txt')
        quit_ok(second)
        assert len(events()) == 1 and not states(), 'second editor published without the lease'
        release.touch()
        (owner,) = (root/'home/state/yew/workspaces').glob('*/lock.owner')
        deadline = time.monotonic()+5
        with owner.open('rb') as candidate:
            while True:
                try:
                    fcntl.flock(candidate, fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    assert time.monotonic() < deadline, 'old helper never relinquished lease'
                    time.sleep(.02)
        assert state_has('source.txt') and not state_has('reader-can-open.txt'), 'retained snapshot not readable'
        (root/'quit-ms.json').write_text(json.dumps({'quit_and_restore_ms':wait_ms})+'\n')
        print(f'OBSERVED workspace-quit-and-restore-ms={wait_ms}', flush=True)
        print('PASS workspace-timeout-reopen-is-state-reader', flush=True)
    finally:
        release.touch()
        if second is not None and second.status is None:
            quit_ok(second)
        if first.status is None:
            quit_ok(first)


{'order':order, 'failure':failure, 'timeout':timeout}[mode]()
