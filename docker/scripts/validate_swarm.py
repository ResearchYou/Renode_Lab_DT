#!/usr/bin/env python3
"""Validate gateway evidence and write a machine-readable result."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path


OUTPUT = Path(os.environ.get("OUTPUT_DIR", "/workspace/output"))
TAG_COUNT = int(os.environ.get("TAG_COUNT", "6"))
GATEWAY_COUNT = int(os.environ.get("GATEWAY_COUNT", "3"))
SECTOR = int(os.environ.get("SECTOR_INDEX", "0"))
TAG_BASE = SECTOR * TAG_COUNT
ENERGY_BUDGET = 80

SIGHT = re.compile(
    r"GHOST_SIGHT gateway=(?P<gateway>\d+) tag=(?P<tag>\d+) "
    r"sector=(?P<sector>\d+) epoch=(?P<epoch>\d+) "
    r"eid=(?P<eid>[0-9a-f]+)(?: .*rotated=(?P<rotated>[01]))?"
)
SUMMARY = re.compile(
    r"GHOST_SUMMARY gateway=(?P<gateway>\d+) sector=(?P<sector>\d+) "
    r"unique=(?P<unique>\d+) valid=(?P<valid>\d+) "
    r"rotations=(?P<rotations>\d+) rogues=(?P<rogues>\d+) "
    r"replays=(?P<replays>\d+)"
)
STATE = re.compile(
    r"GHOST_STATE_READY epoch=(?P<epoch>\d+) lease_end=(?P<lease>\d+) "
    r"generation=(?P<generation>\d+) recovered=(?P<recovered>[01])"
)
ROTATE = re.compile(r"GHOST_ROTATE epoch=(?P<epoch>\d+)")
ENERGY = re.compile(
    r"GHOST_ENERGY epoch=(?P<epoch>\d+) advertisements=(?P<advertisements>\d+) "
    r"writes=(?P<writes>\d+) erases=(?P<erases>\d+) units=(?P<units>\d+)"
)


def add_check(checks: list[dict], label: str, passed: bool, detail: str) -> None:
    checks.append({"label": label, "passed": passed, "detail": detail})
    state = "PASS" if passed else "FAIL"
    print(f"[{state}] {label}: {detail}")


def failing_areas(log: str) -> list[str]:
    """Return "area 0/4" entries from the suite's final summary block."""
    areas: list[str] = []
    in_summary = False
    for line in log.splitlines():
        if line.strip() == "Suite summary by area:":
            in_summary = True
            continue
        if not in_summary:
            continue
        match = re.fullmatch(r"  (?P<area>.+?) +(?P<passed>\d+)/(?P<total>\d+)", line)
        if match is None:
            break
        if match.group("passed") != match.group("total"):
            areas.append(f"{match.group('area')} {match.group('passed')}/{match.group('total')}")
    return areas


def suite_detail(output: Path) -> str:
    try:
        log = (output / "protocol-tests.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return ", ".join(failing_areas(log))


def twin_skip_reason(output: Path) -> str:
    """Name the first reason the twin never ran."""
    if (output / "contract-gate.txt").exists():
        return "a contract file changed"
    build_status = output / "protocol-build.status"
    if build_status.exists() and build_status.read_text().strip() not in ("", "0"):
        return "the protocol suite did not compile"
    skipped = output / "twin-skipped.txt"
    if skipped.exists() and skipped.read_text(encoding="utf-8").strip():
        return skipped.read_text(encoding="utf-8").strip()
    if not (output / "firmware-built.txt").exists():
        return "the firmware build failed"
    return "the twin did not start"


def main() -> int:
    checks: list[dict] = []
    gate_path = OUTPUT / "contract-gate.txt"
    protocol_status_path = OUTPUT / "protocol-tests.status"
    protocol_status: int | None = None
    if gate_path.exists():
        changed = " ".join(gate_path.read_text(encoding="utf-8").split())
        protocol_passed = False
        protocol_detail = (
            f"contract file changed: {changed}; restore the original "
            f"(the diff is in the run log)"
        )
    elif not protocol_status_path.exists():
        protocol_passed = False
        protocol_detail = "not run (the build stopped earlier; see the log)"
    else:
        protocol_status = int(protocol_status_path.read_text().strip())
        protocol_passed = protocol_status == 0
        protocol_detail = f"exit={protocol_status}"
        if protocol_status != 0:
            failing = suite_detail(OUTPUT)
            if failing:
                protocol_detail = f"{protocol_detail}; failing areas: {failing}"
    add_check(
        checks,
        "protocol, persistence, and endurance suite",
        protocol_passed,
        protocol_detail,
    )

    twin_ran = (OUTPUT / "renode.log").exists() or any(OUTPUT.glob("gateway-*.log"))
    skip_reason = "" if twin_ran else twin_skip_reason(OUTPUT)

    seen_tags: set[int] = set()
    rotated_tags: set[int] = set()
    ready_gateways: set[int] = set()
    summaries: dict[int, dict[str, int]] = {}
    fatal_lines: list[str] = []

    for gateway in range(GATEWAY_COUNT):
        path = OUTPUT / f"gateway-{gateway}.log"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if "GHOST_GATEWAY_READY" in line:
                ready_gateways.add(gateway)
            if "FATAL" in line:
                fatal_lines.append(line)
            match = SIGHT.search(line)
            if match:
                tag = int(match.group("tag"))
                seen_tags.add(tag)
                if match.group("rotated") == "1":
                    rotated_tags.add(tag)
            match = SUMMARY.search(line)
            if match:
                summaries[gateway] = {
                    key: int(match.group(key))
                    for key in (
                        "unique",
                        "valid",
                        "rotations",
                        "rogues",
                        "replays",
                    )
                }

    expected_tags = set(range(TAG_BASE + 1, TAG_BASE + TAG_COUNT + 1))
    missing = sorted(expected_tags - seen_tags)
    not_rotated = sorted(expected_tags - rotated_tags)
    rogue_total = sum(item["rogues"] for item in summaries.values())
    replay_total = sum(item["replays"] for item in summaries.values())
    valid_total = sum(item["valid"] for item in summaries.values())

    tag_log = OUTPUT / "tag-sample.log"
    tag_lines = (
        tag_log.read_text(encoding="utf-8", errors="replace").splitlines()
        if tag_log.exists()
        else []
    )
    tag_fatal_lines = [
        f"tag-sample: {line}" for line in tag_lines if "FATAL" in line
    ]
    fatal_lines.extend(tag_fatal_lines)
    state_events = [STATE.search(line) for line in tag_lines]
    state_events = [match for match in state_events if match]
    emitted_epochs = [int(match.group("epoch")) for match in state_events]
    emitted_epochs.extend(
        int(match.group("epoch"))
        for line in tag_lines
        if (match := ROTATE.search(line))
    )
    recovered_epochs = [
        int(match.group("epoch"))
        for match in state_events
        if match.group("recovered") == "1"
    ]
    energy_events = [ENERGY.search(line) for line in tag_lines]
    energy_events = [match for match in energy_events if match]
    # units is computed by the participant's own code, so the twin's own flash
    # counters set a floor the reported value must reach on every line.
    costs = [
        (
            match,
            int(match.group("units")),
            8 * int(match.group("writes"))
            + 40 * int(match.group("erases"))
            + int(match.group("advertisements")),
        )
        for match in energy_events
    ]
    max_units = max((units for _, units, _ in costs), default=10**9)
    max_floor = max((floor for _, _, floor in costs), default=0)
    # No energy line means nothing was measured: report None, never the 10**9 sentinel.
    energy_units = max(max_units, max_floor) if costs else None
    under_reported = [cost for cost in costs if cost[1] < cost[2]]
    energy_ok = max_units <= ENERGY_BUDGET and not under_reported
    if not under_reported:
        energy_detail = f"units={max_units}/{ENERGY_BUDGET}"
    else:
        match, units, floor = under_reported[0]
        energy_detail = (
            f"units={units} but this boot's own counters already cost {floor} "
            f"(writes={match.group('writes')} erases={match.group('erases')} "
            f"advertisements={match.group('advertisements')})"
        )
    if twin_ran and not energy_events:
        energy_detail = "not run: no energy line in tag-sample.log"
    monotonic_after_cut = (
        bool(recovered_epochs)
        and max(recovered_epochs) >= 16
        and len(emitted_epochs) == len(set(emitted_epochs))
    )

    fleet_checks: list[tuple[str, bool, str]] = [
        (
            "all observer gateways boot",
            len(ready_gateways) == GATEWAY_COUNT,
            f"ready={len(ready_gateways)}/{GATEWAY_COUNT}",
        ),
        (
            "entire authorized fleet is discoverable",
            not missing,
            "all tags seen" if not missing else f"missing={missing}",
        ),
        (
            "every stable identity rotates on air",
            not not_rotated,
            "all tags rotated" if not not_rotated else f"not_rotated={not_rotated}",
        ),
        (
            "unregistered clone traffic is rejected",
            rogue_total > 0,
            f"rogue_packets={rogue_total}",
        ),
        (
            "captured authorized traffic is rejected as replay",
            replay_total > 0,
            f"replay_packets={replay_total}",
        ),
        (
            "power-cut recovery never reuses a ratchet epoch",
            monotonic_after_cut,
            ("the tag stopped after the power cut: " if tag_fatal_lines else "")
            + (
                f"recovered_epochs={recovered_epochs} "
                f"unique_epochs={len(set(emitted_epochs))}"
                if state_events
                else "no persistent state evidence"
            ),
        ),
        ("flash and advertising energy stays within budget", energy_ok, energy_detail),
        (
            "no firmware fatal errors",
            not fatal_lines,
            "none" if not fatal_lines else "; ".join(fatal_lines[:3]),
        ),
    ]
    for label, passed, detail in fleet_checks:
        if twin_ran:
            add_check(checks, label, passed, detail)
        else:
            add_check(checks, label, False, f"not run: {skip_reason}")

    result = {
        "scenario": "GhostTag Apocalypse",
        "sector": SECTOR,
        "tag_count": TAG_COUNT,
        "gateway_count": GATEWAY_COUNT,
        "seen_tags": len(expected_tags & seen_tags),
        "rotated_tags": len(expected_tags & rotated_tags),
        "valid_packets": valid_total,
        "rogue_packets": rogue_total,
        "replay_packets": replay_total,
        "power_cut_recovered": monotonic_after_cut,
        "energy_units": energy_units,
        "checks": checks,
        "passed": all(check["passed"] for check in checks),
    }
    (OUTPUT / "validation.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(
        "GHOST_VALIDATION "
        + " ".join(
            [
                f"passed={int(result['passed'])}",
                f"sector={SECTOR}",
                f"tags={result['seen_tags']}/{TAG_COUNT}",
                f"rotated={result['rotated_tags']}/{TAG_COUNT}",
                f"valid={valid_total}",
                f"rogues={rogue_total}",
                f"replays={replay_total}",
                f"recovered={int(monotonic_after_cut)}",
                f"energy={'none' if energy_units is None else energy_units}/{ENERGY_BUDGET}",
            ]
        )
    )
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
