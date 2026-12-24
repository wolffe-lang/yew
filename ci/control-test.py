#!/usr/bin/env python3
"""The diagnostic accepts a complete two-row red, and refuses partial evidence."""
import importlib.util
import json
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

    def test_ordinary_run_requires_compiler_status_and_all_named_assertions(self):
        key = f"linux/wolf-test/{FILE}"
        docs = [dict(event="test", file=FILE, name="main", status="failed", detail="exit(1) [native]",
                     stdout="FAIL i-extend: RED\nmatch-case: PASS\n"),
                dict(event="summary", failed=1, rejected=0, unsupported=0, filtered_out=0, stopped_early=False)]
        def check():
            return C.ordinary_outcome(key, 1, "\n".join(map(json.dumps, docs)), ("i-extend", "match-case"))
        self.assertEqual(check(), ("red", [key + "#i-extend"]))
        docs[0]["detail"] = "trap(assert)"
        self.assertEqual(check(), ("error", []))

    def test_anchor_named_results_and_completion(self):
        inventory = ("i-extend", "i-collapse", "match-case")
        output = "FAIL i-extend: RED\ni-collapse: PASS\nFAIL match-case: RED\n"
        self.assertEqual(C.unit_outcome(FIRST_KEY, 1, output, inventory),
                         ("red", [FIRST, SECOND]))
        for code, out in [(1, output.split("\n", 1)[0]), (0, output), (17, output),
                          (1, output + "match-case: PASS\n")]:
            with self.subTest(rc=code, out=out):
                self.assertEqual(C.unit_outcome(FIRST_KEY, code, out, inventory), ("error", []))


if __name__ == "__main__":
    unittest.main()
