#!/usr/bin/env python3
"""Run three interleaved native completion samples without timing compilation."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

base_binary, final_binary, fixture, output = map(Path, sys.argv[1:5])
output.mkdir(parents=True, exist_ok=True)
fixture.mkdir(parents=True, exist_ok=True)
for i in range(256):
    (fixture / f"entry{i:05d}").touch()
home = output / "home"
for name in ["tmp", "config", "state", "cache", "bin"]:
    (home / name).mkdir(parents=True, exist_ok=True)
(home / "bin/yew").write_text("#!/bin/sh\nexit 0\n")
(home / "bin/yew").chmod(0o755)
env = dict(PATH=str(home / "bin") + ":/usr/bin:/bin", HOME=str(home), SHELL="/bin/sh",
           TMPDIR=str(home / "tmp"), XDG_CONFIG_HOME=str(home / "config"),
           XDG_STATE_HOME=str(home / "state"), XDG_CACHE_HOME=str(home / "cache"),
           YEW_LOG="/dev/null", YEW_RUNTIME_DIR=str(Path.cwd() / "runtime"),
           YEW_CLIPBOARD="none", YEW_OSC52="off", TERM="xterm-256color", LANG="C.UTF-8")

def run(binary, tag, args):
    log = output / (tag + ".log")
    start = time.monotonic_ns()
    pid = os.fork()
    if pid == 0:
        with log.open("wb") as stream:
            os.dup2(stream.fileno(), 1)
            os.dup2(stream.fileno(), 2)
            os.execve(str(binary.resolve()), [str(binary.resolve())] + args, env)
    _, status, usage = os.wait4(pid, 0)
    row = dict(tag=tag, pid=pid, status=os.waitstatus_to_exitcode(status),
               wall_ns=time.monotonic_ns() - start,
               cpu_ns=round((usage.ru_utime + usage.ru_stime) * 1e9),
               peak_rss_bytes=usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024),
               log=str(log), sha256=hashlib.sha256(log.read_bytes()).hexdigest())
    print(json.dumps(row, sort_keys=True), flush=True)
    if row["status"]:
        raise RuntimeError(f"{tag} failed; no timing verdict")
    if tag != "spawn-floor":
        text = log.read_text()
        if text.count("SAMPLE prefix=") != 3 or "PASS commandline-latency checksum=" not in text:
            raise RuntimeError(f"{tag} did not execute every benchmark path")
    return row

rows = [run(Path("/usr/bin/true"), "spawn-floor", [])]
for i in range(3):
    order = [("base", base_binary), ("final", final_binary)]
    if i % 2:
        order.reverse()
    for name, binary in order:
        rows.append(run(binary, f"{name}-{i}", [str(fixture.resolve()), "200"]))
summary = dict(samples=rows, cpu_min_ns={})
for name in ["base", "final"]:
    summary["cpu_min_ns"][name] = min(r["cpu_ns"] for r in rows if r["tag"].startswith(name + "-"))
summary["cpu_ratio_final_over_base"] = summary["cpu_min_ns"]["final"] / summary["cpu_min_ns"]["base"]
summary["scope"] = "common prompt parser/filter/menu/grid paths, not physical PTY latency"
(output / "comparison.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
print(json.dumps(summary, sort_keys=True), flush=True)
