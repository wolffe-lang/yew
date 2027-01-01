#!/usr/bin/env python3
"""What is on disk when `journal.sync` is interrupted (yew#261), Linux only.

    crash.py run REPO EDITOR SHIM OUT LABEL ROW...
    crash.py selftest SHIM WORK

The slow disk is the fsync latch of tests/journal/sync_gate.c, preloaded
into the editor and its helper; no device is slowed. The latch also records
the size each file had at each successful fsync: what a power loss is sure
to keep. Two things are read after every kill:

  a kill of a process   the kernel keeps what was written, so the journal is
                        read as it lies and recovery must return every edit
                        that was drawn;
  a power loss          the journal is cut back to its last synced size, then
                        recovered: the edits lost are counted and set beside
                        the bound, 32 edits or 128 KiB.

Rows. POINT-TARGET, with `background`: POINT is where the sync of the last
edits stands at the kill, TARGET the process killed (editor, helper, both).

  recorded   written by the editor, not yet asked of the helper
  requested  asked; the helper has not read the request
  holding    the helper is inside fsync, nothing synced yet
  synced     the helper's fsync returned, no answer written
  answered   the answer is written, the editor has not read it
  settled    the editor has read the answer
  failed     the helper's fsync failed

After a helper kill the editor goes on: what was waiting must reach the disk,
more is typed, and the editor is then killed too.

  save, write-quit          `:w` and `:wq` with the helper held
  power-cap                 the helper held until edits are refused
  power-paste               pasted text up to the byte bound, and over it
  power-inline-open, power-inline-closed     the same reading with `inline`,
                                             for comparison
"""
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sync as S  # noqa: E402

RECORDS = 32
BYTES = 131072
POINTS = ('recorded', 'requested', 'holding', 'synced', 'answered', 'settled', 'failed')
TARGETS = ('editor', 'helper', 'both')
# Edits drawn and not yet synced at each point.
LOST = {'recorded': 6, 'requested': 5, 'holding': 5, 'synced': 0, 'answered': 0, 'settled': 0, 'failed': 5}


def records(data):
    """(end offset, payload bytes) of every whole record after the v2 header."""
    if len(data) < 16 or data[:4] != b'YEWJ':
        raise ValueError('not a journal')
    at = 60 + int.from_bytes(data[8:16], 'little')
    out = []
    while at + 21 <= len(data):
        size = int.from_bytes(data[at + 9:at + 17], 'little')
        if at + 21 + size > len(data):
            break
        at += 21 + size
        out.append((at, size))
    return out


def synced_size(root, path):
    """The largest size of `path` a successful fsync began at."""
    best = 0
    log = root / 'durable'
    for line in log.read_text().splitlines() if log.exists() else []:
        size, target = line.split('\t', 1)
        if target == str(path):
            best = max(best, int(size))
    return best


class Measure:
    def __init__(self, root):
        self.path = S.journal_file(root)
        self.data = self.path.read_bytes()
        self.synced = synced_size(root, self.path)
        self.records = records(self.data)
        kept = [r for r in self.records if r[0] <= self.synced]
        self.total = len(self.records)
        self.durable = len(kept)
        self.lost = self.total - self.durable
        self.lost_bytes = sum(n for _, n in self.records[self.durable:])


def lost_zero(ed, root, seconds=3.0):
    end = time.monotonic() + seconds
    while True:
        ed.read(20)
        m = Measure(root)
        if m.lost == 0 or time.monotonic() > end:
            return m


def helper_pid(root):
    return [e['pid'] for e in S.events(root) if e['role'] == 'helper'][-1]


def document(root):
    return (root / 'work/fixture.txt').read_bytes()


def typing(ed, keys, want, mode='L'):
    """One write of `keys`, then wait for the line and the mode. After Escape
    the caret stays after what was typed, so `i` goes on from there."""
    ed.send(keys)
    assert ed.wait(lambda: ed.doc()[0] == want and ed.mode(mode), 3), \
        'typed %r: doc=%r footer=%r' % (keys, ed.doc()[:1], ed.footer())


def prologue(ctx, root, ed):
    """`background`, one key, and its boundary synced by the helper."""
    S.started(ed)
    S.set_sync(ed, 'background')
    ed.send(b'i')
    assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
    mark = len(S.events(root))
    typing(ed, b'x', 'xalpha!', 'I')
    assert ed.escape(), 'no L after the first key'
    assert ed.wait(lambda: S.helper_answered(root, mark), 3), 'first boundary never synced by the helper'
    ed.settle(0.2)
    return helper_pid(root)


def held(ed, root):
    assert ed.wait(lambda: (root / 'held').exists(), 2), 'the helper sync was never held'


def recover(ctx, root, want, name):
    ed = S.Editor(ctx, root, [], name=name)
    try:
        assert ed.wait(lambda: '[r]ecover' in ed.footer(), 5), 'no recovery prompt: %r' % ed.footer()
        ed.send(b'r')
        assert ed.wait(lambda: ed.doc()[0] == want, 3), 'recovered %r, want %r' % (ed.doc()[:1], want)
    finally:
        ed.close()


def gone(pid):
    assert S.pid_gone(pid, 8), 'process %d still runs' % pid


def matrix(ctx, point, target):
    root = ctx.fixture('%s-%s' % (point, target))
    ed = S.Editor(ctx, root, [])
    stopped_editor = stopped_helper = False
    helper = 0
    try:
        helper = prologue(ctx, root, ed)
        mode = 'L'
        if point == 'recorded':
            S.arm(root, 'helper')
            typing(ed, b'iy\x1b', 'xyalpha!')
            held(ed, root)
            mode = 'I'
            typing(ed, b'iklmno', 'xyklmnoalpha!', 'I')
        else:
            if point == 'requested':
                os.kill(helper, signal.SIGSTOP)
                stopped_helper = True
            elif point in ('holding', 'answered'):
                S.arm(root, 'helper')
            elif point == 'synced':
                S.arm(root, 'helper-after')
            elif point == 'failed':
                (root / 'fail').touch()
            mark = len(S.events(root))
            typing(ed, b'iklmno\x1b', 'xklmnoalpha!')
            if point in ('holding', 'answered', 'synced'):
                held(ed, root)
            elif point == 'settled':
                assert ed.wait(lambda: S.helper_answered(root, mark), 3), 'never synced'
                ed.settle(0.3)
            elif point == 'failed':
                assert ed.wait(lambda: S.log_count(root, 'error', S.FAILED) >= 1, 3), 'no failure logged'
                ed.settle(0.2)
            else:
                ed.settle(0.3)
        shown = ed.doc()[0]
        if point == 'answered':
            os.kill(ed.pid, signal.SIGSTOP)
            stopped_editor = True
            mark = len(S.events(root))
            S.release(root)
            end = time.monotonic() + 5
            while not S.helper_answered(root, mark):
                assert time.monotonic() < end, 'helper never finished'
                time.sleep(0.02)
            time.sleep(0.3)
        at_kill = Measure(root)
        typed = shown[:-len('alpha!')]
        assert at_kill.total == len(typed), 'journal has %d records for %r' % (at_kill.total, shown)
        assert at_kill.lost == LOST[point], 'unsynced %d, want %d' % (at_kill.lost, LOST[point])
        assert at_kill.lost <= RECORDS and at_kill.lost_bytes <= BYTES
        assert document(root) == S.ORIGINAL, 'document changed: %r' % document(root)
        head = 'journal=%d synced=%d lost_if_power_fails=%d bound=%d doc=original' % (
            at_kill.total, at_kill.durable, at_kill.lost, RECORDS)

        if target == 'helper':
            os.kill(helper, signal.SIGKILL)
            stopped_helper = False
            if stopped_editor:
                os.kill(ed.pid, signal.SIGCONT)
                stopped_editor = False
            S.release(root)
            gone(helper)
            if point == 'failed':
                ed.send(b'izz')
                ed.settle(0.4)
                assert ed.doc()[0] == shown, 'edit applied to a failed journal: %r' % ed.doc()[0]
                note = 'edit_refused=yes'
                want = shown
            else:
                flushed = lost_zero(ed, root)
                assert flushed.lost == 0, 'after the helper died %d edits stay unsynced' % flushed.lost
                want = typed + 'zzalpha!'
                typing(ed, b'izz\x1b' if mode == 'L' else b'zz\x1b', want)
                final = lost_zero(ed, root)
                assert final.lost == 0, '%d edits unsynced at the end' % final.lost
                note = 'flushed_lost=0 then_typed=zz final_lost=0'
            assert ed.kill9() == -signal.SIGKILL
            recover(ctx, root, want, 'reopen')
            return '%s %s recovered=all' % (head, note)

        assert ed.kill9() == -signal.SIGKILL
        stopped_editor = False
        if target == 'both':
            os.kill(helper, signal.SIGKILL)
            stopped_helper = False
        elif stopped_helper:
            os.kill(helper, signal.SIGCONT)
            stopped_helper = False
        S.release(root)
        gone(helper)
        (root / 'fail').unlink(missing_ok=True)
        after = Measure(root)
        assert after.data == at_kill.data, 'the journal changed after the kill'
        shutil.copytree(root / 'state', root / 'state-at-kill', symlinks=True)
        # The process was killed: the journal as it lies.
        recover(ctx, root, shown, 'reopen')
        # The power failed at the instant of the kill: only what was synced by then. A helper
        # that outlived the editor may have synced more since.
        shutil.rmtree(root / 'state')
        shutil.copytree(root / 'state-at-kill', root / 'state', symlinks=True)
        os.truncate(at_kill.path, at_kill.synced)
        kept = typed[:at_kill.durable] + 'alpha!'
        assert at_kill.durable >= 1, 'nothing synced'
        recover(ctx, root, kept, 'power')
        assert len(shown) - len(kept) == at_kill.lost <= RECORDS
        return '%s recovered=all after_power_loss=%d_of_%d' % (head, at_kill.durable, at_kill.total)
    finally:
        if stopped_editor:
            os.kill(ed.pid, signal.SIGCONT)
        if stopped_helper and Path('/proc/%d' % helper).exists():
            os.kill(helper, signal.SIGCONT)
        S.release(root)
        ed.close()


# `:w` is acknowledged only once the document itself is on the disk, whatever the journal waits for.
def save(ctx, command):
    root = ctx.fixture('save' if command == 'w' else 'write-quit')
    ed = S.Editor(ctx, root, [])
    want = b'xklmnoalpha!\n'
    helper = 0
    try:
        helper = prologue(ctx, root, ed)
        S.arm(root, 'helper')
        typing(ed, b'iklmno\x1b', 'xklmnoalpha!')
        held(ed, root)
        if command == 'w':
            ed.ex('w', lambda: document(root) == want and not ed.footer().startswith(':'))
            ed.settle(0.3)
            assert ed.kill9() == -signal.SIGKILL
        else:
            assert ed.escape()
            ed.send(b':')
            assert ed.wait(lambda: ed.footer().startswith(':'), 2), 'no command line'
            ed.send(b'wq\r')
            end = time.monotonic() + 8
            while ed.alive() and time.monotonic() < end:
                ed.read(20)
            assert not ed.alive(), ':wq did not exit: %r' % ed.footer()
            code = os.waitstatus_to_exitcode(ed.status)
            assert code == 0, 'exit %d' % code
        S.release(root)
        gone(helper)
        assert document(root) == want, 'file is %r' % document(root)
        work = str(root / 'work')
        sizes = [int(l.split('\t')[0]) for l in (root / 'durable').read_text().splitlines()
                 if l.split('\t', 1)[1].startswith(work)]
        assert len(want) in sizes, 'no fsync of the saved bytes: %r' % sizes
    finally:
        S.release(root)
        ed.close()
    again = S.Editor(ctx, root, [], name='reopen')
    try:
        assert again.wait(lambda: again.doc()[0] == 'xklmnoalpha!', 5), 'reopened %r' % again.doc()[:1]
        again.settle(0.3)
        assert '[r]ecover' not in again.footer(), 'recovery asked for a saved file'
    finally:
        again.close()
    return 'file=%d_bytes synced=yes reopened=saved' % len(want)


def power_cap(ctx):
    root = ctx.fixture('power-cap')
    ed = S.Editor(ctx, root, [])
    try:
        helper = prologue(ctx, root, ed)
        S.arm(root, 'helper')
        ed.send(b'a')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        for _ in range(40):
            want = ed.doc()[0].count('k') + 1
            ed.send(b'k')
            ed.wait(lambda: ed.doc()[0].count('k') == want or S.NOTICE in ed.footer(), 1.0)
        shown = ed.doc()[0].count('k')
        m = Measure(root)
        detail = 'shown=%d lost_edits=%d bound_edits=%d lost_bytes=%d bound_bytes=%d' % (
            shown, m.lost, RECORDS, m.lost_bytes, BYTES)
        assert shown == RECORDS and m.lost == shown and m.lost_bytes <= BYTES, detail
        assert ed.kill9() == -signal.SIGKILL
        S.release(root)
        gone(helper)
        return detail
    finally:
        S.release(root)
        ed.close()


def send_all(ed, data, seconds=10.0):
    """A write larger than the terminal's buffer, reading what comes back."""
    end = time.monotonic() + seconds
    at = 0
    while at < len(data):
        assert time.monotonic() < end, 'editor took %d of %d bytes' % (at, len(data))
        ready, writable, _ = select.select([ed.fd], [ed.fd], [], 0.1)
        if ready:
            ed.read(0)
        if writable:
            at += os.write(ed.fd, data[at:at + 512])


def paste(ed, root, n):
    """Paste 50000 bytes and wait for their record to be in the journal."""
    want = Measure(root).total + 1
    send_all(ed, b'\x1b[200~' + bytes([ord('p') + n]) * 50000 + b'\x1b[201~')
    end = time.monotonic() + 10
    while Measure(root).total < want:
        assert time.monotonic() < end, 'paste %d never reached the journal' % n
        ed.read(20)


def power_paste(ctx):
    root = ctx.fixture('power-paste')
    ed = S.Editor(ctx, root, [])
    try:
        helper = prologue(ctx, root, ed)
        S.arm(root, 'helper')
        ed.send(b'a')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        paste(ed, root, 0)
        paste(ed, root, 1)
        ed.settle(0.5)
        held(ed, root)
        under = Measure(root)
        assert under.lost_bytes == 100000 <= BYTES, 'lost_bytes=%d' % under.lost_bytes
        # The third crosses the bound: not drawn, and no key read, until the disk answers.
        paste(ed, root, 2)
        ed.send(b'\x1b')
        ed.settle(1.5)
        assert ed.mode('I'), 'keys still read with %d bytes unsynced' % Measure(root).lost_bytes
        over = Measure(root)
        S.release(root)
        assert ed.wait(lambda: ed.mode('L'), 10), 'never resumed: %r' % ed.footer()
        after = lost_zero(ed, root, 5.0)
        detail = ('drawn_lost_bytes=%d written_lost_bytes=%d bound_bytes=%d blocked_over_bound=yes '
                  'after_release_lost=%d' % (under.lost_bytes, over.lost_bytes, BYTES, after.lost))
        assert after.lost == 0, detail
        assert ed.kill9() == -signal.SIGKILL
        gone(helper)
        return detail
    finally:
        S.release(root)
        ed.close()


def power_inline(ctx, closed):
    root = ctx.fixture('power-inline-%s' % ('closed' if closed else 'open'))
    ed = S.Editor(ctx, root, [])
    try:
        S.started(ed)
        ed.send(b'i')
        assert ed.wait(lambda: ed.mode('I'), 2), 'no Insert'
        line = 'k' * 40 + 'alpha!'
        typing(ed, b'k' * 40, line, 'I')
        if closed:
            assert ed.escape()
            ed.settle(0.3)
        m = Measure(root)
        assert m.total == 40, 'records=%d' % m.total
        if closed:
            assert m.lost == 0, 'lost=%d' % m.lost
        else:
            assert m.lost >= 39, 'lost=%d' % m.lost
        assert ed.kill9() == -signal.SIGKILL
        recover(ctx, root, line, 'reopen')
        return 'edits=40 lost_if_power_fails=%d bound=%s recovered=all' % (
            m.lost, '0' if closed else 'none')
    finally:
        ed.close()


ROWS = {'%s-%s' % (p, t): (lambda c, p=p, t=t: matrix(c, p, t)) for p in POINTS for t in TARGETS}
ROWS.update({
    'save': lambda c: save(c, 'w'),
    'write-quit': lambda c: save(c, 'wq'),
    'power-cap': power_cap,
    'power-paste': power_paste,
    'power-inline-open': lambda c: power_inline(c, False),
    'power-inline-closed': lambda c: power_inline(c, True),
})


def run(argv):
    repo, exe, shim, out = (Path(a).resolve() for a in argv[:4])
    label = argv[4]
    names = argv[5:] or list(ROWS)
    for n in names:
        if n not in ROWS:
            raise SystemExit('unknown row %s' % n)
    out.mkdir(parents=True, exist_ok=True)
    ctx = S.Ctx(repo, exe, shim, out, label)
    bad = 0
    for n in names:
        try:
            print('CRASH %s %s ok %s' % (label, n, ROWS[n](ctx)), flush=True)
        except Exception as error:  # Every row runs; each reports its own.
            bad += 1
            (out / (n + '.trace')).write_text(traceback.format_exc())
            why = ' '.join(str(error).split())[:300]
            print('CRASH %s %s FAIL %s: %s' % (label, n, type(error).__name__, why), flush=True)
    print('CRASH %s TOTAL %d FAIL %d' % (label, len(names), bad), flush=True)
    return 1 if bad else 0


def journal_bytes(payloads):
    path = b'/w/f'
    data = b'YEWJ' + (2).to_bytes(4, 'little') + len(path).to_bytes(8, 'little') + path + bytes(44)
    for p in payloads:
        data += bytes([1]) + (0).to_bytes(8, 'little') + len(p).to_bytes(8, 'little') + p + bytes(4)
    return data


def selftest_parsers(work):
    data = journal_bytes([b'k', b'lm'])
    got = records(data)
    assert [n for _, n in got] == [1, 2] and got[-1][0] == len(data), got
    assert [n for _, n in records(data[:-1])] == [1], 'a torn record counted'
    (work / 'state/yew/journal').mkdir(parents=True)
    j = work / 'state/yew/journal/a.yewj'
    j.write_bytes(data)
    (work / 'durable').write_text('%d\t%s\n99999\t/elsewhere\n' % (got[0][0], j))
    m = Measure(work)
    assert (m.total, m.durable, m.lost, m.lost_bytes) == (2, 1, 1, 2), vars(m)
    (work / 'durable').write_text('%d\t%s\n' % (len(data), j))
    assert Measure(work).lost == 0
    print('SELF PASS crash parsers: records, torn tail, synced size, loss', flush=True)


def selftest_latch(shim, work):
    """The latch's synced sizes, and the hold after a sync."""
    (work / 'state/yew/journal').mkdir(parents=True)
    child = work / 'child.py'
    child.write_text('import os, sys\n'
                     'fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)\n'
                     'os.write(fd, b"abc")\n'
                     'os.fsync(fd)\n'
                     'print("synced")\n')
    env = dict(os.environ, LD_PRELOAD=str(shim), XDG_STATE_HOME=str(work / 'state'),
               YEW_JSYNC_ARM=str(work / 'arm'), YEW_JSYNC_HELD=str(work / 'held'),
               YEW_JSYNC_RELEASE=str(work / 'release'), YEW_JSYNC_DURABLE=str(work / 'durable'))
    (work / 'arm').write_text('editor-after\n')
    target = work / 'state/yew/journal/a.yewj'
    p = subprocess.Popen([sys.executable, '-I', str(child), str(target)], env=env,
                         stdout=subprocess.PIPE, text=True)
    end = time.monotonic() + 5
    while not (work / 'held').exists() and time.monotonic() < end:
        time.sleep(0.01)
    assert (work / 'held').exists() and p.poll() is None, 'no hold after the sync'
    assert synced_size(work, target) == 3, 'size not recorded before the hold'
    (work / 'release').touch()
    assert p.wait(timeout=5) == 0 and p.stdout.read().strip() == 'synced'
    (work / 'arm').unlink()
    other = work / 'plain'
    r = subprocess.run([sys.executable, '-I', str(child), str(other)], env=env, capture_output=True,
                       text=True, timeout=10)
    assert r.stdout.strip() == 'synced' and synced_size(work, other) == 3, r
    print('SELF PASS crash latch: hold after sync, synced sizes of any file', flush=True)


def selftest(argv):
    shim, work = (Path(a).resolve() for a in argv[:2])
    work.mkdir(parents=True, exist_ok=False)
    (work / "parsers").mkdir()
    selftest_parsers(work / "parsers")
    if sys.platform == 'linux':
        selftest_latch(shim, work / 'latch')
    return 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 5 and a[0] == 'run':
        sys.exit(run(a[1:]))
    if len(a) == 3 and a[0] == 'selftest':
        sys.exit(selftest(a[1:]))
    raise SystemExit(__doc__)
