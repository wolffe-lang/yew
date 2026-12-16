# Copied harness: the read after the reap (yew#124)

Three gated PTY cases signal the editor from outside with a signal that runs
none of its code: `restore_bus` (SIGBUS), `notepad_restore_segv` (SIGSEGV) and
`notepad_restore_kill` (SIGKILL). C yew restores the terminal in its fatal
handler before it dies, except for SIGKILL, where its guardian sibling restores
after the death. The port cannot run code on any of the three, so its guard
sibling, which still holds the terminal, writes the restore bytes after the
death (`src/term/tty.lu`, the guard notes).

The pinned harness waits for the reap, reads once more, and then searches the
capture for the restore bytes (`tests/pty/harness.c`, `wait_for_exit` and
`ptc_expect_output`). Bytes the guard writes after that one read are missed,
and the case fails though the terminal was restored. That is yew#124, seen on
hosted Linux runners and the reason the three cases are advisory on macOS.

`restore-after-reap.json` changes `ptc_expect_output` alone. When the expected
bytes are not in the capture and the child has been reaped while the terminal
is still open, it reads on until the bytes arrive, the terminal's last holder
closes it (EOF), or 2000 ms pass, whichever comes first. A capture that
already holds the bytes, or a child not yet reaped, reads nothing more. A
failure keeps its message and says why the wait ended: ` after the terminal
closed` or ` after a 2000 ms wait past the reap`.

What the check then holds the port to: the restore bytes reach the terminal
before its last holder releases it, not before the editor's death. For an
outside SIGSEGV or SIGBUS the port's restore lands after the death, as C's
does for SIGKILL, so a shell prompt can come before it.

`tools/oracle-vt.py` applies this specification with the test VT's, under the
same rules: the original blob is pinned by revision and SHA256, the literal
context must match once, no other oracle file may change, and the result is
saved in `target/oracle/harness.sha256` for the build rigs to pin. The C editor,
the cases in `tests/pty/registry.c` and every golden are unchanged.

```sh
tools/oracle --prepare-only --jobs 2
python3 -I tools/oracle-vt-test.py
```

## Exit keys for an approved exit divergence

`exit-keys.json` changes `ptc_allow_restore` alone, which every quit helper in
`tests/pty/registry.c` (`force_quit`, `quit_editor_cleanly` and the others)
calls first. When `YEW_PTY_EXIT_KEYS` is set, the harness sends those keys to
the editor and settles, once for each spawned editor (the runner runs every
case twice, each with its own editor, and compares the two); then the
helper's own keys run unchanged. Unset or empty, the function is C's.

`tools/goldens-pty.py` sets the variable only for a case named in
`tools/goldens-exit-divergences.txt`, an approved difference in how a case's
last mode is left: C's own snapshot comparison still runs, before the quit,
against C's golden (pinned by digest in the row), and the case must still exit
cleanly within its budget. Every other case runs with the variable removed.

It applies on top of `restore-after-reap.json`: it names that specification in
`applies_after` and pins the intermediate file's SHA256. `tools/oracle-vt.py`
lists the two in that order (`HARNESS_CHAIN`) and refuses them out of order or
off the intermediate pin; `tools/oracle-vt-test.py` checks that the adapted
harness differs from the original inside `ptc_allow_restore` only for this
part of the chain.

## Document context-menu gesture

The port runs `s57_13_ctrl_click_menu` by itself with Ctrl+Shift+left in
place of Ctrl+left, which now goes to a definition in a document. The
`ptc_bytes` hook is inactive unless the name and the runner's opt-in match;
it rewrites only that fixture's two SGR reports at their original cell.
The captured frame is checked against the unchanged, digest-pinned C golden.
The C fixture and editor are not edited. No other case gets the opt-in.
