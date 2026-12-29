#!/usr/bin/env python3
"""Did the run come to its end? Asked before any check, with labkit's completion rule.

    run_end.py RUN_JSON EVIDENCE_LOG     prints `run-completes: PASS|FAIL <detail>` or `VOID: ...`

RUN_JSON is what run_renode.py wrote about the Renode process, EVIDENCE_LOG the
bus controller's USART2 log. Exit 0 when the run may be judged, 1 when the firmware ended it, 3
when the bench did (void).

The bus controller prints its plan line before it listens to the flight computer and its end line
20 ms after the last SYNC, at 10.01 s of its own clock, whether anything answers or not. That clock loses ticks while
long replies arrive, so the run is 10.6 s long. A dead
flight computer therefore completes the run and fails the checks; only frames that keep the bus
controller from its own work, or a simulation that breaks the processor budget, the memory limit or
the limit on what it writes, end it early.
`HALO_EV drops` is not an ending: it counts the evidence lines that were lost.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit import completion  # noqa: E402

CHECK_ID = completion.CHECK_ID
BC_BOOT = r"HALO_EV t=\d+ plan sci=\d+"
BC_END = r"HALO_EV t=\d+ end frames=\d+ "


def load(path: Path) -> dict[str, Any]:
    """The run record. Without a readable one nothing is known, which is the platform's fault."""
    try:
        run = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        run = None
    return run if isinstance(run, dict) else {"exit_code": "unknown (no run record)"}


def judge(run: dict[str, Any], evidence: Path) -> completion.Completion:
    if run.get("memory_exceeded"):
        return completion.Completion("firmware", (
            f"the simulation was stopped: with this firmware it filled {run['memory_limit_mib']:.0f} MiB of memory. "
            "Firmware that sends without end does that: nobody reads the bytes as fast as they come"),
            planned_s=run.get("planned_seconds"))
    if run.get("output_exceeded"):
        return completion.Completion("firmware", (
            f"the simulation was stopped: with this firmware it wrote more than {run['output_limit_mib']:.0f} MiB of log, "
            f"most of it {run['output_exceeded']}. A loop that writes to an address or register the chip does not have "
            "does that (Renode warns about every write), or one that prints without end"),
            planned_s=run.get("planned_seconds"))
    # How far the run had come: every HALO_EV line starts with the bus controller's own clock in
    # microseconds (now_us() in trusted/bc/src/main.c, read when the event happens; nothing a frame
    # of the flight computer carries is printed there). The kit takes the largest. A whole run ends
    # with it at 10.014 s of the 10.6 s plan: 0.585 to 0.586 s before the end in the 58 flown logs
    # that have the end line, 0.610 s when only the last SYNC is there. Hence within_s=0.66.
    trusted = [completion.TrustedLog("bus controller", evidence, boot=BC_BOOT, end=BC_END)]
    if run.get("planned_seconds") is not None:  # a stamp entry needs the planned end (completion.py:146)
        trusted.append(completion.TrustedLog("bus controller clock", evidence, boot=BC_BOOT,
                                             stamp=r"HALO_EV t=(\d+) ", unit_s=1e-6, within_s=0.660))
    return completion.judge(run, trusted)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    ending = judge(load(Path(sys.argv[1])), Path(sys.argv[2]))
    if ending.cause == "platform":
        print(f"VOID: {ending.text}")
        return 3
    print(f"{CHECK_ID}: {'PASS' if ending.complete else 'FAIL'} {ending.text}")
    return 0 if ending.complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
