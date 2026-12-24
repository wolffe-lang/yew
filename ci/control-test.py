#!/usr/bin/env python3
"""The diagnostic accepts a complete two-row red, and refuses partial evidence."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("control", Path(__file__).with_name("control.py"))
C = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(C)

IDENT = {"commit": "a" * 40, "tree": "b" * 40, "run": "1", "attempt": "2"}
FILE = "src/edit_insert_selection_test.lu"
FIRST = f"linux/native/{FILE}#i-extend"
SECOND = f"linux/native/{FILE}#match-case"
PLAN = {"unit-linux-6": {f"linux/native/{FILE}", "linux/native/src/other_test.lu"}}


def row(key, state, code, *failures):
    return {"key": key, "state": state, "exit": code, "failures": list(failures)}


def receipt(*rows, **changes):
    return dict(IDENT, job="unit-linux-6", rows=list(rows)) | changes


FIRST_KEY = f"linux/native/{FILE}"
OTHER_KEY = "linux/native/src/other_test.lu"


class ControlTest(unittest.TestCase):
    def compare(self, expected, *receipts):
        return C.compare(set(expected), PLAN, IDENT, receipts)

    def full(self):
        return receipt(row(FIRST_KEY, "red", 1, FIRST, SECOND), row(OTHER_KEY, "pass", 0))

    def test_exact_two_rows(self):
        self.assertEqual(self.compare([SECOND, FIRST], self.full()), (set(), set(), []))

    def test_both_directions(self):
        missing, extra, errors = self.compare([FIRST, FIRST + "-inert"], self.full())
        self.assertEqual(missing, {FIRST + "-inert"})
        self.assertEqual(extra, {SECOND})
        self.assertEqual(errors, [])

    def test_skip_and_raw_fault_are_not_expected_red(self):
        r = receipt(row(FIRST_KEY, "error", -9), row(OTHER_KEY, "skip", None))
        missing, extra, errors = self.compare([FIRST], r)
        self.assertEqual((missing, extra), ({FIRST}, set()))
        self.assertEqual(len(errors), 2)
        self.assertIn("-9", " ".join(errors))

    def test_invalid_or_partial_records(self):
        for docs in [[], [self.full(), self.full()], [self.full() | {"attempt": "1"}],
                     [self.full() | {"tree": "c" * 40}], [self.full() | {"run": "0"}],
                     [self.full() | {"commit": "c" * 40}],
                     [receipt(row(FIRST_KEY, "red", 1, FIRST, SECOND))],
                     [receipt(row(FIRST_KEY, "red", 1, FIRST, SECOND),
                              row(OTHER_KEY, "pass", 0), row(OTHER_KEY, "pass", 0))],
                     [receipt(row(FIRST_KEY, "red", 0, FIRST), row(OTHER_KEY, "pass", 0))],
                     [receipt(row(FIRST_KEY, "red", 1, FIRST, FIRST), row(OTHER_KEY, "pass", 0))],
                     [receipt(row(FIRST_KEY, "red", 1, OTHER_KEY), row(OTHER_KEY, "pass", 0))]]:
            with self.subTest(docs=docs):
                self.assertTrue(self.compare([FIRST, SECOND], *docs)[2])

    def test_input_does_not_accept_invalid_or_duplicate_entries(self):
        self.assertEqual(C.expected(json.dumps([FIRST, SECOND])), {FIRST, SECOND})
        for bad in ('null', '[42]', '{}', '["$(false)"]', json.dumps([FIRST, FIRST])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                C.expected(bad)

    def test_compile_failure_skips_only_its_execution(self):
        with tempfile.TemporaryDirectory() as d:
            evil = Path(d) / "intentional-no-exe"
            command = [sys.executable, "-c", "raise SystemExit(17)"]
            log = C.Ledger()
            log.call("first-build", command)
            log.call("first-test", [str(evil)], needs=("first-build",))
            log.call("independent", [sys.executable, "-c", "print('independent witness')"])
            self.assertEqual(log.rows["first-build"]["exit"], 17)
            self.assertEqual(log.rows["first-test"]["state"], "skip")
            self.assertIsNone(log.rows["first-test"]["exit"])
            self.assertEqual(log.rows["independent"]["state"], "pass")

    def test_release_distinguishes_a_saved_mismatch_from_a_dead_session(self):
        key = "linux/release/i-wrap"
        good = "FAIL i-wrap expected=b'`X`' actual=b'X' session_ok=True error='' artifacts=/evidence\n"
        end = "editing-row: RED (1 failed)\n"
        self.assertEqual(C.release_outcome(key, 1, good + end), ("red", [key]))
        self.assertEqual(C.release_outcome(key, 1, good.replace("True", "False") + end), ("error", []))
        self.assertEqual(C.release_outcome(key, 1, good), ("error", []))
        self.assertEqual(C.release_outcome(key, 0, "PASS i-wrap\nediting-row: GREEN (0 failed)\n"),
                         ("pass", []))

    def test_release_scope_only_adds_two_builds_and_covers_the_editing_gate(self):
        self.assertEqual(len(C.matrix(False)["include"]), 32)
        self.assertEqual(len(C.matrix(True)["include"]), 34)
        base = C.ROOT / "tools/editing-row"
        listing = subprocess.check_output([sys.executable, "-BI", str(base), "unused", "--list"], text=True)
        expected = set(listing.splitlines())
        saved = {row["name"] for row in json.loads((C.ROOT / "tests/save-as/manifest.json").read_text())}
        expected -= saved | {"book-recording-own-version"}
        expected |= {"save-as-hosted-matrix", "book-recording-hosted-row",
                     "theme16-hosted-matrix", "unit-prompt-hosted-matrix"}
        self.assertEqual(set(C.release_cases()), expected)

    def test_ordinary_run_reads_authentic_pinned_records(self):
        fixtures = Path(__file__).with_name("fixtures")
        # stdout from the real Linux two-row run (7c228c78, run.log 54–56).
        red = (fixtures / "wolf-test-0.2.42-selection-red.jsonl").read_text()
        names = ("i-extend", "i-collapse", "i-touch", "i-type", "i-newline", "i-erase",
                 "i-wrap", "i-tab", "i-dedent", "i-copy", "i-cut", "i-paste", "i-comment",
                 "i-delete-lines", "i-move-lines", "match-seed", "match-next", "match-skip",
                 "match-binding", "match-all", "match-case", "match-isolate", "match-undo", "match-record")
        key = f"linux/wolf-test/{FILE}"
        self.assertEqual(C.ordinary_outcome(key, 1, red, names),
                         ("red", [key + "#i-extend", key + "#match-case"]))
        self.assertEqual(C.ordinary_outcome(key, 1, red.replace('"status":"fail"', '"status":"failed"'), names),
                         ("error", []))
        self.assertEqual(C.ordinary_outcome(key, 1, red.replace('exit(1) [native]', 'trap(assert)'), names),
                         ("error", []))
        self.assertEqual(C.ordinary_outcome(key, 1, red, names[:-1]), ("error", []))
        # A standalone `fn main() { print("smoke: PASS") }`, run with the
        # same pin and --no-native-fallback. This is not a yew test result.
        green = (fixtures / "wolf-test-0.2.42-smoke-pass.jsonl").read_text()
        smoke = "macos/wolf-test/ci/fixtures/control_pass_smoke.lu"
        self.assertEqual(C.ordinary_outcome(smoke, 0, green, ("smoke",)), ("pass", []))
        self.assertEqual(C.ordinary_outcome(smoke, 0, green.replace('"status":"pass"', '"status":"passed"'), ("smoke",)),
                         ("error", []))

    def test_checked_inventory_includes_each_strict_component_exactly_once(self):
        source = '''fn case_name(i: int) -> str {
    match i {
        0 => "test-a",
        1 => "test-b",
        2 => "test-a-extra",
        _ => "",
    }
}
fn subcases(i: int) -> int {
    match i {
        0 => 2,
        _ => 1,
    }
}
fn checked_route(i: int) -> (int, int) {
    match i {
        2 => (0, 1),
        _ => (i, 0),
    }
}
for i in 0..2 { ok = run(i, false) && ok }
'''
        self.assertEqual(C.selection_inventory(source, checked=False), ("test-a", "test-b"))
        self.assertEqual(C.selection_inventory(source, checked=True), ("test-a", "test-b", "test-a-extra"))
        with self.assertRaises(ValueError):
            C.selection_inventory(source.replace("2 => (0, 1)", "2 => (1, 0)"), checked=True)
        extra = source.replace('        2 => "test-a-extra",',
                               '        2 => "test-a-extra",\n        3 => "test-loader",')
        strict = extra + 'fn strict_extra(i: int) -> bool {\n    match i {\n        3 => loader(),\n        _ => false,\n    }\n}\n'
        self.assertEqual(C.selection_inventory(strict, checked=False), ("test-a", "test-b"))
        self.assertEqual(C.selection_inventory(strict, checked=True),
                         ("test-a", "test-b", "test-a-extra", "test-loader"))
        with self.assertRaises(ValueError):
            C.selection_inventory(extra, checked=True)
        with self.assertRaises(ValueError):
            C.selection_inventory(strict.replace("3 => loader()", "2 => loader()"), checked=True)

    def test_anchor_named_results_and_completion(self):
        inventory = ("i-extend", "i-collapse", "match-case")
        output = "FAIL i-extend: RED\ni-collapse: PASS\nFAIL match-case: RED\n"
        self.assertEqual(C.unit_outcome(FIRST_KEY, 1, output, inventory),
                         ("red", [FIRST, SECOND]))
        for code, out in [(1, output.split("\n", 1)[0]), (0, output), (17, output),
                          (1, output + "match-case: PASS\n")]:
            with self.subTest(rc=code, out=out):
                self.assertEqual(C.unit_outcome(FIRST_KEY, code, out, inventory), ("error", []))


class ControlExitTest(unittest.TestCase):
    """Exercise the same compare command and artifact layout as the workflow."""

    def rehearsal(self, expected, *, actual=True, omit=False):
        adapter = C.adapter()
        roster = {job['job']: C.job_plan(job['job'], adapter)
                  for job in C.matrix(False)['include']}
        job, needle = min((job, leaf) for job, leaves in roster.items()
                          for leaf in leaves if '/native/' in leaf)
        red = needle + '#fixture-assertion'
        identity = C.identity()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, leaves in roster.items():
                if omit and name == job:
                    continue
                folder = root / f"control-{identity['attempt']}-{name}"
                folder.mkdir()
                records = [row(leaf, 'red', 1, red) if actual and name == job and leaf == needle
                           else row(leaf, 'pass', 0) for leaf in sorted(leaves)]
                (folder / 'receipt.json').write_text(json.dumps(dict(identity, job=name, rows=records)))
            env = dict(os.environ, YEW_CONTROL_EXPECTED=json.dumps([red] if expected else []),
                       YEW_CONTROL_RECORD_STATUS='success')
            result = subprocess.run([sys.executable, '-BI', 'ci/control.py', 'compare', str(root)],
                                    cwd=C.ROOT, env=env, capture_output=True, text=True, timeout=30)
        return result, red

    def test_exact_set_exits_zero(self):
        result, _ = self.rehearsal(True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('control: EXACT; 32/32 receipts', result.stdout)

    def test_extra_only_exits_nonzero(self):
        result, red = self.rehearsal(False)
        self.assertIn('Missing failures (0):', result.stdout)
        self.assertIn(f'Unexpected failures (1):\n  {red}', result.stdout)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_missing_only_exits_nonzero(self):
        result, red = self.rehearsal(True, actual=False)
        self.assertIn(f'Missing failures (1):\n  {red}', result.stdout)
        self.assertIn('Unexpected failures (0):', result.stdout)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_missing_receipt_exits_nonzero(self):
        result, _ = self.rehearsal(False, actual=False, omit=True)
        self.assertIn('ERROR missing receipt:', result.stdout)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
