#!/usr/bin/env python3
"""Apply the pinned adaptations to the copied oracle's test harness.

Two adaptations, each checked-in literal edit specifications:
  - the non-visual protocol extensions of the test VT: tests/pty/vt.{c,h}
    (VT_CHAIN: the Shift capture, then the window title; specifications in
    tests/oracle-vt/), pins in target/oracle/vt.sha256;
  - the harness (HARNESS_CHAIN): the read after the reap (yew#124), the
    approved exit keys, and the modifier change for one context-menu case;
    specifications in tests/oracle-harness/, pins in target/oracle/harness.sha256.
A later specification names its predecessor (`applies_after`) and pins the
intermediate bytes it applies to (`before_sha256`): listed out of order, or
off that pin, the chain is refused.
Only those three files beneath target/oracle/sagitta may change. Original git
blobs are checked by revision and SHA256; arbitrary working-copy edits are
refused. Expected patched bytes derive from the checked-in specifications.
The resulting SHA256 pins are printed and saved for the build rig to record.
The C editor, the cases and every original golden remain untouched.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FILES = frozenset(('tests/pty/vt.c', 'tests/pty/vt.h'))
SPEC = ROOT/'tests/oracle-vt/shift-capture.json'
TITLE_SPEC = ROOT/'tests/oracle-vt/title.json'
# The test VT's specifications in the order they apply.
VT_CHAIN = (SPEC, TITLE_SPEC)
HARNESS_FILES = frozenset(('tests/pty/harness.c',))
HARNESS_SPEC = ROOT/'tests/oracle-harness/restore-after-reap.json'
HARNESS_EXIT_SPEC = ROOT/'tests/oracle-harness/exit-keys.json'
HARNESS_CTRL_MENU_SPEC = ROOT/'tests/oracle-harness/ctrl-shift-menu.json'
# The harness's specifications in the order they apply, each on the last's
# output.
HARNESS_CHAIN = (HARNESS_SPEC, HARNESS_EXIT_SPEC, HARNESS_CTRL_MENU_SPEC)
# (specs in order, the files they may change, the pin file, what the refusal
# names)
ADAPTATIONS = (
    (VT_CHAIN, FILES, 'vt.sha256', 'the two oracle test-VT files'),
    (HARNESS_CHAIN, HARNESS_FILES, 'harness.sha256', 'the oracle harness file'),
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def expected_files(spec, originals, files=FILES, what='the two oracle test-VT files'):
    if set(spec['files']) != files or set(originals) != files:
        raise ValueError('only '+what+' may be adapted')
    result = {}
    for name in sorted(files):
        change = spec['files'][name]
        original = originals[name]
        if sha(original) != change['before_sha256']:
            raise ValueError('pinned original SHA256 changed: '+name)
        old = '\n'.join(change['old']).encode()
        new = '\n'.join(change['new']).encode()
        if not old or original.count(old) != 1:
            raise ValueError('literal patch context is not unique: '+name)
        result[name] = original.replace(old, new, 1)
    return result


def expected_chain(chain, originals, files=FILES, what='the two oracle test-VT files'):
    """The bytes after the whole of `chain` (`chain_stages`' last)."""
    return chain_stages(chain, originals, files, what)[-1]


def chain_stages(chain, originals, files=FILES, what='the two oracle test-VT files'):
    """`chain`: (spec file name, spec) pairs in order. The first applies to the
    original blobs and names no predecessor; each later one names the one
    before it and pins the intermediate bytes. Answers every stage, original
    first, final last."""
    stages = [dict(originals)]
    for i, (name, spec) in enumerate(chain):
        after = spec.get('applies_after')
        if (i == 0) != (after is None) or (i > 0 and after != chain[i-1][0]):
            raise ValueError('harness specifications out of order: '+name)
        try:
            stages.append(expected_files(spec, stages[-1], files, what))
        except ValueError as error:
            if i > 0 and 'SHA256 changed' in str(error):
                raise ValueError('intermediate SHA256 differs from the pin of '+name) from error
            raise
    return stages


def atomic_bytes(path, data):
    fd, temporary = tempfile.mkstemp(prefix=path.name+'.next-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.chmod(temporary, path.stat().st_mode & 0o777 if path.exists() else 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def check_files(tree, originals, expected, verify=False, files=FILES, stages=()):
    """Refuse a symlink or unrecognized bytes in any of these files, writing nothing.
    A copy at an earlier stage of a chain (`stages`) is recognized too."""
    for name in sorted(files):
        path = tree/name
        if path.is_symlink():
            raise ValueError('refuse symlinked test-VT input: '+name)
        data = path.read_bytes()
        allowed = (expected[name],) if verify else (
            (originals[name], expected[name]) + tuple(s[name] for s in stages))
        if data not in allowed:
            raise ValueError('unrecognized working-copy bytes: '+name)


def install_files(tree, originals, expected, verify=False, files=FILES, stages=()):
    # Validate every input before writing either file. Atomic replacement also
    # avoids modifying an original inode if a copy was accidentally hardlinked.
    check_files(tree, originals, expected, verify, files, stages)
    if not verify:
        for name in sorted(files):
            if (tree/name).read_bytes() != expected[name]:
                atomic_bytes(tree/name, expected[name])
    return ''.join(sha(expected[name])+'  '+name+'\n' for name in sorted(files))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, default=ROOT/'target/oracle/sagitta')
    p.add_argument('--verify', action='store_true')
    a = p.parse_args()
    allowed = ROOT/'target/oracle/sagitta'
    if a.tree.absolute() != allowed:
        raise ValueError('refuse a tree outside this checkout\'s copied oracle')
    for path in (ROOT/'target', ROOT/'target/oracle', allowed,
                 allowed/'tests', allowed/'tests/pty'):
        if path.is_symlink():
            raise ValueError('refuse symlinked oracle path: '+str(path))
    rev = subprocess.check_output(['git','-C',str(allowed),'rev-parse','HEAD'],text=True).strip()
    adaptable = frozenset().union(*(files for _, files, _, _ in ADAPTATIONS))
    changed = subprocess.check_output(['git','-C',str(allowed),'diff','--name-only','HEAD'],text=True).splitlines()
    if set(changed) - adaptable:
        raise ValueError('oracle files outside the adaptations were modified: '
                         +', '.join(sorted(set(changed)-adaptable)))
    plans = []
    for chain_paths, files, pin, what in ADAPTATIONS:
        chain = []
        for spec_path in chain_paths:
            spec = json.loads(spec_path.read_text())
            if rev != spec['revision']:
                raise ValueError('oracle revision differs from the pin of '+spec_path.name)
            chain.append((spec_path.name, spec))
        originals = {name:subprocess.check_output(['git','-C',str(allowed),'show',rev+':'+name])
                     for name in files}
        stages = chain_stages(chain, originals, files, what)
        plans.append((files, pin, originals, stages[-1], stages[1:-1]))
    # Every adaptation's inputs are checked before any file is written.
    for files, _, originals, expected, middle in plans:
        check_files(allowed, originals, expected, a.verify, files, middle)
    for files, pin, originals, expected, middle in plans:
        manifest = install_files(allowed, originals, expected, a.verify, files, middle)
        atomic_bytes(ROOT/'target/oracle'/pin, manifest.encode())
        for row in manifest.splitlines():
            print('oracle-vt: '+row, flush=True)
    print('oracle-vt: only the copied test VT and harness adapted; C editor, cases and goldens unchanged', flush=True)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        print('oracle-vt: REFUSED '+str(error), file=sys.stderr)
        sys.exit(2)
