#!/usr/bin/env python3
"""Give the editor a non-orphaned foreground group so Ctrl-Z can stop it."""
import os
from pathlib import Path
import signal
import sys
import time

root = Path(os.environ['JOURNAL_JOB_CONTROL'])
exe = os.environ['JOURNAL_EDITOR']
r, w = os.pipe()
pid = os.fork()
if not pid:
    os.close(w)
    assert os.read(r, 1) == b'y'
    os.close(r)
    # Start the editor as a job-control shell starts a job, whatever this
    # runner inherited: no signal blocked, the stop signals at their default.
    signal.pthread_sigmask(signal.SIG_SETMASK, ())
    for sig in (signal.SIGTSTP, signal.SIGTTIN, signal.SIGTTOU, signal.SIGCONT):
        signal.signal(sig, signal.SIG_DFL)
    os.execve(exe, [exe, *sys.argv[1:]], os.environ)
os.close(r)
(root/'editor.pid').write_text(str(pid))
os.setpgid(pid, pid)
os.tcsetpgrp(0, pid)
os.write(w, b'y')
os.close(w)
child, status = os.waitpid(pid, os.WUNTRACED)
assert child == pid
if os.WIFSTOPPED(status):
    (root/'stopped').write_text(str(os.WSTOPSIG(status)))
    until = time.monotonic() + 10
    while not (root/'resume').exists() and time.monotonic() < until:
        time.sleep(.02)
    os.kill(pid, signal.SIGCONT)
    child, status = os.waitpid(pid, 0)
    assert child == pid
sys.exit(os.waitstatus_to_exitcode(status))
