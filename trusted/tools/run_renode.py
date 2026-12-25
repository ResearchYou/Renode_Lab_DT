#!/usr/bin/env python3
"""Run Renode on a script under labkit's limits and a memory limit of its own.

    run_renode.py SCRIPT LOG --timeout S --cpu-budget S --memory-mib N --out run.json

labkit.resc.run_renode has a wall clock limit and a processor budget. A flight computer that sends
without end also fills Renode's memory with bytes nobody reads; without a limit the kernel then
kills the whole container and no result is written at all (hc16-end-l2, 2026-12-25). How much memory
Renode needs depends on the firmware and not on the load of the host, so run_end.py counts this limit
like the processor budget: the firmware ended the run.

Renode gets --plain and a standard input that stays open. With --console and standard input at end
of file it spins on the console: a second CPU and more than twice the memory, same evidence.

Exit code: Renode's, 124 at the wall clock limit, 152 at the budget, 137 at the memory limit.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
from pathlib import Path
from typing import Any

sys.path.insert(0, os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit import resc  # noqa: E402

PAGE_MIB = os.sysconf("SC_PAGE_SIZE") / 2**20


def session_memory_mib() -> dict[int, float]:
    """Resident memory of every session a child of ours leads: Renode and what it started."""
    me, leaders, used = os.getpid(), set(), {}
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            fields = Path("/proc", entry, "stat").read_bytes().rpartition(b")")[2].split()
        except OSError:
            continue
        parent, session = int(fields[1]), int(fields[3])
        used[session] = used.get(session, 0.0) + int(fields[21]) * PAGE_MIB
        if parent == me and session == int(entry):
            leaders.add(session)
    return {session: used[session] for session in leaders}


def run(script: Path, log: Path, *, timeout_s: float, cpu_budget_s: float, memory_mib: float,
        renode: str = "renode") -> dict[str, Any]:
    seen = {"peak": 0.0, "exceeded": False}
    done = threading.Event()

    def watch() -> None:
        while not done.wait(0.2):
            for pid, used in session_memory_mib().items():
                seen["peak"] = max(seen["peak"], used)
                if used > memory_mib and not seen["exceeded"]:
                    seen["exceeded"] = True
                    os.killpg(pid, signal.SIGKILL)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        info = resc.run_renode(script, log, timeout_s=timeout_s, cpu_budget_s=cpu_budget_s, renode=renode,
                               args=(*resc.RENODE_ARGS, "--plain"), hold_stdin=True)
    finally:
        done.set()
        watcher.join()
    return {**info, "peak_mib": round(seen["peak"]), "memory_limit_mib": memory_mib,
            "memory_exceeded": seen["exceeded"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("script", type=Path)
    parser.add_argument("log", type=Path)
    parser.add_argument("--timeout", type=float, required=True, metavar="S")
    parser.add_argument("--cpu-budget", type=float, required=True, metavar="S")
    parser.add_argument("--memory-mib", type=float, required=True, metavar="N")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--renode", default="renode")
    args = parser.parse_args()
    info = run(args.script, args.log, timeout_s=args.timeout, cpu_budget_s=args.cpu_budget,
               memory_mib=args.memory_mib, renode=args.renode)
    args.out.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    code = info["exit_code"]
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    raise SystemExit(main())
