#!/usr/bin/env python3
"""Controls for tools/check-theme-delta: C's theme files plus declared rows.

Each case loads the tool afresh, so a missing tool is each case's own red.
"""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools/check-theme-delta"

C = """{
    ui: {
        bg: "@bg", fg: "@fg",
        sel: { bg: "#2c313a", mono: "reverse" },
        cursor: { bg: "@fg", fg: "@bg", mono: "reverse" },
    },
}
"""
OLD = '        sel: { bg: "#2c313a", mono: "reverse" },'
NEW = '        sel: { bg: "#34507a", mono: "reverse" },'
PORT = C.replace(OLD, NEW)
DELTA = [{"role": "sel", "old": OLD, "new": NEW, "reason": "Paint a selection that stands apart."}]


def tool():
    loader = importlib.machinery.SourceFileLoader("check_theme_delta", str(TOOL))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class ThemeDelta(unittest.TestCase):
    def test_declared_rows_reproduce_the_port_file(self):
        tool().verify(C, PORT, DELTA, "themes/fixture.fl")

    def test_an_undeclared_change_is_refused(self):
        port = PORT.replace('cursor: { bg: "@fg"', 'cursor: { bg: "#ffffff"')
        with self.assertRaisesRegex(ValueError, "undeclared"):
            tool().verify(C, port, DELTA, "themes/fixture.fl")


    def test_a_declared_row_whose_old_line_is_not_c_s_is_refused(self):
        stale = [dict(DELTA[0], old='        sel: { bg: "#000000", mono: "reverse" },')]
        with self.assertRaisesRegex(ValueError, "old row"):
            tool().verify(C, PORT, stale, "themes/fixture.fl")

    def test_a_declared_row_whose_new_line_is_not_the_port_s_is_refused(self):
        other = [dict(DELTA[0], new='        sel: { bg: "#ffffff", mono: "reverse" },')]
        with self.assertRaisesRegex(ValueError, "difference"):
            tool().verify(C, PORT, other, "themes/fixture.fl")


class CheckRuntime(unittest.TestCase):
    """tools/check-runtime itself: both of C's theme files go through their
    declared rows, not skipped and not compared byte for byte unadorned.
    Needs the oracle tree prepared (tools/oracle --prepare-only)."""

    def test_check_runtime_checks_both_c_theme_files(self):
        if not (ROOT / "target/oracle/sagitta/runtime/themes").is_dir():
            self.fail("no prepared oracle tree: run tools/oracle --prepare-only first")
        run = subprocess.run(["sh", "tools/check-runtime"], cwd=ROOT, capture_output=True, text=True,
                             env=dict(os.environ, SHELL="/bin/sh"))
        out = run.stdout + run.stderr
        self.assertEqual(run.returncode, 0, out[-2000:])
        for name in ("themes/quiver-dark.fl", "themes/quiver-light.fl"):
            self.assertIn("PASS runtime-theme-delta " + name, out)

if __name__ == "__main__":
    unittest.main()
