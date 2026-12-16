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


def state_tabs():
    paths = states()
    if not paths:
        return set()
    assert len(paths) == 1, paths
    # Scoped to this fixture's plain ASCII names and the v1 emitter's tab
    # section. The separate files section can mention undisplayed buffers.
    tabs, end, _ = paths[0].read_text().split('  tabs: [\n', 1)[1].partition('\n  ],\n  active_tab:')
    assert end, 'snapshot has no complete tab section'
    prefix = '      path: "'
    return {Path(line[len(prefix):-2]).name for line in tabs.splitlines()
            if line.startswith(prefix) and line.endswith('",')}


def attempts(count, writer):
    rows = events()
    assert len(rows) == count, (count, rows)
    assert all(line.split(' ', 1)[0] == writer for line in rows), rows
    return rows


def refuse_overlap(owner):
    with owner.open('rb') as candidate:
        try:
            fcntl.flock(candidate, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        raise AssertionError('another writer could claim the lease while the old helper was blocked')


def start(label, ready=None):
    s = Editor(label)
    expected = ready or (lambda: s.mode('L') and 'saved fixture' in s.vt.rows()[1])
    return s, expected


def open_tab(s, name):
    (root/'work'/name).write_text(name+'\n')
    assert s.mode('L'), 'opening tab from outside Line mode'
    s.send(b':')
    assert s.wait(lambda: s.vt.rows()[23].startswith(':')), 'open command prompt not painted'
    s.send(f'ed.tab.open {name}\r'.encode())
    assert s.wait(lambda: name in s.vt.rows()[0] and name in s.vt.rows()[1]
                  and s.mode('L')), 'new tab and its contents did not paint'


def quit_ok(s):
    assert s.close() == 0 and b'\x1b[?1049l' in s.raw, 'editor did not quit and restore'


def order():
    s, ready = start('editor')
    try:
        assert s.wait(ready)
        assert s.wait(lambda: held.is_file() and held.stat().st_size > 0, 5), 'first write not held'
        writer = held.read_text().split(' ',1)[0]
        attempts(1, writer)
        assert not states(), 'baseline write was not held before rename'
        open_tab(s, 'newer.txt')
        open_tab(s, 'latest.txt')
        # Cross the first dirty event's two-second autosave deadline while
        # generation one is still blocked, without issuing another command.
        assert not s.wait(lambda: len(events()) > 1, 2.2), 'another write ran while held'
        attempts(1, writer)
        release.touch()
        expected = {'source.txt', 'newer.txt', 'latest.txt'}
        assert s.wait(lambda: state_tabs() == expected, 5), 'latest tabs not published before quit'
        attempts(2, writer)
        print('OBSERVED workspace-order held=1 before-quit=2', flush=True)
    finally:
        release.touch()
        quit_ok(s)
    attempts(3, writer)
    assert state_tabs() == expected
    print('OBSERVED workspace-order after-quit=3', flush=True)
    print('PASS workspace-one-writer-latest-generation', flush=True)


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
        assert s.wait(lambda: 'workspace state was not saved (write failed)' in s.vt.rows()[23]), (
            'full save-failure warning not painted at 80 columns', s.vt.rows()[23])
        writer = held.read_text().split(' ',1)[0]
        attempts(1, writer)
        assert not states(), 'first failed save published state'
        open_tab(s, 'more.txt')
        assert s.wait(lambda: len(events()) >= 2, 5), 'no second attempted generation before quit'
        assert not s.wait(lambda: len(logs()) > 1 or bool(states()) or len(events()) > 2, .5), (
            'failure streak repeated warning, retried without a mutation, or committed a partial write')
        attempts(2, writer)
        fail.unlink()
        open_tab(s, 'recovered.txt')
        recovered = {'source.txt', 'more.txt', 'recovered.txt'}
        assert s.wait(lambda: state_tabs() == recovered, 5), 'state did not recover after write failure'
        attempts(3, writer)
        fail.touch()
        open_tab(s, 'failedagain.txt')
        assert s.wait(lambda: len(logs()) == 2, 5), 'new failure after successful write was not reported'
        assert s.wait(lambda: 'workspace state was not saved (write failed)' in s.vt.rows()[23]), (
            'full warning did not recur for the new streak')
        attempts(4, writer)
        assert state_tabs() == recovered, 'failed write changed the durable tab set'
        print('OBSERVED workspace-failure initial=1 repeat=2 recovered=3 new-failure=4', flush=True)
    finally:
        fail.unlink(missing_ok=True)
        quit_ok(s)
    attempts(5, writer)
    assert state_tabs() == recovered | {'failedagain.txt'}
    print('OBSERVED workspace-failure after-quit=5', flush=True)
    print('PASS workspace-one-warning-per-failure-streak', flush=True)


def timeout():
    first, ready = start('first')
    second = None
    try:
        assert first.wait(ready)
        assert first.wait(lambda: held.is_file() and held.stat().st_size > 0, 5), 'write not held'
        writer = held.read_text().split(' ', 1)[0]
        t = time.monotonic()
        quit_ok(first)
        wait_ms = round((time.monotonic()-t)*1000)
        assert not release.exists() and 'workspace state did not finish saving' in first.raw.decode(errors='replace')
        attempts(1, writer)
        assert not states(), 'quit wrote an overlapping snapshot'
        (owner,) = (root/'home/state/yew/workspaces').glob('*/lock.owner')
        refuse_overlap(owner)
        print('PASS workspace-helper-retains-live-lease-after-parent-exit', flush=True)
        second, _ = start('second')
        expected = "this session won't be saved: another yew holds the workspace"
        assert second.wait(lambda: expected in second.vt.rows()[23]), (
            'full held-lease consequence not painted at 80 columns', second.vt.rows()[23])
        (root/'reopen-warning.txt').write_text(second.vt.rows()[23]+'\n')
        open_tab(second, 'reader-can-open.txt')
        assert not second.wait(lambda: len(events()) > 1 or bool(states()), 2.2), (
            'reader mutation published state before quit')
        attempts(1, writer)
        refuse_overlap(owner)
        quit_ok(second)
        attempts(1, writer)
        assert not states(), 'second editor published without the lease'
        refuse_overlap(owner)
        print('PASS workspace-reader-mutation-and-quit-did-not-write', flush=True)
        release.touch()
        deadline = time.monotonic()+5
        with owner.open('rb') as candidate:
            while True:
                try:
                    fcntl.flock(candidate, fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    assert time.monotonic() < deadline, 'old helper never relinquished lease'
                    time.sleep(.02)
        attempts(1, writer)
        assert state_tabs() == {'source.txt'}, 'retained snapshot not readable or includes reader tab'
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
