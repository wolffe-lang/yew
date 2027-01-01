#!/usr/bin/env python3
"""Bound concurrent jobs in CI without changing which leaves the planner selects."""
import itertools
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS = {
    "legs", "port", "unit", "macos-unit", "macos-port-fuzz", "fuzz", "checked-cases",
    "oracle", "oracle-cmdcomp", "macos-cmdcomp", "macos-fuzz", "macos-perf", "macos-smoke",
    "nightly-red",
}
# The existing planner/selector tests verify these jobs are absent in a smoke plan
# and that the smoke job is absent in all other plans. Treat the remaining jobs
# in each plan as potentially selected, without assuming any relative timings.
FULL_ONLY = {"macos-unit", "macos-port-fuzz", "macos-cmdcomp", "macos-fuzz", "macos-perf", "nightly-red"}


def peak(bodies, selected):
    direct = {}
    weight = {}
    for name, body in bodies.items():
        needs = re.search(r"^    needs: (\[[a-z, -]+\]|[a-z-]+)$", body, re.M)
        direct[name] = set(needs[1].strip("[]").split(", ")) if needs else set()
        if re.search(r"^      matrix:\s*$", body, re.M):
            cap = re.search(r"^      max-parallel: ([1-9][0-9]*)$", body, re.M)
            if not cap:
                raise ValueError(f"{name} has no literal matrix cap")
            weight[name] = int(cap[1])
        else:
            weight[name] = 1
    def ancestors(name, seen=()):
        if name in seen or name not in direct:
            raise ValueError(f"invalid dependency at {name}")
        return direct[name].union(*(ancestors(dep, seen + (name,)) for dep in direct[name]))
    before = {name: ancestors(name) for name in bodies}
    # Jobs linked by a dependency cannot overlap, even if some jobs are
    # skipped. Count each antichain at the sum of its configured matrix caps.
    worst = (0, ())
    ordered = sorted(selected)
    for size in range(1, len(ordered) + 1):
        for names in itertools.combinations(ordered, size):
            if any(a in before[b] or b in before[a] for a, b in itertools.combinations(names, 2)):
                continue
            worst = max(worst, (sum(weight[name] for name in names), names))
    return worst


def main():
    body = (ROOT / ".github/workflows/ci.yml").read_text().split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([a-z][a-z0-9-]*):\n", body, flags=re.M)
    jobs = dict(zip(parts[1::2], parts[2::2]))
    try:
        if set(jobs) != JOBS or len(jobs) * 2 + 1 != len(parts):
            raise ValueError("workflow job inventory changed")
        full = peak(jobs, JOBS - {"macos-smoke"})
        smoke = peak(jobs, JOBS - FULL_ONLY)
        for profile, (runners, names) in (("full", full), ("smoke", smoke)):
            if runners > 10:
                raise ValueError(f"{profile} allows {runners} runners: {', '.join(names)}")
    except ValueError as err:
        print(f"FAIL ci-runner-budget {err}")
        return 1
    print(f"PASS ci-runner-budget full={full[0]} smoke={smoke[0]}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
