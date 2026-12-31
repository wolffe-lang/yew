#!/usr/bin/env python3
"""Manual hosted control evidence. A red assertion is data; a missing run is not."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SELECTION = "src/edit_insert_selection_test.lu"
ROW = re.compile(r"(?:linux|macos)/(?:native|wolf-test|checked|release)/[A-Za-z0-9_./#-]+")


def expected(text):
    rows = json.loads(text)
    if (not isinstance(rows, list) or any(not isinstance(r, str) or not ROW.fullmatch(r)
                                          for r in rows) or len(set(rows)) != len(rows)):
        raise ValueError("expected_failures must be a JSON array of unique literal row IDs")
    return set(rows)


def owns(key, failure):
    prefix = key.split("@", 1)[0]
    return (isinstance(failure, str) and ROW.fullmatch(failure) and
            (failure == prefix if "/release/" in prefix else failure.startswith(prefix + "#")))


def compare(want, plan, ident, receipts):
    actual, seen, errors = set(), set(), []
    for doc in receipts:
        if not isinstance(doc, dict) or not isinstance(doc.get("job"), str):
            errors.append("malformed receipt")
            continue
        job = doc["job"]
        if job not in plan or job in seen:
            errors.append(f"extra/duplicate receipt: {job}")
            continue
        seen.add(job)
        if any(doc.get(k) != value for k, value in ident.items()) or not isinstance(doc.get("rows"), list):
            errors.append(f"wrong identity or malformed rows: {job}")
            continue
        visited = set()
        for row in doc["rows"]:
            if not isinstance(row, dict) or not isinstance(row.get("key"), str):
                errors.append(f"malformed leaf in {job}")
                continue
            key = row["key"]
            if key not in plan[job] or key in visited:
                errors.append(f"extra/duplicate leaf in {job}: {key}")
                continue
            visited.add(key)
            state, raw, failures = row.get("state"), row.get("exit"), row.get("failures")
            if ("exit" not in row or (raw is not None and type(raw) is not int) or
                    not isinstance(failures, list) or any(not owns(key, f) for f in failures) or
                    len(set(failures)) != len(failures) or actual.intersection(failures)):
                errors.append(f"invalid leaf evidence in {job}: {key}")
                continue
            if state in ("red", "error") and failures and raw == (0 if "/checked/" in key else 1):
                actual.update(failures)
            if state == "red" and failures and raw == (0 if "/checked/" in key else 1):
                pass
            elif state == "pass" and raw == 0 and not failures:
                pass
            elif state == "allow" and "/checked/" in key and raw in (0, 1) and not failures:
                pass  # the checked adapter's exact pre-existing refusal ledger
            else:
                errors.append(f"{job}: {key} {state} (raw exit {raw}) {row.get('detail', '')}".rstrip())
        errors.extend(f"missing leaf in {job}: {key}" for key in sorted(plan[job] - visited))
    errors.extend(f"missing receipt: {job}" for job in sorted(plan.keys() - seen))
    return want - actual, actual - want, errors


def named(out, names):
    records = []
    for line in out.splitlines():
        fail = re.fullmatch(r"FAIL ([a-z][a-z0-9-]*): RED", line)
        passed = re.fullmatch(r"([a-z][a-z0-9-]*): PASS", line)
        if fail or passed:
            records.append(((fail or passed)[1], bool(fail)))
    if tuple(name for name, _ in records) != tuple(names):
        return None
    return [name for name, red in records if red]


def unit_outcome(key, rc, output, inventory):
    if any(s in output for s in ("fakeclip is missing", "fakelsp is missing")):
        return "error", []
    if inventory is None:
        return ("pass" if rc == 0 else "error"), []
    failures = named(output, inventory)
    if failures is None or rc != int(bool(failures)):
        return "error", []
    return ("red" if failures else "pass"), [f"{key}#{name}" for name in failures]


def ordinary_outcome(key, rc, output, inventory):
    # Capture wolf-test's record, not a fallback's partial prelude or a trap.
    try:
        docs = [json.loads(line) for line in output.splitlines() if line.strip()]
        tests = [d for d in docs if d.get("event") == "test"]
        summaries = [d for d in docs if d.get("event") == "summary"]
        if len(summaries) != 1 or docs[-1] != summaries[0]:
            return "error", []
        summary = summaries[0]
        if any(summary.get(k) != 0 for k in ("rejected", "unsupported", "filtered_out")) or summary.get("stopped_early"):
            return "error", []
        if any(s in output for s in ("fakeclip is missing", "fakelsp is missing")):
            return "error", []
        if inventory is None:
            return ("pass" if rc == 0 and summary.get("passed", 0) > 0 and summary.get("failed") == 0 else "error"), []
        path = key.split("/", 2)[2]
        tests = [d for d in tests if d.get("schema") == "wolf-test/0" and
                 d.get("file") == path and d.get("name") == "main"]
        if len(tests) != 1 or summary.get("failed") != rc or rc not in (0, 1):
            return "error", []
        event = tests[0]
        if (event.get("status") != ("fail" if rc else "pass") or
                event.get("detail") not in (f"exit({rc})", f"exit({rc}) [native]")):
            return "error", []
        return unit_outcome(key, rc, event.get("stdout", ""), inventory)
    except (ValueError, AttributeError, TypeError, IndexError):
        return "error", []


class Ledger:
    def __init__(self):
        self.rows = {}

    def put(self, key, state, rc=None, failures=(), detail=""):
        if key in self.rows:
            raise ValueError(f"duplicate result: {key}")
        self.rows[key] = {"key": key, "state": state, "exit": rc,
                          "failures": list(failures), "detail": detail}
        print(f"control: {key} {state.upper()} exit={rc} {detail}", flush=True)

    def allowed(self, key, needs):
        blocked = [p for p in needs if self.rows[p]["state"] != "pass"]
        if blocked:
            self.put(key, "skip", detail="prerequisite: " + ", ".join(blocked))
        return not blocked

    def call(self, key, command, *, needs=(), env=None, timeout=1800, assess=None):
        if not self.allowed(key, needs):
            return ""
        try:
            out = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, errors="replace", timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as error:
            if isinstance(error, subprocess.TimeoutExpired):
                output = (error.stdout or b"") + b"\n" + (error.stderr or b"")
                for line in output.decode(errors="replace").splitlines():
                    print("| " + line)
            self.put(key, "error", detail=str(error))
            return ""
        # Prefix data lines so subprocess stdout cannot issue Actions commands.
        for line in (out.stdout + "\n" + out.stderr).splitlines():
            print("| " + line)
        result = ("pass" if out.returncode == 0 else "error"), []
        if assess:
            result = assess(key, out.returncode, out.stdout)
        self.put(key, result[0], out.returncode, result[1])
        return out.stdout


def matrix(release):
    jobs = []
    def add(tier, host, runner, minutes, n=None):
        jobs.append({"job": f"{tier}-{host}" + (f"-{n}" if n is not None else ""),
                     "runner": runner, "minutes": minutes})
    for host, runner, minutes in [("linux", "ubuntu-24.04", 175), ("macos", "macos-latest", 195)]:
        for n in range(1, 9):
            add("unit", host, runner, minutes, n)
        if release:
            add("release", host, runner, 160)
    for n in range(1, 17):
        add("checked", "linux", "ubuntu-24.04", 100, n)
    return {"include": jobs}


def unit_files(shard):
    # Same two C-locale glob groups, order and round-robin as tools/check-test.
    paths = sorted(ROOT.glob("src/*/*_test.lu")) + sorted(ROOT.glob("src/*_test.lu"))
    return [str(p.relative_to(ROOT)) for p in paths if p.is_file()][shard - 1::8]


def adapter():
    return runpy.run_path(str(ROOT / "tools/check-test-cases"))


def selection_inventory(source, *, checked=False):
    split = "fn checked_route(" in source
    pattern = (r"fn case_name\(i: int\) -> str \{\s*match i \{([^}]*)\}" if split
               else r"let name = match i \{([^}]*)\}")
    block = re.search(pattern, source)
    rows = re.findall(r'^\s*(\d+) => "([a-z][a-z0-9-]*)",$', block[1], re.M) if block else []
    names = tuple(name for _, name in rows)
    if (not rows or [int(n) for n, _ in rows] != list(range(len(rows))) or
            len(set(names)) != len(names)):
        raise ValueError(f"invalid named assertion inventory: {SELECTION}")
    if not split:
        return names
    native = re.search(r"for i in 0\.\.(\d+) \{ ok = run\(i, false\)", source)
    counts = re.search(r"fn subcases\(i: int\) -> int \{\s*match i \{([^}]*)\}", source)
    route = re.search(r"fn checked_route\(i: int\) -> \(int, int\) \{\s*match i \{([^}]*)\}", source)
    if not native or not counts or not route:
        raise ValueError(f"invalid selection subcase routing: {SELECTION}")
    n = int(native[1])
    parts = dict((int(i), int(count)) for i, count in re.findall(r"(\d+) => (\d+),", counts[1]))
    routes = [(int(i), int(case), int(part)) for i, case, part in
              re.findall(r"(\d+) => \((\d+), (\d+)\),", route[1])]
    wanted = {(i, k) for i in range(n) for k in range(1, parts.get(i, 1))}
    shared_end = n + len(wanted)
    extra = re.search(r"fn strict_extra\(i: int\) -> bool \{\s*match i \{([^}]*)\}", source)
    extra_ids = [int(i) for i in re.findall(r"^\s*(\d+) =>", extra[1], re.M)] if extra else []
    if (shared_end > len(names) or
            [i for i, _, _ in routes] != list(range(n, shared_end)) or
            extra_ids != list(range(shared_end, len(names))) or
            len(wanted) != len(routes) or wanted != {(c, k) for _, c, k in routes} or
            any(i >= n or count < 2 for i, count in parts.items())):
        raise ValueError(f"selection subcases do not partition the native assertions: {SELECTION}")
    return names if checked else names[:n]


def selection_names(*, checked=False):
    path = ROOT / SELECTION
    return selection_inventory(path.read_text(), checked=checked) if path.is_file() else None


def checked_items(shard, a):
    files, _ = a["table"]()
    return a["pick"](a["plan"](files), shard, 16)


def checked_key(item):
    path, var, _, case, _, _ = item
    return f"linux/checked/{path}@{var}={case}"


def job_plan(job, a):
    lane, host, *shard = job.split("-")
    keys = {"toolchain"}
    if lane == "unit":
        keys.update({"resolve-toolchain", "fakeclip", "fakelsp"})
        for path in unit_files(int(shard[0])):
            keys.update(f"{host}/{tier}/{path}" for tier in ("native-build", "native", "wolf-test"))
    elif lane == "checked":
        keys.update({"resolve-toolchain", "fakelsp", "checked-table", "checked-adapter-selftest",
                     "checked-allowance-selftest"})
        keys.update(checked_key(it) for it in checked_items(int(shard[0]), a))
    else:
        keys.update({"oracle", "release-build", "editing-row-selftest", "unit-prompt-observer"})
        keys.update(f"{host}/release/{name}" for name in release_cases())
    return keys


def pin(log, env):
    out = log.call("resolve-toolchain", ["sh", "-c", '. tools/lib-toolchain.sh; rc=$?; '
                   '[ "$rc" -eq 0 ] || exit "$rc"; printf "%s\\n%s\\n" "$WOLF" "$WOLF_STD"'],
                   env=env, needs=("toolchain",))
    if log.rows["resolve-toolchain"]["state"] != "pass":
        return "wolf"
    wolf, std = out.splitlines()
    env["WOLF_STD"] = std
    return wolf


def helper_needs(path, built):
    src = (ROOT / path).read_text().lower()
    return tuple(p for p in built if p in src)


def run_unit(log, host, shard, cc, env, scratch):
    log.call("fakeclip", ["tools/build-fakeclip", "--cc", cc])
    log.call("fakelsp", ["tools/build-fakelsp", "--cc", cc])
    wolf = pin(log, env)
    inventory = selection_names()
    for n, path in enumerate(unit_files(shard)):
        needs = ("resolve-toolchain",) + helper_needs(path, ("fakeclip", "fakelsp"))
        names = inventory if path == SELECTION else None
        checked = scratch / f"checked-{n}"
        checked.mkdir()
        log.call(f"{host}/wolf-test/{path}", [wolf, "test", "--deny-warnings", "--nocapture", "--json", path],
                 env=dict(env, XDG_STATE_HOME=str(checked), YEW_FL_VM_CHECKS="1"), needs=needs,
                 assess=lambda key, rc, out: ordinary_outcome(key, rc, out, names))
        binary, state = scratch / f"unit-{n}", scratch / f"native-{n}"
        state.mkdir()
        build = f"{host}/native-build/{path}"
        log.call(build, [wolf, "build", "--deny-warnings", path, "-o", str(binary)],
                 env=env, needs=("resolve-toolchain",))
        log.call(f"{host}/native/{path}", [str(binary)], env=dict(env, XDG_STATE_HOME=str(state)),
                 needs=(build,) + needs, assess=lambda key, rc, out: unit_outcome(key, rc, out, names))


def checked_table(a):
    files, allow = a["table"]()
    listed = {row[0]: row[1] for row in files}
    every = {(path, case) for path, _, _, case, _, past in a["plan"](files) if not past}
    return (len(listed) == len(files) and all(listed.get(p) == v for p, v in a["selector_files"]().items())
            and allow.keys() <= every)


def run_checked(log, shard, cc, env, scratch, a):
    log.call("checked-adapter-selftest", [sys.executable, "-I", "tools/check-test-cases-selftest"])
    log.call("checked-allowance-selftest", [sys.executable, "-I", "tools/test-check-test-cases"])
    log.call("fakelsp", ["tools/build-fakelsp", "--cc", cc])
    wolf = pin(log, env)
    table_ok = checked_table(a)
    names = selection_names(checked=True)
    files, allow = a["table"]()
    if names is not None:
        table_ok = table_ok and any(path == SELECTION and spec == str(len(names)) for path, _, spec in files)
    log.put("checked-table", "pass" if table_ok else "error", int(not table_ok))
    for path, var, spec, case, past, past_end in checked_items(shard, a):
        key = checked_key((path, var, spec, case, past, past_end))
        needs = ("resolve-toolchain",) + helper_needs(path, ("fakelsp",))
        if not log.allowed(key, needs):
            continue
        reason = a["active_reason"](allow.get((path, case)), env) if not past_end else None
        runner = a["run_self_exec"] if reason == "self-exec" else a["run"]
        raw = []
        try:
            verdict, construct, stdout = runner(wolf, dict(env, XDG_STATE_HOME=str(scratch)), path, var, case,
                                                capture=raw.append, timeout=600)
        except (OSError, subprocess.TimeoutExpired) as error:
            log.put(key, "error", detail=str(error))
            continue
        rc = raw[0].returncode
        for line in (raw[0].stdout + "\n" + raw[0].stderr).splitlines():
            print("| " + line)
        state, failures = "error", []
        if reason:
            if rc == (1 if reason == "self-exec" else 0) and a["allowance_matches"](reason, verdict, construct):
                state = "allow"
        elif rc == 0:
            doc = json.loads(raw[0].stdout) if verdict not in ("unreadable", "none") else {}
            recorded = doc.get("protocol") == 1 and doc.get("file") == path and doc.get("phase_reached") == "run"
            if recorded and past_end:
                if verdict == "exit(0)" and not a["CASE_LINE"].search(stdout):
                    state = "pass"
            elif recorded and path == SELECTION and names and case.isdecimal() and int(case) < len(names):
                name = names[int(case)]
                reds = named(stdout, (name,))
                if reds is not None and verdict == f"exit({int(bool(reds))})":
                    state = "red" if reds else "pass"
                    failures = [f"linux/checked/{path}#{r}" for r in reds]
            elif (recorded and path != SELECTION and verdict == "exit(0)" and
                  (past is None or a["CASE_LINE"].search(stdout))):
                state = "pass"
        if any(s in stdout for s in ("fakeclip is missing", "fakelsp is missing")):
            state, failures = "error", []
        log.put(key, state, rc, failures, f"{verdict} {construct}".strip())


def release_cases():
    """Every leaf of the unfiltered editing gate, with only real dependencies."""
    runner = runpy.run_path(str(ROOT / "tools/editing-row"))
    save_rows = json.loads((ROOT / "tests/save-as/manifest.json").read_text())
    save = [arg for row in save_rows for arg in ("--case", row["name"])]
    base = [sys.executable, "-I", "tools/editing-row", "target/release/yew"]
    names = [r[0] for r in runner["CASES"]] + list(runner["DISK_ROWS"])
    names.extend((runner["THEME_PICKER_CASE"], runner["TERMINAL_TITLE_CASE"],
                  runner["UNNAMED_CASE"]))
    cases = {n: (base + ["--case", n], ()) for n in names}
    cases["save-as-hosted-matrix"] = base + save, ()
    cases["book-recording-hosted-row"] = base + ["--case", "book-recording-own-version"], ("oracle",)
    cases["selection-adopted-rows"] = base + ["--case", "selection-adopted-rows"], ()
    cases["theme16-hosted-matrix"] = [sys.executable, "-I", "tests/theme16/matrix.py", "--binary",
                                      str(ROOT / "target/release/yew"), "--out", "target/control-theme"], ()
    cases["unit-prompt-hosted-matrix"] = [sys.executable, "-I", "tests/alt-unit-prompt/matrix.py",
                                          "--binary", str(ROOT / "target/release/yew"), "--runtime",
                                          str(ROOT / "runtime"), "--output", "target/control-prompt",
                                          "--tag", "port"], ("unit-prompt-observer",)
    if len(cases) != len(names) + 5:
        raise ValueError("duplicate release case name")
    return cases


def release_outcome(key, rc, output):
    name = key.rsplit("/", 1)[1]
    if rc == 0 and f"PASS {name}" in output.splitlines() and output.rstrip().endswith("editing-row: GREEN (0 failed)"):
        return "pass", []
    text_failure = rf"^FAIL {re.escape(name)} expected=.* session_ok=True error='' artifacts="
    if rc == 1 and re.search(text_failure, output, re.M) and output.rstrip().endswith("editing-row: RED (1 failed)"):
        return "red", [key]
    return "error", []


def run_release(log, host, cc, env):
    log.call("editing-row-selftest", [sys.executable, "-I", "tools/editing-row", "unused", "--selftest"], env=env)
    log.call("unit-prompt-observer", [sys.executable, "-I", "tests/alt-unit-prompt/test-observer.py"], env=env)
    log.call("oracle", ["tools/oracle", "--cc", cc, "--prepare-only"], env=env)
    log.call("release-build", ["tools/build", "--release"], env=env, needs=("toolchain",), timeout=6900)
    for name, (command, deps) in release_cases().items():
        assess = release_outcome if command[2] == "tools/editing-row" else None
        log.call(f"{host}/release/{name}", command, env=env,
                 needs=("release-build",) + deps, timeout=420, assess=assess)


def identity():
    commit, tree = subprocess.check_output(["git", "rev-parse", "HEAD", "HEAD^{tree}"],
                                           cwd=ROOT, text=True).splitlines()
    if os.environ.get("GITHUB_SHA", commit) != commit:
        raise ValueError("checkout is not the dispatched revision")
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, text=True):
        raise ValueError("control checkout has tracked changes")
    return {"commit": commit, "tree": tree, "run": os.environ.get("GITHUB_RUN_ID", "local"),
            "attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "1")}


def run_job(job, dest):
    ident = identity()
    if job not in {r["job"] for r in matrix(True)["include"]}:
        raise ValueError(f"unknown control job: {job}")
    dest.mkdir(parents=True, exist_ok=True)
    lane, host, *shard = job.split("-")
    log, cc = Ledger(), "clang" if host == "macos" else "gcc"
    (ROOT / "target/tests").mkdir(parents=True, exist_ok=True)
    (ROOT / "target/test-state").mkdir(parents=True, exist_ok=True)
    log.call("toolchain", ["tools/fetch-toolchain"])
    env = dict(os.environ, YEW_ROOT=str(ROOT), YEW_LOG="/dev/null", SHELL="/bin/sh")
    with tempfile.TemporaryDirectory(prefix="yew-control-") as tmp:
        if lane == "unit":
            run_unit(log, host, int(shard[0]), cc, env, Path(tmp))
        elif lane == "checked":
            run_checked(log, int(shard[0]), cc, env, Path(tmp), adapter())
        else:
            run_release(log, host, cc, env)
    (dest / "receipt.json").write_text(json.dumps(dict(ident, job=job, rows=list(log.rows.values())), indent=2) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("plan", "run", "compare"))
    p.add_argument("path", type=Path, nargs="?")
    p.add_argument("--job")
    p.add_argument("--release", action="store_true")
    args = p.parse_intermixed_args()
    if args.command != "plan" and args.path is None:
        p.error("a receipt directory is required")
    if args.command == "run":
        run_job(args.job, args.path)
        return 0
    want = expected(os.environ.get("YEW_CONTROL_EXPECTED", "[]"))
    if not args.release and any("/release/" in r for r in want):
        p.error("a release row requires release scope")
    m = matrix(args.release)
    if args.command == "plan":
        print(json.dumps(m, separators=(",", ":")))
        return 0
    a, ident = adapter(), identity()
    plan = {r["job"]: job_plan(r["job"], a) for r in m["include"]}
    docs = []
    for path in sorted(args.path.glob("*/receipt.json")):
        try:
            doc = json.loads(path.read_text())
            if not isinstance(doc, dict) or path.parent.name != f"control-{ident['attempt']}-{doc.get('job')}":
                raise ValueError("artifact name and job differ")
            docs.append(doc)
        except (OSError, ValueError) as error:
            print(f"ERROR {path}: {error}")
            docs.append(None)
    missing, extra, errors = compare(want, plan, ident, docs)
    if os.environ.get("YEW_CONTROL_RECORD_STATUS", "success") != "success":
        errors.append("at least one recorder job failed or was skipped")
    if not args.release:
        print("Release editing: not run (dispatch scope)")
    print(f"Missing failures ({len(missing)}):")
    for row in sorted(missing):
        print("  " + row)
    print(f"Unexpected failures ({len(extra)}):")
    for row in sorted(extra):
        print("  " + row)
    for error in errors:
        print("ERROR " + error)
    print(f"control: {'RED' if missing or extra or errors else 'EXACT'}; {len(docs)}/{len(plan)} receipts")
    return int(bool(missing or extra or errors))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as error:
        raise SystemExit(f"control: {error}") from error
