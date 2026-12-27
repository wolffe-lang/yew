#!/usr/bin/env python3
"""Scheduled profiles, label opt-in, workload preservation and alert wiring.

Bounded: invokes only the planner and reads the workflow. No compiler,
network request, GitHub issue operation or host-dependent clock is used.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
WEEKDAY = "37 9 * * 1-6"
SUNDAY = "37 9 * * 0"
MAC = "macos-latest"
UNIT_TOTAL = len(json.loads((ROOT / "ci/linux-unit-plan.json").read_text())["shards"])
WORKLOAD = {
    # Frozen before changing selection. Step names, comments and warning-only
    # echo lines are not work; commands and step conditions remain covered.
    # The port's two macOS fuzz steps moved unchanged to macos-port-fuzz.
    # The two perf_cmdcomp jobs fetch C yew's tree through fetch_git, which
    # tries a transport failure again; the fetch is otherwise the same.
    'port': '07c95c21e4c36afb39d1eca6378e5385116ff19e20d3021e97e497b373c114b3',
    'unit': '64f495041bda714e834fcc4a52dc6e80af091a30ba733903dbb9cbe0382782b0',
    'macos-unit': 'bdb302d2a0be4f1bf3413df1f2fc80d14940747804c667dbc137cb6532279bea',
    'macos-port-fuzz': '454de068fc489d1b6ef351172533b4d1ad0edef30a070ab16afb69cf0975b017',
    'fuzz': '884b806da8f1e9ef55773472d01bd4030152bd78d379f91f8d2ab7ab08bc4012',
    'checked-cases': 'f3adadf01e5968ba3cae30d5112d1a655836d43306b16b92a4630004b079cb5f',
    'oracle': 'b98addf3ea1da539def5714fa1c8a3f9d2b04ffca6b3cb2ab17281bcc663ac87',
    'oracle-cmdcomp': '0a16f9db4cb3d18827ad0d1899dc9aacc06646dd0033a3d14024074b7e7cd769',
    'macos-cmdcomp': '5b186bd7115b77e0e064d12499f1cdb354d032d9f061550665c819faf844761b',
    'macos-fuzz': 'c1ff06d2382ffadf309a91ac81bb4cd6697f26cd3febf44312522a3fcaf68c26',
    'macos-perf': '116ded90edf06e20869128531e8d9a76e863c6953fb125f6dfcf1e1d0aeeed4e',
}


def block(text, key):
    m = re.search(r"^  " + re.escape(key) + r":\n(.*?)(?=^  [\w-]+:\n|\Z)", text, re.M | re.S)
    if not m:
        raise ValueError("missing job " + key)
    return m[1]


def workload_digest(text, key):
    # Start after steps: job-level selection is intentionally not a workload
    # input. Keep action inputs, run bodies, step conditions, env and limits.
    body = block(text, key).split("    steps:\n", 1)[1]
    lines = []
    for line in body.splitlines():
        clean = line.strip()
        if not clean or clean.startswith("#") or re.match(r"- name:", clean):
            continue
        if clean.startswith('echo "::warning::continue-on-error:'):
            continue
        # A bare name versus a name-less uses action does not change work.
        lines.append(line.rstrip())
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


def plan(event, labels="", profile="", schedule=""):
    drop = {"EVENT", "LABELS", "PROFILE", "SCHEDULE", "LEGS_TOKEN", "LEGS_API_TIMEOUT",
            "GH_TOKEN", "GITHUB_TOKEN", "GITHUB_SHA", "GITHUB_REPOSITORY", "GITHUB_API_URL",
            "GITHUB_SERVER_URL", "GITHUB_STEP_SUMMARY", "GITHUB_EVENT_PATH"}
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env.update(EVENT=event, LABELS=labels, PROFILE=profile, SCHEDULE=schedule)
    result = subprocess.run([sys.executable, str(ROOT / "ci/legs.py"), "--json"],
                            env=env, capture_output=True, text=True)
    data = None
    if result.returncode == 0:
        try:
            data = json.loads(result.stdout)
        except ValueError:
            pass
    return result, data


def full(data):
    return bool(data and len(data.get("matrix_port", [])) == 3
                and len(data.get("matrix_oracle", [])) == 3
                and any(x.get("os") == MAC for x in data["matrix_port"])
                and any(x.get("os") == MAC for x in data["matrix_oracle"])
                and data.get("macos_fuzz") is True and data.get("macos_perf") is True)


def linux_only(data):
    return bool(data and [x.get("os") for x in data.get("matrix_port", [])]
                == ["ubuntu-24.04", "ubuntu-24.04-arm"]
                and [x.get("os") for x in data.get("matrix_oracle", [])]
                == ["ubuntu-24.04", "ubuntu-24.04-arm"]
                and data.get("macos_fuzz") is False and data.get("macos_perf") is False)


def validate(text):
    checks = {}
    nightly_r, nightly = plan("schedule", schedule=WEEKDAY)
    weekly_r, weekly = plan("schedule", schedule=SUNDAY)
    default_r, default = plan("workflow_dispatch")
    full_r, dispatched = plan("workflow_dispatch", profile="full")
    preview_r, preview = plan("workflow_dispatch", profile="nightly")
    ordinary_r, ordinary = plan("pull_request")
    labelled_r, labelled = plan("pull_request", labels="unrelated,full-matrix")
    near_r, near = plan("pull_request", labels="not-full-matrix,full-matrix-extra")
    _, pushed = plan("push")
    lg = block(text, "legs")
    checks["pr-smoke-keeps-linux-gates"] = bool(linux_only(ordinary) and near == ordinary
        and "fromJSON(needs.legs.outputs.matrix_port" in block(text, "port")
        and "fromJSON(needs.legs.outputs.matrix_oracle" in block(text, "oracle")
        and "contains(needs.legs.outputs.matrix_oracle, 'ubuntu-24.04')" in block(text, "oracle-cmdcomp")
        and "tools/run-perf-cmdcomp --build-only" in block(text, "oracle-cmdcomp"))
    checks["pr-smoke-one-unit-one-checked-no-fuzz"] = bool(ordinary
        and ordinary.get("unit_shards") == [1] and ordinary.get("unit_total") == 8
        and ordinary.get("unit_weighted") is False and ordinary.get("checked_shards") == [1]
        and ordinary.get("linux_fuzz") is False)
    checks["pr-smoke-wired-to-job-selection"] = (
        all(f"      {key}: ${{{{ steps.legs.outputs.{key} }}}}" in lg
            for key in ("unit_shards", "unit_total", "unit_weighted", "checked_shards", "linux_fuzz"))
        and "shard: ${{ fromJSON(needs.legs.outputs.unit_shards || '[]') }}" in block(text, "unit")
        and "shard: ${{ fromJSON(needs.legs.outputs.checked_shards || '[]') }}" in block(text, "checked-cases")
        and "    if: ${{ needs.legs.outputs.linux_fuzz == 'true' }}" in block(text, "fuzz"))
    checks["full-linux-fanout-on-label-trunk-schedule-and-dispatch"] = all(
        d and d.get("unit_shards") == list(range(1, UNIT_TOTAL + 1))
        and d.get("unit_total") == UNIT_TOTAL and d.get("unit_weighted") is True
        and d.get("checked_shards") == list(range(1, 17))
        and d.get("linux_fuzz") is True for d in (labelled, pushed, nightly, weekly, default, dispatched, preview))
    checks["trunk-coalesces-pending-without-cancelling-running"] = (
        "  group: ${{ github.event_name == 'pull_request' && format('ci-pr-{0}', github.head_ref) || "
        "github.event_name == 'push' && 'ci-push-trunk' || format('ci-{0}-{1}', github.event_name, github.run_id) }}\n" in text
        and "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n" in text
        and "  push:\n    branches: [trunk]\n" in text)
    checks["nightly-plan-no-hosted-macos"] = linux_only(nightly)
    crons = re.findall(r'^\s+- cron: [\'"]([^\'"]+)[\'"]\s*$', text, re.M)
    checks["weekly-full-restores-macos"] = crons == [WEEKDAY, SUNDAY] and full(weekly)
    checks["full-matrix-restores-macos"] = full(labelled)
    checks["nightly-dispatch-profiles"] = (full(default) and full(dispatched)
                                           and linux_only(preview) and preview == nightly
                                           and dispatched == weekly)
    checks["nightly-full-pr-hard-macos-builds"] = bool(labelled and weekly and labelled["matrix_oracle"] == weekly["matrix_oracle"]
        and any(x.get("os") == MAC for x in labelled["matrix_oracle"])
        and "tools/run-perf-cmdcomp --build-only" in block(text, "macos-cmdcomp"))
    checks["nightly-invalid-profile-refused"] = all(plan("workflow_dispatch", profile=x)[0].returncode == 2
                                                   for x in ("FULL", "typo", "full,nightly"))
    checks["nightly-invalid-schedule-refused"] = all(plan("schedule", schedule=x)[0].returncode == 2
                                                    for x in ("", "37 9 * * *", "37 9 * * 7"))
    checks["nightly-schedule-not-inherited-profile"] = (plan("schedule", profile="full", schedule=WEEKDAY)[1] == nightly
                                                      and plan("schedule", profile="nightly", schedule=SUNDAY)[1] == weekly)
    wanted = ((nightly_r, "schedule", "nightly", "false", "none"),
              (weekly_r, "schedule", "full", "false", "all"),
              (labelled_r, "pull_request", "full", "true", "all"),
              (ordinary_r, "pull_request", "smoke", "false", "smoke"),
              (default_r, "workflow_dispatch", "full", "false", "all"),
              (preview_r, "workflow_dispatch", "nightly", "false", "none"))
    checks["nightly-profile-summary"] = all(
        f"PLAN event={event} profile={profile} label_full_matrix={label} macos={mac}" in r.stderr
        for r, event, profile, label, mac in wanted)
    checks["pr-smoke-summary-names-actual-shards"] = (
        "unit_shards=1 checked_shards=1 fuzz_families=0 " in ordinary_r.stderr)
    checks["nightly-linux-workload-preserved"] = bool(WORKLOAD) and all(
        workload_digest(text, key) == digest for key, digest in WORKLOAD.items())
    alert = block(text, "nightly-red")
    required = {"legs", "port", "unit", "macos-unit", "macos-port-fuzz", "fuzz", "checked-cases", "oracle",
                "oracle-cmdcomp", "macos-cmdcomp", "macos-fuzz", "macos-perf"}
    needs = re.search(r"^    needs: \[([^\]]+)\]$", alert, re.M)
    checks["nightly-failure-alert-wired"] = bool(needs and set(needs[1].split(", ")) == required
        and "    if: ${{ failure() && github.event_name == 'schedule' }}\n" in alert
        and "run: ci/nightly-red.sh" in alert and "      issues: write\n" in alert)
    checks["nightly-noncancelling"] = (
        "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n" in text
        and "format('ci-{0}-{1}', github.event_name, github.run_id)" in text)
    checks["nightly-selector-wiring"] = (
        "SCHEDULE: ${{ github.event.schedule }}" in lg
        and "PROFILE: ${{ inputs.profile }}" in lg
        and "LABELS: ${{ join(github.event.pull_request.labels.*.name, ',') }}" in lg
        and "run: python3 -I ci/nightly-selection-test.py" in lg
        and lg.index("ci/nightly-selection-test.py") < lg.index('run: python3 ci/legs.py --github-output "$GITHUB_OUTPUT"')
        and "types: [opened, synchronize, reopened, labeled, unlabeled]" in text
        and re.search(r"workflow_dispatch:\n    inputs:\n      profile:\n(?: {8}[^\n]*\n)*?        default: full\n", text)
        and "        options: [full, nightly]" in text)
    # Static fan-out coverage supplements actual planner outputs: no Mac
    # unit shard/fuzz family may disappear behind a passing full selector.
    checks["nightly-full-fanout-preserved"] = (
        "shard: [1, 2, 3, 4, 5, 6, 7, 8]" in block(text, "macos-unit")
        and "contains(needs.legs.outputs.matrix_port, 'macos-latest')" in block(text, "macos-unit")
        and "family: [port-shell, port-search]" in block(text, "macos-port-fuzz")
        and "contains(needs.legs.outputs.matrix_port, 'macos-latest')" in block(text, "macos-port-fuzz")
        and "family: [against-c-1, against-c-2, against-c-3, against-c-4]" in block(text, "macos-fuzz")
        and "needs.legs.outputs.macos_fuzz == 'true'" in block(text, "macos-fuzz")
        and "family: [editor, components]" in block(text, "macos-perf")
        and "needs.legs.outputs.macos_perf == 'true'" in block(text, "macos-perf")
        and "family: [port, port-2, against-c-1, against-c-2, against-c-3, against-c-4, against-c-5]" in block(text, "fuzz"))
    return checks


def main():
    try:
        checks = validate((ROOT / ".github/workflows/ci.yml").read_text())
    except (OSError, ValueError, IndexError, KeyError) as e:
        print("FAIL nightly-selection-setup " + str(e))
        return 1
    for name, ok in checks.items():
        print(("PASS " if ok else "FAIL ") + name)
    return int(not all(checks.values()))


if __name__ == "__main__":
    sys.exit(main())
