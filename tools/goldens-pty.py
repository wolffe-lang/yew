#!/usr/bin/env python3
"""Run C's PTY runner; named, digest-pinned divergences use port snapshots.

This runner treats the prepared oracle checkout as read-only. Only divergent
cases run in a shadow cwd, whose golden entries point at the port's snapshots.
Every other case runs in the original oracle cwd against the original C golden.

An approved exit divergence (tools/goldens-exit-divergences.txt) is a case
whose frame is C's but whose last mode the port leaves by other keys: it runs
alone in the original cwd, C's own snapshot comparison unchanged, with
YEW_PTY_EXIT_KEYS set to the row's keys, which the pinned harness hook
(tests/oracle-harness/exit-keys.json) sends before the case's quit helper.
It must still exit cleanly within its budget. No other run sees the variable.

A case in both tables has a frame of the port's and an exit of the port's:
it runs alone in the shadow cwd against its port snapshot, with the exit
row's keys, and both lines are printed. Either half off is the runner's red.

A port snapshot stands in for the C golden of its own file name. A C case
names its golden when it takes the snapshot, most often after itself but not
always (`s18_cmdline_completion_menu` takes `cmdline_completion_menu`), so a
listed case's port snapshot is `tests/divergences/` and its C golden's name.

The single Ctrl-click menu case still compares the original C frame. Its
isolated port run sends Ctrl+Shift via the pinned harness adaptation.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CTRL_MENU_CASE = "s57_13_ctrl_click_menu"
CTRL_MENU_SHA256 = "9ec068cae1deed3012e4e875a1715dcc8de429cb0178010072e57c10aa2f3bca"

def authorization_valid(text):
    if re.fullmatch(r"ruling #[0-9]+", text):
        return True
    if not text.startswith("approved: "):
        return False
    reason = text[len("approved: "):].strip()
    return bool(reason) and all(ch.isprintable() for ch in reason)


def entries(tree, listing):
    rows = {}
    snapshots = {}
    names = set(re.findall(r"^\s*C\(([a-z0-9_]+),", (tree / "tests/pty/registry.c").read_text(), re.M))
    for n, line in enumerate(listing.read_text().splitlines(), 1):
        if not line.strip() or line.startswith("#"): continue
        fields = line.split("\t")
        if len(fields) != 4: raise ValueError(f"{listing}:{n}: expected four tab-separated fields")
        case, ruling, expected, sha = fields
        if case not in names or case in rows: raise ValueError(f"invalid/duplicate divergence {case}")
        if not authorization_valid(ruling): raise ValueError(f"invalid authorization for {case}")
        path = (ROOT / expected).resolve()
        if not path.is_relative_to((ROOT / "tests/divergences").resolve()) or not path.is_file():
            raise ValueError(f"invalid port snapshot for {case}")
        if snapshots.setdefault(path.name, path) != path:
            raise ValueError(f"two port snapshots for the C golden {path.stem}")
        golden = tree / "tests/pty/goldens" / path.name
        actual = hashlib.sha256(golden.read_bytes()).hexdigest()
        if not re.fullmatch(r"[0-9a-f]{64}", sha) or actual != sha:
            raise ValueError(f"C golden changed for {case}: expected {sha}, got {actual}; re-evaluate divergence")
        rows[case] = (ruling, path)
    return names, rows

KEYS = re.compile(r"[a-z0-9+]+( [a-z0-9+]+)*")


def exit_entries(tree, listing):
    """The exit-divergence rows: case, approved reason, C golden sha256, the
    port's keys (harness key names, sent before the case's quit helper)."""
    rows = {}
    if listing is None or not Path(listing).is_file():
        return rows
    names = set(re.findall(r"^\s*C\(([a-z0-9_]+),", (tree / "tests/pty/registry.c").read_text(), re.M))
    for n, line in enumerate(Path(listing).read_text().splitlines(), 1):
        if not line.strip() or line.startswith("#"): continue
        fields = line.split("\t")
        if len(fields) != 4: raise ValueError(f"{listing}:{n}: expected four tab-separated fields")
        case, ruling, sha, keys = fields
        if case not in names or case in rows: raise ValueError(f"invalid/duplicate exit divergence {case}")
        if not ruling.startswith("approved: ") or not authorization_valid(ruling):
            raise ValueError(f"invalid authorization for exit divergence {case}")
        if not KEYS.fullmatch(keys): raise ValueError(f"invalid port keys for exit divergence {case}")
        golden = tree / f"tests/pty/goldens/{case}.golden"
        actual = hashlib.sha256(golden.read_bytes()).hexdigest()
        if not re.fullmatch(r"[0-9a-f]{64}", sha) or actual != sha:
            raise ValueError(f"C golden changed for {case}: expected {sha}, got {actual}; re-evaluate exit divergence")
        rows[case] = (ruling, keys)
    return rows


def shadow(tree, out, rows):
    if out.exists(): shutil.rmtree(out)
    out.mkdir(parents=True)
    for item in tree.iterdir():
        if item.name != "tests": (out / item.name).symlink_to(item, target_is_directory=item.is_dir())
    (out / "tests/pty/goldens").mkdir(parents=True)
    for item in (tree / "tests").iterdir():
        if item.name != "pty": (out / "tests" / item.name).symlink_to(item, target_is_directory=item.is_dir())
    for item in (tree / "tests/pty").iterdir():
        if item.name != "goldens": (out / "tests/pty" / item.name).symlink_to(item, target_is_directory=item.is_dir())
    snapshots = {path.name: path for _, path in rows.values()}
    for item in (tree / "tests/pty/goldens").iterdir():
        (out / "tests/pty/goldens" / item.name).symlink_to(snapshots.get(item.name, item))
    return out

def alone(names, case):
    """The runner's YEW_PTY_EXCLUDE matches substrings: exclude every other
    name that holds `case`, and no name that `case` itself holds, so that the
    filter `case` runs exactly `case`."""
    return ",".join(sorted(n for n in names if case in n and n != case))

def run(tree, binary, demo, filt, excluded, listing, exit_listing=None):
    names, rows = entries(tree, listing)
    exits = exit_entries(tree, exit_listing)
    selected = {name for name in names if filt in name and name not in excluded}
    if not selected: raise ValueError("filter selected no cases")
    env = dict(os.environ, YEW_PTY_BUDGET_MS="1350000", YEW_PTY_CASE_BUDGET_MS="20000")
    # The harness never updates a snapshot, including through inherited env,
    # and sends exit keys only for a case the exit table names.
    env.pop("YEW_PTY_UPDATE", None)
    env.pop("YEW_PTY_EXIT_KEYS", None)
    input_edit = selected & {CTRL_MENU_CASE}
    if input_edit:
        if CTRL_MENU_CASE in rows or CTRL_MENU_CASE in exits:
            raise ValueError(f"{CTRL_MENU_CASE} must keep both its C frame and quit keys")
        frame = tree / f"tests/pty/goldens/{CTRL_MENU_CASE}.golden"
        if hashlib.sha256(frame.read_bytes()).hexdigest() != CTRL_MENU_SHA256:
            raise ValueError(f"C golden changed for {CTRL_MENU_CASE}; re-evaluate the input difference")
    env.pop("YEW_PTY_CTRL_SHIFT_MENU", None)
    cmd = [str(tree / "build/pty_runner"), "--demo", demo, "--yew", binary]
    status = 0
    listed = rows.keys() | exits.keys() | input_edit
    normal = selected - listed
    # A plain case whose name holds a listed one's (s57_13_doc_menu_ascii holds
    # s57_13_doc_menu) is skipped by the plain run's substring exclusion: it
    # runs alone, in the original tree. The plain run happens only for the
    # cases it can select; with none left the runner would answer "filter
    # selected no cases", a red run.
    swallowed = {n for n in normal if any(d in n for d in listed) and not any(x in n for x in excluded)}
    if normal - swallowed:
        env.update(YEW_PTY_FILTER=filt, YEW_PTY_EXCLUDE=",".join(sorted(excluded | listed)))
        status |= subprocess.run(cmd, cwd=tree, env=env).returncode
    for case in sorted(swallowed):
        status |= subprocess.run(cmd, cwd=tree, env=dict(env, YEW_PTY_FILTER=case,
                                                         YEW_PTY_EXCLUDE=alone(names, case))).returncode
    if input_edit:
        one = dict(env, YEW_PTY_FILTER=CTRL_MENU_CASE, YEW_PTY_EXCLUDE=alone(names, CTRL_MENU_CASE),
                   YEW_PTY_CTRL_SHIFT_MENU="1")
        status |= subprocess.run(cmd, cwd=tree, env=one).returncode
        print(f"DIVERGES-INPUT case={CTRL_MENU_CASE} reason=Ctrl+Shift+left opens the document menu", flush=True)
    for case in sorted(selected & (exits.keys() - rows.keys())):
        ruling, keys = exits[case]
        one = dict(env, YEW_PTY_FILTER=case, YEW_PTY_EXCLUDE=alone(names, case),
                   YEW_PTY_EXIT_KEYS=keys)
        status |= subprocess.run(cmd, cwd=tree, env=one).returncode
        print(f"DIVERGES-EXIT case={case} reason={ruling}", flush=True)
    divergent = selected & rows.keys()
    if divergent:
        cwd = shadow(tree, ROOT / "target/oracle/divergent-pty", rows)
        for case in sorted(divergent):
            ruling, _ = rows[case]
            one = dict(env, YEW_PTY_FILTER=case, YEW_PTY_EXCLUDE=alone(names, case))
            if case in exits:
                one["YEW_PTY_EXIT_KEYS"] = exits[case][1]
            status |= subprocess.run(cmd, cwd=cwd, env=one).returncode
            print(f"DIVERGES ({ruling}) {case}", flush=True)
            if case in exits:
                print(f"DIVERGES-EXIT case={case} reason={exits[case][0]}", flush=True)
    return status

if __name__ == "__main__":
    try:
        tree, binary, demo, filt, exclude = sys.argv[1:]
        sys.exit(run(Path(tree).resolve(), binary, demo, filt, set(filter(None, exclude.split(","))),
                     ROOT / "tools/goldens-divergences.txt", ROOT / "tools/goldens-exit-divergences.txt"))
    except (ValueError, OSError) as error:
        print(f"goldens: divergence configuration error: {error}", file=sys.stderr)
        sys.exit(2)
