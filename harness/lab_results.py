#!/usr/bin/env python3
"""Write /workspace/output/results.json and report.html from validation.json.

    lab_results.py --output /workspace/output

The trusted validator already judged the run and wrote validation.json with one
entry per check. Each entry becomes one labkit check: the id is the lower-case
label with every run of non-alphanumeric characters replaced by `_` (for example
`all_observer_gateways_boot`), the title is the label, and the detail is the
validator's detail. A firmware that did not compile or was refused still gets
results.json (build.ok=false, build log attached) and a report.html that shows the
compiler's or the inspector's message. Exits 0 only when the build succeeded and
every check passed, and 3 when the run is void (labkit 1.5.0): the harness failed,
so the run says nothing about the firmware.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
sys.path.insert(0, "/workspace/scripts")
from labkit import Results  # noqa: E402
from ghosttag_checks import BASELINES, check_id  # noqa: E402

SCENARIO_ID = "nrf52840-swarm-ghosttag-apocalypse"
SCENARIO_TITLE = "GhostTag Apocalypse: offline BLE rescue-tag protocol"
VARIANT = "participant"
SUITE_PREFIX = "[suite] "


def refusal_reason(output: Path) -> str:
    path = output / "protocol-refused.txt"
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace").strip()


def build_log_path(output: Path) -> Path | None:
    for name in ("tag-build.log", "protocol-build.log", "protocol-tests.log", "contract-gate.txt"):
        path = output / name
        if path.is_file():
            return path
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("/workspace/output"))
    args = parser.parse_args()
    output = args.output

    validation = {}
    validation_path = output / "validation.json"
    if validation_path.is_file():
        validation = json.loads(validation_path.read_text(encoding="utf-8", errors="replace"))
    else:
        validation = {"infrastructure_errors": ["the validator wrote no validation.json"]}
    checks = validation.get("checks", [])

    # firmware-built.txt is written once both Zephyr images are linked. A red host
    # suite stops the run before the tag build: the code compiled, so the build is not red.
    stage = str(validation.get("stopped_at") or "")
    build_ok = (output / "firmware-built.txt").is_file() or stage == "host suite"
    log_path = build_log_path(output)
    refused = refusal_reason(output)

    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=VARIANT)

    # labkit prints a [PASS]/[FAIL] line per check; keep stdout clean so the
    # validator's own check lines and GHOST_VALIDATION stay exactly as they are.
    with contextlib.redirect_stdout(io.StringIO()):
        results.build(build_ok, log_path=log_path)
        run_info = {"build_ok": build_ok}
        if refused:
            run_info["refused"] = refused
        if not build_ok:
            run_info["build_failed"] = True
        results.run_info(**run_info, **validation.get("ending", {}))
        results.baseline(BASELINES[int(os.environ.get("GHOSTTAG_LEVEL", "3"))])
        trusted = output / "trusted-inputs.txt"
        if trusted.is_file():
            results.run_info(trusted_files=trusted.read_text(encoding="utf-8").strip())
        for window in validation.get("windows", []):
            results.window(window["label"], window["start"], window["end"],
                           checks=[check_id(label) for label in window["checks"]])
        not_run = [item for item in checks if item.get("not_run")]
        for item in checks:
            if item.get("not_run"):
                continue
            label = str(item.get("label", ""))
            results.check(
                check_id(label),
                label,
                None if item.get("passed") is None else bool(item["passed"]),
                weight=1,
                required=True,
                detail=str(item.get("detail", "")),
                **{key: item[key] for key in ("expected", "actual", "at", "see", "group", "evidence", "hint")
                   if key in item},
            )
        # A failure of the harness is neither a pass nor a fail: write() returns 3.
        errors = [str(error) for error in validation.get("infrastructure_errors", [])]
        for error in errors:
            results.infrastructure_error(error)
        for name, path in (
            ("validation.json", validation_path),
            ("protocol-build.log", output / "protocol-build.log"),
            ("tag-build.log", output / "tag-build.log"),
            ("renode.log", output / "renode.log"),
            ("tag-sample.log", output / "tag-sample.log"),
        ):
            if path.is_file():
                results.log(name, path)
        protocol_tests = output / "protocol-tests.log"
        if protocol_tests.is_file():
            lines = protocol_tests.read_text(
                encoding="utf-8", errors="replace"
            ).splitlines()
            harness_lines = [line for line in lines if line.startswith(SUITE_PREFIX)]
            participant_lines = [
                line for line in lines if not line.startswith(SUITE_PREFIX)
            ]
            with tempfile.TemporaryDirectory(prefix="ghosttag-logs-") as tmp:
                harness_path = Path(tmp) / "protocol-tests.log"
                harness_path.write_text(
                    "".join(line + "\n" for line in harness_lines),
                    encoding="utf-8",
                )
                results.log("protocol-tests.log", harness_path)
                if participant_lines:
                    participant_path = Path(tmp) / "participant-output.log"
                    participant_path.write_text(
                        "".join(line + "\n" for line in participant_lines),
                        encoding="utf-8",
                    )
                    results.log("participant output", participant_path)
        for path in sorted(output.glob("gateway-*.log")):
            results.log(path.name, path)

    with contextlib.redirect_stdout(sys.stderr):
        if not_run:
            rows = [{"id": check_id(item["label"]), "title": item["label"]} for item in not_run]
            if errors:  # a void run has no red stage
                for row in rows:
                    results.check(row["id"], row["title"], None, detail="not run: the run is void")
                status = results.write(output)
            else:
                status = results.stop_after(stage, rows, output)
        else:
            status = results.write(output)
    return 3 if errors else status


if __name__ == "__main__":
    raise SystemExit(main())