#!/usr/bin/env python3
"""Turn the six QuakeNet core check lines into /workspace/output/results.json and report.html.

    lab_results.py --output /workspace/output --run-log /tmp/qn-run.log \
        [--build-log /workspace/output/build.log] [--run-dir /tmp/qn/run]
    lab_results.py --output /workspace/output --build-failed \
        [--build-log /workspace/output/build.log]

The graded run prints one line per core check from trusted/tools/check_core.py:

    heartbeat-rate: PASS S1=22 S2=22 S3=22 S4=22 S5=22 S6=22

Each line becomes one labkit check whose id is the check name (heartbeat-rate, sync-accuracy,
pick-accuracy, no-false-pick, sensor-health, retransmit) and whose detail is the rest of the
line after PASS/FAIL. A build failure writes results.json with build.ok=false and a
report.html that shows the compiler error lines. Exits 0 only when the build succeeded and
every check passed.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
from labkit import Results  # noqa: E402

SCENARIO_ID = "quakenet"
SCENARIO_TITLE = "QuakeNet: earthquake early warning for Bucharest"
VARIANT = "core"

# id -> (group, weight, title, hint); the six core checks of docs/SCENARIO.md section 7.
CHECKS: dict[str, tuple[str, int, str, str]] = {
    "heartbeat-rate": (
        "functional", 1, "Every station sends one HEARTBEAT per 2 s +- 1 superframe", ""),
    "sync-accuracy": (
        "timing", 3, "HEARTBEAT clock time is within 2 ms (3 ms during F5) for >= 95%",
        "Sync and holdover follow the beacons: see qn_sync_on_beacon and qn_sync_net_now "
        "in src/quakenet.c and docs/hints.md."),
    "pick-accuracy": (
        "functional", 3, "Every working station picks the P arrival within 100 ms",
        "The detector uses the 1-10 Hz band-pass and STA/LTA: see qn_detector_step in "
        "src/quakenet.c and docs/hints.md."),
    "no-false-pick": (
        "robustness", 2, "No PICK before the true P arrival and none from the flat sensor",
        "Re-arm above the noise and ignore the flat-lined sensor: see qn_detector_step "
        "and qn_health_step in src/quakenet.c."),
    "sensor-health": (
        "robustness", 1, "S5 reports bit0 = 0 within 10 s and every other station 1",
        "Set HEARTBEAT status bit0 from the flat-line health check in qn_health_step."),
    "retransmit": (
        "robustness", 1, "F4: S4's collided PICK is retransmitted intact in the next superframe",
        "Queue the frame and repeat its seq when the beacon ACK bit is 0: see "
        "qn_retx_on_sent and qn_retx_on_ack in src/quakenet.c."),
}
ORDER = (
    "heartbeat-rate",
    "sync-accuracy",
    "pick-accuracy",
    "no-false-pick",
    "sensor-health",
    "retransmit",
)
LINE_RE = re.compile(r"^([a-z0-9-]+): (PASS|FAIL)(?: (.*))?$")


def parse_run_log(path: Path) -> dict[str, tuple[bool, str]]:
    found: dict[str, tuple[bool, str]] = {}
    if not path.is_file():
        return found
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = LINE_RE.match(raw.strip())
        if not match:
            continue
        check_id, verdict, detail = match.group(1), match.group(2), match.group(3) or ""
        if check_id not in CHECKS:
            continue
        found.setdefault(check_id, (verdict == "PASS", detail.strip()))
    return found


def add_check(results: Results, check_id: str, passed: bool, detail: str) -> None:
    group, weight, title, hint = CHECKS[check_id]
    results.check(
        check_id, title, passed, group=group, weight=weight, required=True,
        detail=detail, hint=hint,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("/workspace/output"))
    parser.add_argument("--run-log", type=Path, default=None)
    parser.add_argument("--build-log", type=Path, default=None)
    parser.add_argument("--run-dir", type=Path, default=None)
    parser.add_argument("--build-failed", action="store_true")
    args = parser.parse_args()

    build_log = args.build_log if args.build_log and args.build_log.is_file() else None
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=VARIANT)

    # labkit prints [PASS]/[FAIL] lines; keep stdout for the check_core lines.
    with contextlib.redirect_stdout(io.StringIO()):
        if args.build_failed:
            results.build(False, log_path=build_log)
            results.run_info(build_failed=True, seed=1, virtual_seconds=45)
            for check_id in ORDER:
                add_check(results, check_id, False, "not run: firmware build failed")
            if build_log is not None:
                results.log("build.log", build_log)
        else:
            results.build(True, log_path=build_log)
            results.run_info(seed=1, virtual_seconds=45)
            found = parse_run_log(args.run_log) if args.run_log else {}
            for check_id in ORDER:
                if check_id in found:
                    passed, detail = found[check_id]
                else:
                    passed, detail = False, "expected check line not found in run output"
                add_check(results, check_id, passed, detail)
            if args.run_dir is not None:
                for name in ("n7.log", "n1.log", "n2.log", "n3.log", "n4.log", "n5.log", "n6.log"):
                    path = args.run_dir / name
                    if path.is_file():
                        results.log(name, path)
            if args.run_log is not None and args.run_log.is_file():
                results.log("run output", args.run_log)
            if build_log is not None:
                results.log("build.log", build_log)

    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())