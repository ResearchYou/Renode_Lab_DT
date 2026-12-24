#!/usr/bin/env python3
"""Write /workspace/output/results.json and report.html from the verdict documents of a run.

    lab_results.py --output /workspace/output --checks checks.json --native native.json \
        [--truth truth.json] [--build-log build.log] [--run-dir DIR] [--run-log LOG]
    lab_results.py --output /workspace/output --build-failed [--native native.json] ...
    lab_results.py --output /workspace/output --void "what the platform could not do" ...

checks.json is check_core.py's verdict document (seven checks, or the reason why the run is
void); native.json is run_station.sh's record of the host suite. No verdict is read from a log
the firmware or its build can write to. A check without a verdict is never counted as failed:
the run is void. Exit status: 0 pass, 1 fail, 3 void.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from pathlib import Path
from typing import Any

# LABKIT_DIR is for the tests on a machine without /opt/labkit
sys.path.insert(0, os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit import Results  # noqa: E402

SCENARIO_ID = "quakenet"
SCENARIO_TITLE = "QuakeNet: earthquake early warning for Bucharest"
VARIANT = "core"

# id -> (group, weight, title, hint); docs/SCENARIO.md section 7.
CHECKS: dict[str, tuple[str, int, str, str]] = {
    "native-tests": (
        "build", 1, "The host suite passes on your quakenet.c",
        "Run it yourself: cd firmware/tests && make."),
    "build": ("build", 1, "The station firmware builds for stm32f4_disco", ""),
    "heartbeat-rate": (
        "functional", 1, "Every station sends a HEARTBEAT in every 10th superframe, to the end",
        "See serve_slot in src/main.c: a PICK due in the same superframe does not move it."),
    "sync-accuracy": (
        "timing", 3, "Every HEARTBEAT time is within 2 ms of network time, also without beacons",
        "Offset and drift: see qn_sync_on_beacon and qn_sync_net_now in src/quakenet.c."),
    "tdma-discipline": (
        "timing", 3, "Every station frame is intact and its air time stays inside its own slot",
        "See serve_slot in src/main.c and TDMA timing in the statement."),
    "pick-accuracy": (
        "functional", 3, "Every working station reports its P arrival within 100 ms, within 2 s",
        "The rule is in TODO 3 of the statement: see qn_detector_step in src/quakenet.c."),
    "no-false-pick": (
        "robustness", 2, "No PICK without a P arrival, none from the dead sensor, one per event",
        "See qn_detector_step in src/quakenet.c: confirmation, and what a flat line gives."),
    "sensor-health": (
        "robustness", 1, "The dead sensor is reported within 10 s, no other; the noise RMS is right",
        "See qn_health_step in src/quakenet.c."),
    "retransmit": (
        "robustness", 1, "A PICK without an ACK is repeated, at most 3 times, with the same seq",
        "See qn_retx_on_sent and qn_retx_on_ack in src/quakenet.c."),
}
RUN_CHECKS = tuple(i for i in CHECKS if i not in ("native-tests", "build"))
# What the untouched starter passes: predicted from the validator, to be measured on the image.
STARTER_BASELINE = ("build", "no-false-pick")
STATION_LOGS = tuple(f"n{k}.log" for k in (7, 1, 2, 3, 4, 5, 6))


def read_json(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def add_check(results: Results, check_id: str, passed: bool | None, detail: str) -> None:
    group, weight, title, hint = CHECKS[check_id]
    results.check(check_id, title, passed, group=group, weight=weight, required=True,
                  detail=detail, hint=hint)


def add_native(results: Results, doc: dict[str, Any] | None) -> None:
    if doc is None or not isinstance(doc.get("passed"), bool):
        add_check(results, "native-tests", None, "no record of the host suite")
    else:
        add_check(results, "native-tests", doc["passed"], str(doc.get("detail", "")))


def add_run_checks(results: Results, doc: dict[str, Any] | None) -> None:
    void = {"text": "the validator left no verdict"} if doc is None else doc.get("void")
    found = {} if doc is None else {c.get("id"): c for c in doc.get("checks", [])}
    if not void:
        missing = [i for i in RUN_CHECKS if not isinstance(found.get(i, {}).get("passed"), bool)]
        if missing:
            void = {"text": f"the validator gave no verdict on {', '.join(missing)}"}
    for check_id in RUN_CHECKS:
        if void:
            add_check(results, check_id, None, "not judged")
        else:
            add_check(results, check_id, found[check_id]["passed"], str(found[check_id]["detail"]))
    if void:
        results.infrastructure_error(void["text"], t=void.get("t"), events=void.get("events"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("/workspace/output"))
    parser.add_argument("--checks", type=Path)
    parser.add_argument("--native", type=Path)
    parser.add_argument("--truth", type=Path)
    parser.add_argument("--run-log", type=Path)
    parser.add_argument("--build-log", type=Path)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--build-failed", action="store_true")
    parser.add_argument("--void", metavar="TEXT")
    args = parser.parse_args()

    build_log = args.build_log if args.build_log and args.build_log.is_file() else None
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=VARIANT)
    results.baseline(STARTER_BASELINE)
    truth = read_json(args.truth) or {}

    with contextlib.redirect_stdout(sys.stderr):
        results.build(not args.build_failed, log_path=build_log)
        results.run_info(virtual_seconds=truth.get("seconds"),
                         seed=truth.get("run", {}).get("seed"),
                         dead_station=truth.get("dead_station"))
        if args.void is not None:
            add_run_checks(results, {"void": {"text": args.void}, "checks": []})
        elif args.build_failed:
            add_native(results, read_json(args.native))
            add_check(results, "build", False, "see the compiler errors in the build log")
            for check_id in RUN_CHECKS:
                add_check(results, check_id, False, "not run: the firmware build failed")
        else:
            add_native(results, read_json(args.native))
            add_check(results, "build", True, "station ELF built")
            add_run_checks(results, read_json(args.checks))
        for name in STATION_LOGS if args.run_dir is not None else ():
            if (args.run_dir / name).is_file():
                results.log(name, args.run_dir / name)
        if args.run_log is not None and args.run_log.is_file():
            results.log("run output", args.run_log)
        if build_log is not None:
            results.log("build.log", build_log)
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())
