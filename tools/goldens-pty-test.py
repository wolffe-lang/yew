#!/usr/bin/env python3
"""Controls for explicit PTY divergence routing, identity and visibility."""
import contextlib
import hashlib
import io
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("goldens_pty", Path(__file__).with_name("goldens-pty.py"))
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)

PROJECT = Path(__file__).resolve().parents[1]

class Divergences(unittest.TestCase):
    def setUp(self):
        target = PROJECT / "target"
        target.mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="divergence-test-", dir=target)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        harness.ROOT = self.root
        self.tree = self.root / "oracle"
        for d in ("tests/pty/goldens", "build", ".docs"):
            (self.tree / d).mkdir(parents=True)
        (self.tree / "tests/pty/registry.c").write_text(" C(plain, x)\n C(ruled, y)\n")
        self.cgold = self.tree / "tests/pty/goldens/ruled.golden"
        self.cgold.write_text("C snapshot\n")
        (self.tree / "tests/pty/goldens/plain.golden").write_text("plain\n")
        self.expected = self.root / "tests/divergences/ruled.golden"
        self.expected.parent.mkdir(parents=True)
        self.expected.write_text("port snapshot\n")
        self.listing = self.root / "divergences.txt"
        self.row = "ruled\truling #135\ttests/divergences/ruled.golden\t" + hashlib.sha256(self.cgold.read_bytes()).hexdigest() + "\n"
        self.listing.write_text(self.row)

    def test_ctrl_shift_modifier_is_scoped_to_its_original_golden(self):
        case = harness.CTRL_MENU_CASE
        with (self.tree / "tests/pty/registry.c").open("a") as registry:
            registry.write(f" C({case}, x)\n C({case}_control, x)\n")
        path = self.tree / f"tests/pty/goldens/{case}.golden"
        path.write_text("unchanged C frame\n")
        ck = hashlib.sha256(path.read_bytes()).hexdigest()
        calls = []

        def run(cmd, cwd, env):
            calls.append((cwd, env.copy()))
            return type("Result", (), {"returncode": 0})()

        with patch.object(harness, 'CTRL_MENU_SHA256', ck), patch.dict(os.environ, YEW_PTY_CTRL_SHIFT_MENU='stale'), patch.object(harness.subprocess, 'run', side_effect=run), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(harness.run(self.tree, 'port', 'demo', '', set(), self.listing), 0)
            path.write_text("unapproved frame\n")
            with self.assertRaisesRegex(ValueError, f"C golden changed for {case}"):
                harness.run(self.tree, 'port', 'demo', case, set(), self.listing)
        adapted = [(cwd, env) for cwd, env in calls if 'YEW_PTY_CTRL_SHIFT_MENU' in env]
        self.assertEqual(len(adapted), 1)
        cwd, env = adapted[0]
        self.assertEqual(cwd, self.tree)
        self.assertEqual(env['YEW_PTY_FILTER'], case)
        self.assertEqual(env['YEW_PTY_EXCLUDE'], case+'_control')
        self.assertEqual(env['YEW_PTY_CTRL_SHIFT_MENU'], '1')
        self.assertIn(case, calls[0][1]['YEW_PTY_EXCLUDE'])

    def test_routing_is_named_and_oracle_unchanged(self):
        calls = []
        def run(cmd, cwd, env):
            calls.append((cwd, dict(env)))
            path = cwd / "tests/pty/goldens/ruled.golden"
            self.assertEqual(path.read_text(), "C snapshot\n" if cwd == self.tree else "port snapshot\n")
            self.assertNotIn("YEW_PTY_UPDATE", env)
            return type("Result", (), {"returncode": 0})()
        output = io.StringIO()
        with patch.object(harness.subprocess, "run", side_effect=run), patch.dict(os.environ, YEW_PTY_UPDATE="1"), contextlib.redirect_stdout(output):
            self.assertEqual(harness.run(self.tree, "port", "demo", "", set(), self.listing), 0)
        self.assertIn("DIVERGES (ruling #135) ruled", output.getvalue())
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], self.tree)
        self.assertIn("ruled", calls[0][1]["YEW_PTY_EXCLUDE"])
        self.assertEqual(calls[1][1]["YEW_PTY_FILTER"], "ruled")
        self.assertEqual(self.cgold.read_text(), "C snapshot\n")

    def test_plain_prose_authorization_is_preserved(self):
        reason = "approved: Keep 16-colour selection visible."
        self.listing.write_text(self.row.replace("ruling #135", reason))
        names, rows = harness.entries(self.tree, self.listing)
        self.assertIn("ruled", names)
        self.assertEqual(rows["ruled"][0], reason)
        self.assertEqual(rows["ruled"][1], self.expected)

    def test_root_alias_returns_canonical_snapshot(self):
        alias = self.root / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with patch.object(harness, "ROOT", alias):
            _, rows = harness.entries(self.tree, self.listing)
        self.assertEqual(rows["ruled"][1], self.expected.resolve())

    def test_empty_or_control_character_authorization_is_refused(self):
        for reason in ("approved:", "approved: ", "approved:    ", "approved: hidden\x01reason"):
            with self.subTest(reason=reason):
                self.listing.write_text(self.row.replace("ruling #135", reason))
                with self.assertRaisesRegex(ValueError, "invalid"):
                    harness.entries(self.tree, self.listing)

    def test_changed_c_golden_is_fatal(self):
        self.cgold.write_text("new C rule\n")
        with self.assertRaisesRegex(ValueError, "C golden changed for ruled"):
            harness.entries(self.tree, self.listing)

    def test_unknown_case_is_fatal(self):
        self.listing.write_text(self.row.replace("ruled\t", "typo\t", 1))
        with self.assertRaisesRegex(ValueError, "invalid/duplicate"):
            harness.entries(self.tree, self.listing)

    def test_duplicate_is_fatal(self):
        self.listing.write_text(self.row * 2)
        with self.assertRaisesRegex(ValueError, "invalid/duplicate"):
            harness.entries(self.tree, self.listing)

    def test_snapshot_must_belong_to_port_divergences(self):
        self.listing.write_text(self.row.replace("tests/divergences/ruled.golden", "oracle/tests/pty/goldens/ruled.golden"))
        with self.assertRaisesRegex(ValueError, "invalid port snapshot"):
            harness.entries(self.tree, self.listing)

    def test_case_names_holding_a_divergent_name_still_run_exactly_once(self):
        # `ruled_ascii` holds `ruled`. Listed as a divergence, `ruled` must not
        # swallow `ruled_ascii` from the plain run; listed itself,
        # `ruled_ascii` must not be excluded by the name `ruled`.
        (self.tree / "tests/pty/registry.c").write_text(" C(plain, x)\n C(ruled, y)\n C(ruled_ascii, z)\n")
        ascii_gold = self.tree / "tests/pty/goldens/ruled_ascii.golden"
        ascii_gold.write_text("C ascii\n")
        for listed in (["ruled"], ["ruled_ascii"]):
            with self.subTest(listed=listed):
                rows = ""
                for name in listed:
                    snap = self.root / f"tests/divergences/{name}.golden"
                    snap.write_text("port snapshot\n")
                    gold = self.tree / f"tests/pty/goldens/{name}.golden"
                    rows += f"{name}\truling #135\ttests/divergences/{name}.golden\t" + hashlib.sha256(gold.read_bytes()).hexdigest() + "\n"
                self.listing.write_text(rows)
                calls = []
                def run(cmd, cwd, env):
                    calls.append((cwd, dict(env)))
                    return type("Result", (), {"returncode": 0})()
                with patch.object(harness.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(harness.run(self.tree, "port", "demo", "", set(), self.listing), 0)
                def runs(case, env):
                    keep = env.get("YEW_PTY_FILTER", "")
                    drop = [x for x in env.get("YEW_PTY_EXCLUDE", "").split(",") if x]
                    return keep in case and not any(x in case for x in drop)
                for case in ("plain", "ruled", "ruled_ascii"):
                    self.assertEqual(sum(runs(case, env) for _, env in calls), 1, f"{case} under {listed}")

    def test_a_case_run_alone_that_holds_a_divergent_name_makes_no_empty_plain_run(self):
        # `tools/goldens --case ruled_ascii` (exclusions: none hold it): the
        # plain run's substring exclusion of `ruled` leaves the C runner no
        # case, which it reports as "filter selected no cases", a red run.
        (self.tree / "tests/pty/registry.c").write_text(" C(plain, x)\n C(ruled, y)\n C(ruled_ascii, z)\n")
        (self.tree / "tests/pty/goldens/ruled_ascii.golden").write_text("C ascii\n")
        names = ("plain", "ruled", "ruled_ascii")
        calls = []
        def run(cmd, cwd, env):
            calls.append(dict(env))
            keep = env.get("YEW_PTY_FILTER", "")
            drop = [x for x in env.get("YEW_PTY_EXCLUDE", "").split(",") if x]
            chosen = [n for n in names if keep in n and not any(x in n for x in drop)]
            return type("Result", (), {"returncode": 0 if chosen else 1})()
        with patch.object(harness.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(harness.run(self.tree, "port", "demo", "ruled_ascii", set(), self.listing), 0)
        self.assertEqual([c["YEW_PTY_FILTER"] for c in calls], ["ruled_ascii"])

    def test_unlisted_failure_stays_red(self):
        with patch.object(harness.subprocess, "run", return_value=type("Result", (), {"returncode": 1})()):
            self.assertEqual(harness.run(self.tree, "port", "demo", "plain", set(), self.listing), 1)

    def named_apart(self):
        """List `s18_menu`, whose C golden is `menu.golden`: a C case names its
        snapshot when it takes it, often apart from its own name
        (`s18_cmdline_completion_menu` takes `cmdline_completion_menu`). The
        port snapshot carries the C golden's file name."""
        (self.tree / "tests/pty/registry.c").write_text(" C(plain, x)\n C(ruled, y)\n C(s18_menu, z)\n")
        gold = self.tree / "tests/pty/goldens/menu.golden"
        gold.write_text("C menu\n")
        snap = self.root / "tests/divergences/menu.golden"
        snap.write_text("port menu\n")
        self.reason = "approved: Show the menu this editor draws."
        self.menu_row = ("s18_menu\t" + self.reason + "\ttests/divergences/menu.golden\t"
                         + hashlib.sha256(gold.read_bytes()).hexdigest() + "\n")
        self.listing.write_text(self.menu_row)
        return gold, snap

    def test_a_case_whose_golden_is_named_apart_compares_with_its_port_snapshot(self):
        gold, snap = self.named_apart()
        _, rows = harness.entries(self.tree, self.listing)
        self.assertEqual(rows["s18_menu"], (self.reason, snap))
        seen = []
        def run(cmd, cwd, env):
            seen.append((cwd, dict(env), (cwd / "tests/pty/goldens/menu.golden").read_text()))
            return type("Result", (), {"returncode": 0})()
        output = io.StringIO()
        with patch.object(harness.subprocess, "run", side_effect=run), contextlib.redirect_stdout(output):
            self.assertEqual(harness.run(self.tree, "port", "demo", "", set(), self.listing), 0)
        plain = [s for s in seen if s[1].get("YEW_PTY_FILTER") == ""]
        listed = [s for s in seen if s[1].get("YEW_PTY_FILTER") == "s18_menu"]
        self.assertEqual(len(plain), 1)
        self.assertEqual(plain[0][0], self.tree)
        self.assertEqual(plain[0][2], "C menu\n")
        self.assertIn("s18_menu", plain[0][1]["YEW_PTY_EXCLUDE"].split(","))
        self.assertEqual(len(listed), 1)
        self.assertNotEqual(listed[0][0], self.tree)
        self.assertEqual(listed[0][2], "port menu\n")
        self.assertIn("DIVERGES (" + self.reason + ") s18_menu", output.getvalue())
        self.assertEqual(gold.read_text(), "C menu\n")

    def test_a_changed_c_golden_named_apart_is_fatal(self):
        gold, _ = self.named_apart()
        gold.write_text("new C menu\n")
        with self.assertRaisesRegex(ValueError, "C golden changed for s18_menu"):
            harness.entries(self.tree, self.listing)

    def test_two_port_snapshots_for_one_c_golden_are_refused(self):
        gold, _ = self.named_apart()
        (self.tree / "tests/pty/registry.c").write_text(" C(plain, x)\n C(s18_menu, z)\n C(s18_menu_again, z)\n")
        other = self.root / "tests/divergences/again/menu.golden"
        other.parent.mkdir()
        other.write_text("another port menu\n")
        self.listing.write_text(self.menu_row + self.menu_row.replace("s18_menu\t", "s18_menu_again\t", 1)
                                .replace("tests/divergences/menu.golden", "tests/divergences/again/menu.golden"))
        with self.assertRaisesRegex(ValueError, "two port snapshots for the C golden menu"):
            harness.entries(self.tree, self.listing)


class ExitDivergences(unittest.TestCase):
    """An approved exit divergence: C's own snapshot comparison runs as is and
    the case then quits through its C helper, with the row's port keys sent
    first by the pinned harness hook (YEW_PTY_EXIT_KEYS)."""

    def setUp(self):
        target = PROJECT / "target"
        target.mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="exit-divergence-test-", dir=target)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        harness.ROOT = self.root
        self.tree = self.root / "oracle"
        for d in ("tests/pty/goldens", "build"):
            (self.tree / d).mkdir(parents=True)
        (self.tree / "tests/pty/registry.c").write_text(" C(plain, x)\n C(exits, y)\n C(exits_wide, z)\n")
        self.cgold = self.tree / "tests/pty/goldens/exits.golden"
        self.cgold.write_text("C frame\n")
        for n in ("plain", "exits_wide"):
            (self.tree / f"tests/pty/goldens/{n}.golden").write_text(n + "\n")
        self.frames = self.root / "divergences.txt"
        self.frames.write_text("")
        self.exits = self.root / "exit-divergences.txt"
        self.reason = "approved: Esc returns to the mode H was entered from (owner ruling on highlight mode)"
        self.row = "exits\t" + self.reason + "\t" + hashlib.sha256(self.cgold.read_bytes()).hexdigest() + "\tesc\n"
        self.exits.write_text(self.row)

    def runner(self, verdicts):
        calls = []
        def run(cmd, cwd, env):
            calls.append((cwd, dict(env)))
            return type("Result", (), {"returncode": verdicts(env)})()
        return calls, run

    def test_listed_case_runs_alone_with_its_keys_in_the_original_tree(self):
        calls, run = self.runner(lambda env: 0)
        output = io.StringIO()
        with patch.object(harness.subprocess, "run", side_effect=run), patch.dict(os.environ, YEW_PTY_EXIT_KEYS="stale"), contextlib.redirect_stdout(output):
            self.assertEqual(harness.run(self.tree, "port", "demo", "", set(), self.frames, self.exits), 0)
        # `exits_wide` holds the name `exits`: the plain run's substring
        # exclusion skips it, so it runs once more alone, keys unset.
        self.assertEqual(len(calls), 3)
        plain = calls[0]
        listed = [c for c in calls if c[1].get("YEW_PTY_FILTER") == "exits"][0]
        wide = [c for c in calls if c[1].get("YEW_PTY_FILTER") == "exits_wide"]
        self.assertEqual(len(wide), 1)
        self.assertEqual(wide[0][0], self.tree)
        self.assertNotIn("YEW_PTY_EXIT_KEYS", wide[0][1])
        self.assertEqual(plain[0], self.tree)
        self.assertNotIn("YEW_PTY_EXIT_KEYS", plain[1])
        self.assertIn("exits", plain[1]["YEW_PTY_EXCLUDE"].split(","))
        self.assertEqual(listed[0], self.tree)
        self.assertEqual(listed[1]["YEW_PTY_FILTER"], "exits")
        self.assertEqual(listed[1]["YEW_PTY_EXIT_KEYS"], "esc")
        self.assertIn("exits_wide", listed[1]["YEW_PTY_EXCLUDE"].split(","))
        self.assertNotIn("YEW_PTY_UPDATE", listed[1])
        self.assertIn("DIVERGES-EXIT case=exits reason=" + self.reason, output.getvalue())
        self.assertEqual(self.cgold.read_text(), "C frame\n")

    def test_a_changed_frame_still_fails(self):
        # C's own comparison runs before the quit: a frame off C's golden is
        # the runner's red, whatever the keys do.
        calls, run = self.runner(lambda env: 1 if env.get("YEW_PTY_FILTER") == "exits" else 0)
        with patch.object(harness.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(harness.run(self.tree, "port", "demo", "exits", set(), self.frames, self.exits), 1)

    def test_port_keys_that_do_not_exit_fail_as_a_timeout(self):
        self.exits.write_text(self.row.replace("\tesc\n", "\tright\n"))
        calls, run = self.runner(lambda env: 1 if env.get("YEW_PTY_EXIT_KEYS") == "right" else 0)
        with patch.object(harness.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(harness.run(self.tree, "port", "demo", "exits", set(), self.frames, self.exits), 1)
        self.assertEqual(calls[-1][1]["YEW_PTY_EXIT_KEYS"], "right")

    def test_unlisted_case_keeps_c_force_quit(self):
        self.exits.write_text("")
        calls, run = self.runner(lambda env: 0)
        with patch.object(harness.subprocess, "run", side_effect=run), patch.dict(os.environ, YEW_PTY_EXIT_KEYS="esc"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(harness.run(self.tree, "port", "demo", "", set(), self.frames, self.exits), 0)
        self.assertEqual(len(calls), 1)
        self.assertNotIn("YEW_PTY_EXIT_KEYS", calls[0][1])

    def test_changed_c_golden_is_fatal(self):
        self.cgold.write_text("new C frame\n")
        with self.assertRaisesRegex(ValueError, "C golden changed for exits"):
            harness.exit_entries(self.tree, self.exits)

    def test_rows_are_refused_when_malformed(self):
        bad = {
            "unknown case": self.row.replace("exits\t", "typo\t", 1),
            "duplicate": self.row * 2,
            "empty reason": self.row.replace(self.reason, "approved: "),
            "no keys": self.row.replace("\tesc\n", "\t\n"),
            "odd keys": self.row.replace("\tesc\n", "\tesc;rm\n"),
            "three fields": self.row.replace("\tesc\n", "\n"),
        }
        for what, text in bad.items():
            with self.subTest(what=what):
                self.exits.write_text(text)
                with self.assertRaises(ValueError):
                    harness.exit_entries(self.tree, self.exits)

    def both(self, frame_reason="approved: Show the frame this editor draws."):
        """List `exits` as a frame divergence too, its port snapshot `port frame`."""
        snap = self.root / "tests/divergences/exits.golden"
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text("port frame\n")
        self.frames.write_text("exits\t" + frame_reason + "\ttests/divergences/exits.golden\t"
                               + hashlib.sha256(self.cgold.read_bytes()).hexdigest() + "\n")
        return frame_reason

    def test_a_case_in_both_tables_runs_alone_in_the_shadow_with_its_keys(self):
        # Its frame is the port's snapshot and its exit the row's keys: one run,
        # in the shadow tree, with both halves named.
        frame_reason = self.both()
        seen = []
        def run(cmd, cwd, env):
            seen.append((cwd, dict(env), (cwd / "tests/pty/goldens/exits.golden").read_text()))
            return type("Result", (), {"returncode": 0})()
        output = io.StringIO()
        with patch.object(harness.subprocess, "run", side_effect=run), patch.dict(os.environ, YEW_PTY_EXIT_KEYS="stale"), contextlib.redirect_stdout(output):
            self.assertEqual(harness.run(self.tree, "port", "demo", "", set(), self.frames, self.exits), 0)
        plain = [s for s in seen if s[1].get("YEW_PTY_FILTER") == ""]
        listed = [s for s in seen if s[1].get("YEW_PTY_FILTER") == "exits"]
        wide = [s for s in seen if s[1].get("YEW_PTY_FILTER") == "exits_wide"]
        self.assertEqual(len(plain), 1)
        self.assertEqual(len(wide), 1)
        self.assertEqual(wide[0][0], self.tree)
        self.assertIn("exits", plain[0][1]["YEW_PTY_EXCLUDE"].split(","))
        self.assertNotIn("YEW_PTY_EXIT_KEYS", plain[0][1])
        self.assertEqual(len(listed), 1)
        cwd, env, golden = listed[0]
        self.assertNotEqual(cwd, self.tree)
        self.assertEqual(golden, "port frame\n")
        self.assertEqual(env["YEW_PTY_EXIT_KEYS"], "esc")
        self.assertIn("exits_wide", env["YEW_PTY_EXCLUDE"].split(","))
        self.assertNotIn("YEW_PTY_UPDATE", env)
        self.assertIn("DIVERGES (" + frame_reason + ") exits", output.getvalue())
        self.assertIn("DIVERGES-EXIT case=exits reason=" + self.reason, output.getvalue())
        self.assertEqual(self.cgold.read_text(), "C frame\n")

    def test_a_case_in_both_tables_fails_when_either_half_diverges(self):
        self.both()
        halves = {
            # The frame half: the snapshot the shadow names is not what it drew.
            "frame": lambda cwd, env: 1 if env.get("YEW_PTY_FILTER") == "exits" and
                (cwd / "tests/pty/goldens/exits.golden").read_text() == "port frame\n" else 0,
            # The exit half: keys that do not leave H time out.
            "exit": lambda cwd, env: 1 if env.get("YEW_PTY_EXIT_KEYS") == "right" else 0,
        }
        for half, verdict in halves.items():
            with self.subTest(half=half):
                if half == "exit":
                    self.exits.write_text(self.row.replace("\tesc\n", "\tright\n"))
                def run(cmd, cwd, env, verdict=verdict):
                    return type("Result", (), {"returncode": verdict(cwd, env)})()
                with patch.object(harness.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(harness.run(self.tree, "port", "demo", "exits", set(), self.frames, self.exits), 1)

    def test_an_exit_case_whose_name_holds_another_case_name_still_runs(self):
        # The C runner's YEW_PTY_EXCLUDE matches substrings: excluding `exits`
        # would skip `exits_wide` itself.
        wide_gold = self.tree / "tests/pty/goldens/exits_wide.golden"
        self.exits.write_text("exits_wide\t" + self.reason + "\t"
                              + hashlib.sha256(wide_gold.read_bytes()).hexdigest() + "\tesc\n")
        calls, run = self.runner(lambda env: 0)
        with patch.object(harness.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(harness.run(self.tree, "port", "demo", "", set(), self.frames, self.exits), 0)
        wide = [c for c in calls if c[1].get("YEW_PTY_FILTER") == "exits_wide"]
        self.assertEqual(len(wide), 1)
        self.assertFalse([x for x in wide[0][1]["YEW_PTY_EXCLUDE"].split(",") if x and x in "exits_wide"])
        self.assertEqual(wide[0][1]["YEW_PTY_EXIT_KEYS"], "esc")

    def test_the_checked_in_table_names_the_one_approved_exit(self):
        listing = PROJECT / "tools/goldens-exit-divergences.txt"
        rows = [l.split("\t") for l in listing.read_text().splitlines() if l.strip() and not l.startswith("#")]
        self.assertEqual([r[0] for r in rows], ["s17_h_c_extends_by_character"])
        self.assertEqual(rows[0][1], "approved: Esc returns to the mode H was entered from (owner ruling on highlight mode)")
        self.assertEqual(rows[0][3], "esc")

if __name__ == "__main__": unittest.main()
