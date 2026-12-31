#!/usr/bin/env python3
"""Observe yew's OSC 2 frames separately from the picture in a real PTY."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import pty
import re
import runpy
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
Session = runpy.run_path(str(ROOT/'tools/editing-row'))['Session']
VT = runpy.run_path(str(ROOT/'tests/selection/terminal.py'))['VT']
OSC = re.compile(rb'\x1b\]2;([^\x07\x1b]*)(?:\x07|\x1b\\)')
PREFIX = b'\x1b]2;'
ALT_OFF = b'\x1b[?1049l'
FILE = 'one.txt'
DOC = b'alpha beta\nsecond\n'
MAX = 128


def wire(s, start=0):
    buf = bytes(s.raw[start:]); frames = list(OSC.finditer(buf))
    assert buf.count(PREFIX) == len(frames), 'incomplete or unsafe title frame'
    return [m[1] for m in frames], sum(m.end()-m.start() for m in frames)


def exact(s, expect, start=0):
    found, _ = wire(s, start)
    assert found == expect, f'titles expected {expect!r}, got {found!r}'


def screen(s):
    vt = VT()
    vt.feed(OSC.sub(b'', bytes(s.raw)))
    return vt.rows()


def wait(s, condition, what):
    end = time.monotonic()+8
    while time.monotonic()<end:
        if condition(): return
        if not s.alive(): break
        s.pump(.04)
    raise AssertionError(f'waiting for {what}; status={s.status}')


def shown(s, text):
    return any(text in line for line in screen(s)[1:23])


def footer(s, text):
    return text in screen(s)[-1]


def environment(root, term):
    for k in ('home','config','cache','state','tmp'):
        (root/k).mkdir()
    return dict(PATH='/usr/bin:/bin', SHELL='/bin/sh', LANG='C.UTF-8', TERM=term,
                HOME=str(root/'home'), XDG_CONFIG_HOME=str(root/'config'),
                XDG_CACHE_HOME=str(root/'cache'), XDG_STATE_HOME=str(root/'state'),
                TMPDIR=str(root/'tmp'), YEW_RUNTIME_DIR=str(ROOT/'runtime'),
                YEW_LOG='/dev/null', YEW_CLIPBOARD='none', YEW_OSC52='off')


@contextmanager
def launch(exe, root, args, term='xterm-256color', job=False):
    env = environment(root, term)
    command = exe
    if job:
        command = ROOT/'tests/journal/jobcontrol.py'
        env.update(JOURNAL_JOB_CONTROL=str(root), JOURNAL_EDITOR=str(exe))
    with (root/'pty.raw').open('wb') as log:
        s = Session(str(command), str(root), env, log, args=args)
        try:
            yield s
        finally:
            if job: (root/'resume').touch()
            if s.alive():
                s.pump(.08)
                s.quit()
            else:
                s.pump(.08)
                os.close(s.fd)


def close(s):
    assert s.ex('q!'), 'could not issue quit'
    wait(s, lambda: not s.alive(), 'editor exit')
    s.pump(.08)
    assert s.status == 0, f'quit status={s.status}'


def dirty_clean(exe, root):
    (root/FILE).write_bytes(DOC)
    with launch(exe, root, [FILE]) as s:
        wait(s, lambda: shown(s, 'alpha beta'), 'first file body')
        exact(s, [b'one.txt'])
        s.send(b'iX\x1b')
        wait(s, lambda: shown(s, 'Xalpha beta'), 'changed body')
        exact(s, [b'one.txt', b'one.txt *'])
        s.send(b'iY\x1b')
        wait(s, lambda: shown(s, 'XYalpha beta') or shown(s, 'YXalpha beta'), 'second changed body')
        exact(s, [b'one.txt', b'one.txt *'])
        assert s.ex('w'), 'could not issue save'
        wait(s, lambda: (root/FILE).read_bytes()!=DOC and footer(s,'wrote'), 'save')
        exact(s, [b'one.txt', b'one.txt *', b'one.txt'])
        close(s)
        exact(s, [b'one.txt', b'one.txt *', b'one.txt', b''])


def idle_repaints(exe, root):
    (root/FILE).write_bytes(DOC)
    with launch(exe, root, [FILE]) as s:
        wait(s, lambda: shown(s, 'alpha beta'), 'first file body')
        exact(s, [b'one.txt'])
        start = len(s.raw)
        s.pump(.45)
        idle, idle_bytes = wire(s, start)
        assert not idle and idle_bytes == 0, f'idle sent {len(idle)} title frames / {idle_bytes} bytes'
        start = len(s.raw)
        for data in (b'\x1b[C', b'\x1b[D', b'\x1b[C', b'\x1b[D'):
            s.send(data)
        assert len(s.raw) > start, 'cursor motion did not produce a picture'
        frames, title_bytes = wire(s, start)
        assert not frames and title_bytes == 0, f'cursor-only pictures sent {len(frames)} title frames / {title_bytes} bytes'
        print(f'WITNESS idle and cursor pictures: title_frames=0 title_bytes=0 picture_bytes={len(s.raw)-start}')


def open_and_switch(exe, root):
    (root/FILE).write_bytes(DOC)
    (root/'two.txt').write_text('bravo marker\n')
    with launch(exe, root, [FILE]) as s:
        wait(s, lambda: shown(s, 'alpha beta'), 'one.txt')
        exact(s, [b'one.txt'])
        assert s.ex('ed.file.open two.txt'), 'could not open second file'
        wait(s, lambda: shown(s, 'bravo marker'), 'two.txt')
        exact(s, [b'one.txt', b'two.txt'])
        assert s.ex('ed.file.open one.txt'), 'could not refocus the first file'
        wait(s, lambda: shown(s, 'alpha beta'), 'previously opened file')
        exact(s, [b'one.txt', b'two.txt', b'one.txt'])


def duplicate_names(exe, root):
    for d,txt in [('north','north marker'),('south','south marker')]:
        (root/d).mkdir()
        (root/d/'shared.txt').write_text(txt+'\n')
    with launch(exe, root, ['north/shared.txt','south/shared.txt']) as s:
        wait(s, lambda: shown(s,'south marker'), 'south body')
        # Dismiss a transient startup message before reading the buffer line.
        s.send(b'\x1b')
        wait(s, lambda: footer(s,'south/shared.txt'), 'south disambiguated buffer line')
        exact(s, [b'south/shared.txt'])
        s.send(b'\x1b[<0;5;1M\x1b[<0;5;1m')
        wait(s, lambda: shown(s,'north marker'), 'north body after clicking the first tab')
        s.send(b'\x1b')
        wait(s, lambda: footer(s,'north/shared.txt'), 'north disambiguated buffer line')
        exact(s, [b'south/shared.txt', b'north/shared.txt'])


def unnamed(exe, root):
    with launch(exe, root, []) as s:
        wait(s, lambda: 'untitled' in screen(s)[0], 'unnamed tab')
        s.send(b'\x1b')
        wait(s, lambda: footer(s,'[no name]'), 'unnamed buffer')
        exact(s, [b'yew'])
        s.send(b'iX\x1b')
        wait(s, lambda: shown(s,'X'), 'unnamed edit')
        exact(s, [b'yew', b'yew *'])


def lifecycle(exe, root):
    (root/FILE).write_bytes(DOC)
    with launch(exe, root, [FILE], job=True) as s:
        wait(s, lambda: shown(s, 'alpha beta'), 'initial body')
        exact(s, [b'one.txt'])
        s.send(b'\x1a')
        stopped = root/'stopped'
        wait(s, lambda: stopped.exists() and stopped.stat().st_size>0, 'Ctrl-Z job stop')
        assert int(stopped.read_text()) == signal.SIGTSTP
        s.pump(.10)
        exact(s, [b'one.txt', b''])
        clear = list(OSC.finditer(s.raw))[-1]
        assert bytes(s.raw[clear.end():]).find(ALT_OFF)>=0, 'did not clear before restoring the terminal'
        (root/'resume').touch()
        wait(s, lambda: wire(s)[0]==[b'one.txt', b'', b'one.txt'], 'title after SIGCONT')
        close(s)
        exact(s, [b'one.txt', b'', b'one.txt', b''])


def safe_title(exe, root):
    name = 'A\x07\x1b\n\x7f\u009c'+'é'*79+'tail.txt'
    (root/name).write_bytes(DOC)
    with launch(exe, root, [name]) as s:
        wait(s, lambda: shown(s,'alpha beta'), 'control-name file')
        data = b'A?????'+('é'*59).encode()+b'...'
        exact(s, [data]); assert len(data)<=MAX
        s.send(b'iX\x1b')
        wait(s, lambda: shown(s,'Xalpha beta'), 'control-name file modified')
        data2 = b'A?????'+('é'*58).encode()+b'... *'
        exact(s,[data,data2]); assert len(data2)<=MAX


def dumb(exe, root):
    (root/FILE).write_bytes(DOC)
    with launch(exe, root, [FILE], term='dumb') as s:
        wait(s, lambda: b'alpha beta' in s.raw, 'plain terminal file body')
        s.send(b'iX\x1b')
        close(s)
        exact(s, [])


def redirected(exe, root):
    (root/FILE).write_bytes(DOC)
    master,slave=pty.openpty()
    try:
        env=environment(root,'xterm-256color')
        proc=subprocess.run([str(exe),'--clean',FILE],cwd=root,env=env,stdin=slave,
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=8)
        (root/'stdout').write_bytes(proc.stdout); (root/'stderr').write_bytes(proc.stderr)
        assert proc.returncode!=0 and b'terminal' in proc.stderr.lower(), 'wrong nonterminal refusal'
        assert not proc.stdout and PREFIX not in proc.stderr, 'wrote a title on redirected output'
    finally:
        os.close(master); os.close(slave)


ROWS = {'title-dirty-clean':dirty_clean, 'title-idle-repaints':idle_repaints,
        'title-open-switch':open_and_switch, 'title-duplicate-names':duplicate_names,
        'title-unnamed':unnamed, 'title-suspend-resume':lifecycle,
        'title-safe-name':safe_title, 'title-dumb':dumb, 'title-redirected':redirected}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('yew',type=Path); ap.add_argument('output',type=Path)
    ap.add_argument('--case',choices=ROWS,action='append')
    args=ap.parse_args(); exe=args.yew.resolve(); out=args.output.resolve()
    assert exe.is_file() and os.access(exe,os.X_OK)
    out.mkdir()
    bad=0
    for name in args.case or ROWS:
        d=out/name; d.mkdir()
        print(f'BEGIN {name}',flush=True)
        try:
            ROWS[name](exe,d)
        except (AssertionError, OSError, subprocess.TimeoutExpired) as err:
            print(f'RED {name}: {err}',flush=True); bad+=1
        else:
            print(f'PASS {name}',flush=True)
    return int(bad>0)


if __name__=='__main__': sys.exit(main())
