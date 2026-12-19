# Save As regression tests

These cases commit a destination name, then check that the editor is still running. A complete copy alone is not success: the original failure wrote the correct bytes and then exited.

Run the nine cases with a matching runtime and a fresh output directory:

```sh
python3 -I tests/save-as/run.py --binary target/release/yew --runtime runtime --output target/save-as
```

The same command accepts the pinned C editor with `--tag c`. `tools/editing-row` runs this matrix by default and accepts its names through `--case`; `--list` includes them. Observer controls run with its normal `--selftest` or directly through `tests/save-as/test_observer.py`.

Coverage includes clean and modified documents, macro export, another unsaved buffer, overwriting an existing destination, permission and missing-directory refusals, and external changes to the new file. The macro case preserves C's distinction between a bare write to the register and an explicit file export.

The manifest describes operations. `--expect-plant` derives the six committing-name failures from those operations and requires an exact named set with the known snapshot-owner failure. It rejects missing, extra, duplicate, unrelated and infrastructure failures. Permission tests require an actually unwritable private directory; ineffective permissions are errors, not skips. The observer never reads after a fixed pause where the editor may be in a synced write: each read-only answer, each Escape that closes a prompt, each command's result after its Enter, each key whose screen a row checks, and the editor's exit at quit are waited for up to ten seconds. The editor writes answers and saves to disk with a sync, which a busy disk can hold for seconds; it draws only after a command is done, which `draw_order.py` checks. Raw frames, bytes, buffer names, independent intent verdicts and child statuses remain in the output directory.

The separate `book-recording-own-version` row performs the unchanged book's documented keys, exports the recording, requires the editor to remain alive, and compares every byte with the pinned C book. Exactly one provenance line is permitted to differ: it must contain the port's own version read from its binary, not an arbitrary replacement. Missing/duplicate lines, a wrong version and any other byte difference fail. Run it through `tests/save-as/book.py` with `--binary`, `--runtime`, `--oracle` (the pinned C checkout) and a fresh `--output`, or select its name through `tools/editing-row`. The full editing row runs it by default.

This does not edit or normalize the original `s59_book_recording` case: its strict full-file C assertion remains a stated RED on the port's intended different version. Before the ownership repair the editor exited at Save As before this new row could compare provenance. `test_book.py` holds the exact exception and its negative controls. It reads the port's version from the manifest through `tools/check-version --print` and writes no version number of its own, so the version row still finds the number in one place.

`draw_order.py` is a native control for the observer's command wait: it holds every storage call with the pinned fault shim (`tests/torture/faultshim.so` in the C oracle's build) and checks that after the Enter of `:w` the editor draws nothing until the write, its directory sync included, is done. Run it with `--binary`, `--runtime`, `--shim` and a fresh `--output`; it is Linux-only, like the shim's other users.
