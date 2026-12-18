#!/usr/bin/env python3
"""Native control for the Save As observer's command wait: after the Enter of `:w`, the editor
draws nothing until that command, its synced writes included, is done. The observer takes the
first drawing after Enter as the end of the command; this checks that premise.

    draw_order.py --binary BIN --runtime DIR --shim FAULTSHIM_SO --output DIR [--delay-us N]

The pinned fault shim (sagitta's tests/torture/faultshim.so, as `tools/oracle` builds it) holds
every storage call for --delay-us (default 300000), armed by SIGUSR2 only after the command is
typed and just before its Enter. At the editor's first byte after Enter, the shim's log must
already hold the command's last storage call (the directory sync after a rename) for a write,
and the first drawing must come no sooner than the delays it logged. A refused write makes no
storage call and must still be drawn. Prints `DRAW-ORDER <case> ok first-draw=<s> calls=<n>`
or `DRAW-ORDER <case> RED <reason>`; exit 0 only when every case holds.
"""
import argparse, os, re, signal, sys, time
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import observe

CASES = ('save-as-new', 'save-current', 'refused')


def wait_until(s, cond, bound):
    end = time.monotonic() + bound
    while not cond() and time.monotonic() < end:
        assert s.alive(), 'editor exited'
        s.pump(.02)
    return cond()


def quiet(s, gap=.2, bound=10):
    end = time.monotonic() + bound
    while time.monotonic() < end:
        n = len(s.raw); s.pump(gap)
        if len(s.raw) == n:
            return


def one(r, item, case, root, shim, delay_us):
    root.mkdir(parents=True)
    for d in ('home', 'config', 'state', 'cache', 'tmp'):
        (root / d).mkdir()
    (root / 'fixture.txt').write_bytes(r.SEED)
    log, armed = root / 'faults.log', root / 'armed'
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(root / 'home'), 'XDG_CONFIG_HOME': str(root / 'config'),
           'XDG_STATE_HOME': str(root / 'state'), 'XDG_CACHE_HOME': str(root / 'cache'), 'TMPDIR': str(root / 'tmp'),
           'SHELL': '/bin/sh', 'TERM': 'xterm-256color', 'LANG': 'C.UTF-8', 'YEW_RUNTIME_DIR': str(item['runtime']),
           'YEW_LOG': '/dev/null', 'YEW_CLIPBOARD': 'none', 'YEW_OSC52': 'off', 'ROW_SUFFIX': 'txt',
           'LD_PRELOAD': str(shim), 'YEW_FAULT_SIGNAL_ENABLE': '1', 'YEW_FAULT_STORAGE_ONLY': '1',
           'YEW_FAULT_DELAY_US': str(delay_us), 'YEW_FAULT_LOG': str(log), 'YEW_FAULT_TTY_ARMED_MARKER': str(armed)}
    vt = r.terminal.VT(); seen = 0; s = None
    with (root / 'pty.raw').open('wb') as raw:
        def sync():
            nonlocal seen
            vt.feed(bytes(s.raw[seen:])); seen = len(s.raw)
        try:
            s = r.editing['Session'](str(item['binary']), str(root), env, raw)
            observe.wait_fixture(s, vt, lambda label: sync())
            if case == 'save-current':
                s.send(b'iZ'); s.send(r.ESC); quiet(s)
            text = {'save-as-new': 'w copy.txt', 'save-current': 'w',
                    'refused': 'w missing-parent/copy.txt'}[case]
            s.send(r.ESC); mark = len(s.raw); s.send(b':')
            if not wait_until(s, lambda: r.editing['CMDLINE'].search(s.raw, mark), 10):
                return 'no command prompt'
            s.send(text.encode()); quiet(s); sync()
            if not vt.rows()[23].rstrip().endswith(text):
                return 'command not echoed: %r' % vt.rows()[23].rstrip()
            os.kill(s.pid, signal.SIGUSR2)
            if not wait_until(s, lambda: armed.exists() and armed.read_bytes() == b'A', 10):
                return 'fault shim not armed'
            before = len(log.read_text().splitlines()) if log.exists() else 0
            since = len(s.raw); t0 = time.monotonic(); os.write(s.fd, b'\r')
            end = t0 + 60
            while len(s.raw) <= since and time.monotonic() < end:
                assert s.alive(), 'editor exited after Enter'
                s.pump(.005)
            first = time.monotonic() - t0
            calls = (log.read_text().splitlines() if log.exists() else [])[before:]
            if len(s.raw) <= since:
                return 'nothing drawn after Enter in 60 s'
            quiet(s); sync()
            names = [c.split()[1] for c in calls if len(c.split()) == 3]
            if case == 'refused':
                if 'could not write' not in ''.join(vt.rows()):
                    return 'refusal not drawn: %r' % vt.rows()[22:]
                return 'ok first-draw=%.3f calls=%d' % (first, len(calls))
            if 'rename' not in names or 'fsync-dir' not in names[names.index('rename'):]:
                return 'drawn before the rename and directory sync: calls %s' % names
            if first < len(calls) * delay_us / 1e6 * 0.9:
                return 'drawn after %.3f s, before %d held calls' % (first, len(calls))
            return 'ok first-draw=%.3f calls=%d' % (first, len(calls))
        finally:
            if s is not None and s.alive():
                os.kill(s.pid, signal.SIGKILL)
                end = time.monotonic() + 5
                while s.alive() and time.monotonic() < end:
                    time.sleep(.02)
            if s is not None:
                try:
                    os.close(s.fd)
                except OSError:
                    pass


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--binary', type=Path, required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--shim', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--delay-us', type=int, default=300000)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists():
        p.error('choose a fresh output directory')
    r = observe.api(); item = {'binary': a.binary.resolve(), 'runtime': a.runtime.resolve()}
    red = 0
    for case in CASES:
        try:
            verdict = one(r, item, case, out / case, a.shim.resolve(strict=True), a.delay_us)
        except AssertionError as e:
            verdict = str(e)
        ok = verdict.startswith('ok ')
        red += not ok
        print('DRAW-ORDER %s %s' % (case, verdict if ok else 'RED ' + verdict), flush=True)
    return 1 if red else 0


if __name__ == '__main__':
    raise SystemExit(main())
