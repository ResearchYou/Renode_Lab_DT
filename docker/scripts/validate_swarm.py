#!/usr/bin/env python3
"""Validate gateway evidence and write a machine-readable result."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

try:
    from ghosttag_journal import (
        JOURNAL_SIZE,
        expected_boot,
        payload_eid,
        ratchet_to_epoch,
        record_summary,
        scan_journal,
    )
except ImportError:  # pragma: no cover - direct import in some test setups
    import importlib.util
    import sys

    _journal_path = Path(__file__).resolve().with_name("ghosttag_journal.py")
    _spec = importlib.util.spec_from_file_location("ghosttag_journal", _journal_path)
    _journal = importlib.util.module_from_spec(_spec)
    assert _spec.loader is not None
    sys.modules["ghosttag_journal"] = _journal
    _spec.loader.exec_module(_journal)
    JOURNAL_SIZE = _journal.JOURNAL_SIZE
    expected_boot = _journal.expected_boot
    payload_eid = _journal.payload_eid
    ratchet_to_epoch = _journal.ratchet_to_epoch
    record_summary = _journal.record_summary
    scan_journal = _journal.scan_journal

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
JOURNAL_RESET_MARKERS = ("GT20-JOURNAL-RESET-BEGIN", "GT20-JOURNAL-RESET-END")
JOURNAL_END_MARKERS = ("GT20-JOURNAL-END-BEGIN", "GT20-JOURNAL-END-END")
HEX_BYTE = re.compile(r"0x([0-9a-fA-F]{2})\b")


OUTPUT = Path(os.environ.get("OUTPUT_DIR", "/workspace/output"))
TAG_COUNT = int(os.environ.get("TAG_COUNT", "6"))
GATEWAY_COUNT = int(os.environ.get("GATEWAY_COUNT", "3"))
SECTOR = int(os.environ.get("SECTOR_INDEX", "0"))
TAG_BASE = SECTOR * TAG_COUNT
ENERGY_BUDGET = 80
SUITE_PREFIX = "[suite] "


def suite_line(line: str) -> str:
    """Strip the graded harness prefix so the suite summary still parses."""
    return line[len(SUITE_PREFIX):] if line.startswith(SUITE_PREFIX) else line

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
        line = suite_line(line)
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


# Expected suite summary, read from the immutable suite source by the validator.
def summary_areas(log: str) -> list[tuple[str, int, int]]:
    """Return (area, passed, total) rows from the suite's final summary block."""
    rows: list[tuple[str, int, int]] = []
    in_summary = False
    for line in log.splitlines():
        line = suite_line(line)
        if line.strip() == "Suite summary by area:":
            in_summary = True
            continue
        if not in_summary:
            continue
        match = re.fullmatch(r"  (?P<area>.+?) +(?P<passed>\d+)/(?P<total>\d+)", line)
        if match is None:
            break
        rows.append((match.group("area"), int(match.group("passed")), int(match.group("total"))))
    return rows


def summary_mismatch(log: str, expected: tuple[tuple[str, int], ...]) -> str:
    """Name the first area whose summary row is missing or not its full count."""
    if not expected:
        return "suite totals could not be read from support/tests/test_protocol_contract.c"
    headers = sum(
        1 for line in log.splitlines()
        if suite_line(line).strip() == "Suite summary by area:"
    )
    if headers > 1:
        return f"the area summary appears {headers} times; only the suite prints it"
    rows = summary_areas(log)
    if not rows:
        return "no area summary in the suite output"
    by_name = {area: (passed, total) for area, passed, total in rows}
    for area, total in expected:
        if area not in by_name:
            return f"{area} missing from the summary"
        passed, reported_total = by_name[area]
        if passed != total or reported_total != total:
            return f"{area} {passed}/{reported_total}, expected {total}/{total}"
    unexpected = [area for area, _, _ in rows if area not in dict(expected)]
    if unexpected:
        return f"unexpected area in the summary: {unexpected[0]}"
    return ""


def refusal_reason(output: Path) -> str:
    try:
        text = (output / "protocol-refused.txt").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    return text


SUITE_SOURCE_CANDIDATES = (
    Path("/workspace/support/tests/test_protocol_contract.c"),
    Path(__file__).resolve().parents[2] / "support/tests/test_protocol_contract.c",
)
AREA_ORDER = (
    "SipHash and wire contract",
    "normal recovery and write budget",
    "torn writes",
    "corrupted record",
    "page rollover",
    "endurance (2000 epochs)",
)


def _c_function_bodies(source: str) -> dict[str, str]:
    """Map each file-local function name to its body text."""
    lines = source.splitlines()
    bodies: dict[str, str] = {}
    index = 0
    while index < len(lines):
        match = re.match(r"static\s+[\w\s\*]+?\b(\w+)\s*\(", lines[index])
        if match and "{" in "".join(lines[index : index + 4]):
            name = match.group(1)
            depth = 0
            started = False
            chunk: list[str] = []
            finish = index
            while finish < len(lines):
                chunk.append(lines[finish])
                depth += lines[finish].count("{") - lines[finish].count("}")
                if "{" in lines[finish]:
                    started = True
                if started and depth <= 0:
                    break
                finish += 1
            if started and depth <= 0:
                bodies[name] = "\n".join(chunk)
                index = finish
        index += 1
    return bodies


def _strip_c_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def _braced_end(text: str, start: int) -> int:
    """Return the index just past the brace that closes text[start - 1] == '{'."""
    depth = 0
    index = start - 1
    while index < len(text):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    return len(text)


def _loop_repeat(condition: str) -> int:
    bound = re.search(r"<\s*=?\s*([A-Za-z0-9_]+)", condition)
    if not bound:
        return 1
    name = bound.group(1)
    if name.endswith("u") and name[:-1].isdigit():
        return int(name[:-1])
    if name.isdigit():
        return int(name)
    if name == "GHOST_PAYLOAD_SIZE":
        return 28
    return 1


def _count_check_calls(body: str) -> int:
    """Count assertions a function makes at run time.

    Numeric-literal and GHOST_PAYLOAD_SIZE loops multiply the checks in their
    body; if/else branches are alternatives, so the larger branch counts.
    """
    body = _strip_c_comments(body)
    total = 0
    index = 0
    while index < len(body):
        loop = re.match(r"\s*for\s*\(([^;]*);([^;]*);[^)]*\)\s*\{", body[index:])
        if loop:
            inner_start = index + loop.end()
            inner_end = _braced_end(body, inner_start)
            total += _count_check_calls(body[inner_start:inner_end]) * _loop_repeat(loop.group(2))
            index = inner_end
            continue
        branch = re.match(r"\s*if\s*\([^{]*\{", body[index:])
        if branch:
            then_start = index + branch.end()
            then_end = _braced_end(body, then_start)
            then_count = _count_check_calls(body[then_start:then_end])
            index = then_end
            other = re.match(r"\s*else\s*\{", body[index:])
            else_count = 0
            if other:
                else_start = index + other.end()
                else_end = _braced_end(body, else_start)
                else_count = _count_check_calls(body[else_start:else_end])
                index = else_end
            total += max(then_count, else_count)
            continue
        line_end = body.find("\n", index)
        if line_end == -1:
            line_end = len(body)
        line = body[index:line_end]
        if re.search(r"\brecord\s*\(|\bcheck(?:_[a-z0-9_]+)?\s*\(", line):
            total += 1
        index = line_end + 1
    return total


def _suite_totals_from_source(source: str) -> tuple[tuple[str, int], ...]:
    """Count the assertions each area runs, from the immutable suite source."""
    bodies = _c_function_bodies(source)
    main_match = re.search(r"int\s+main\s*\(void\)\s*\{(.*?)\n\}", source, re.S)
    if not main_match:
        return ()
    main_body = main_match.group(1)
    table = dict(re.findall(r'\{"([^"]+)",\s*(\w+)\}', main_body))
    totals: dict[str, int] = {}

    def count_function(name: str) -> int:
        return _count_check_calls(bodies.get(name, ""))

    active: str | None = None
    for line in main_body.splitlines():
        area_call = re.search(r'begin_area\("([^"]+)"\)', line)
        if area_call:
            active = area_call.group(1)
            totals.setdefault(active, 0)
            continue
        if re.search(r"areas\[index\]\.run\(\)", line):
            for area, runner in table.items():
                totals[area] = count_function(runner)
            continue
        if active is None:
            continue
        if re.search(r"\brecord\s*\(|\bcheck(?:_[a-z0-9_]+)?\s*\(", line):
            totals[active] = totals.get(active, 0) + 1
        called = re.match(r"\s*(test_\w+)\s*\(", line)
        if called:
            totals[active] = totals.get(active, 0) + count_function(called.group(1))
    return tuple(
        sorted(
            totals.items(),
            key=lambda item: AREA_ORDER.index(item[0]) if item[0] in AREA_ORDER else len(AREA_ORDER),
        )
    )


def protocol_suite_totals() -> tuple[tuple[str, int], ...]:
    """Expected total checks per area, read from the immutable suite source."""
    for path in SUITE_SOURCE_CANDIDATES:
        if path.is_file():
            return _suite_totals_from_source(path.read_text(encoding="utf-8", errors="replace"))
    return ()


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


def energy_units(writes: int, erases: int, advertisements: int) -> int:
    """The formula problem.md fixes (GHOST_ENERGY_*_UNITS in include/ghost_protocol.h)."""
    return (
        8 * writes
        + 40 * erases
        + advertisements
    )


BOOT_LINE_PATTERN = re.compile(r"GHOST_TAG_READY .*role=tag")
NOT_REACHED = "not reached: no tag booted and sent a valid packet"


def tag_booted_without_fatal(tag_lines: list[str]) -> bool:
    """True when at least one GHOST_TAG_READY tag boot has no FATAL line."""
    boots: list[list[str]] = []
    current: list[str] | None = None
    for line in tag_lines:
        if BOOT_LINE_PATTERN.search(line):
            current = [line]
            boots.append(current)
        elif current is not None:
            current.append(line)
    return any(not any("FATAL" in line for line in boot) for boot in boots)


def duplicate_detail(kind: str, boot: int) -> str:
    where = "before the first GHOST_TAG_READY" if boot == 0 else f"in boot {boot}"
    return f"evidence line {kind} printed twice {where}"


def boot_evidence(tag_lines: list[str]) -> tuple[list[tuple[int, int]], list[str]]:
    """Check the evidence each boot prints: one GHOST_STATE_READY at the boot,
    and one GHOST_ENERGY per epoch (main.c prints it at the boot and after each
    GHOST_ROTATE). main.c never prints a second line of either kind for the
    same boot or epoch, so a forged copy printed from ghost_state_boot fails
    here instead of being merged.

    Returns the (epoch, units) of each accepted energy line and the duplicate
    detail messages.
    """
    duplicates: list[str] = []
    boot = 0
    states: set[int] = set()
    energy_epochs: dict[int, int] = {}
    for line in tag_lines:
        if BOOT_LINE_PATTERN.search(line):
            boot += 1
            continue
        match = STATE.search(line)
        if match:
            if boot in states:
                detail = duplicate_detail("GHOST_STATE_READY", boot)
                if detail not in duplicates:
                    duplicates.append(detail)
            states.add(boot)
            continue
        match = ENERGY.search(line)
        if match:
            epoch = int(match.group("epoch"))
            if epoch in energy_epochs:
                detail = duplicate_detail("GHOST_ENERGY", boot)
                if detail not in duplicates:
                    duplicates.append(detail)
            energy_epochs[epoch] = int(match.group("units"))
    return list(energy_epochs.items()), duplicates


def energy_check(
    tag_lines: list[str], end_scan=None
) -> tuple[bool, str, int | None]:
    """Compute energy from the trusted counters main.c prints.

    main.c prints its own per-boot write/erase/advertisement counters once per
    epoch; the participant's units= value on the same line is only a claim.
    Cumulative write and erase counters across the boots in tag-sample.log are
    the source of truth, and the newest committed flash record must agree with
    them.  The reported claim is compared with that trusted value and reported.
    """
    events = [match for line in tag_lines if (match := ENERGY.search(line))]
    if not events:
        return False, "not run: no energy line in tag-sample.log", None
    accepted, duplicates = boot_evidence(tag_lines)
    if duplicates:
        return False, duplicates[0], None

    boot = 0
    lines_by_boot: dict[int, list[re.Match]] = {}
    for line in tag_lines:
        if BOOT_LINE_PATTERN.search(line):
            boot += 1
            continue
        match = ENERGY.search(line)
        if match:
            lines_by_boot.setdefault(boot, []).append(match)

    boot_writes: dict[int, int] = {}
    boot_erases: dict[int, int] = {}
    for boot_index, matches in lines_by_boot.items():
        boot_writes[boot_index] = max(int(m.group("writes")) for m in matches)
        boot_erases[boot_index] = max(int(m.group("erases")) for m in matches)

    prior_writes: dict[int, int] = {}
    prior_erases: dict[int, int] = {}
    running_writes = 0
    running_erases = 0
    for boot_index in sorted(lines_by_boot):
        prior_writes[boot_index] = running_writes
        prior_erases[boot_index] = running_erases
        running_writes += boot_writes[boot_index]
        running_erases += boot_erases[boot_index]

    trusted_events: list[tuple[int, int, int, int, int, int]] = []
    for boot_index, matches in lines_by_boot.items():
        for match in matches:
            epoch = int(match.group("epoch"))
            writes = prior_writes[boot_index] + int(match.group("writes"))
            erases = prior_erases[boot_index] + int(match.group("erases"))
            advertisements = int(match.group("advertisements"))
            reported = int(match.group("units"))
            trusted = energy_units(writes, erases, advertisements)
            trusted_events.append(
                (epoch, writes, erases, advertisements, reported, trusted)
            )
    trusted_events.sort()

    by_epoch = {int(match.group("epoch")): match for match in events}
    reported_units = max(int(match.group("units")) for match in events)
    trusted_writes = max(item[1] for item in trusted_events)
    trusted_erases = max(item[2] for item in trusted_events)
    floor = max(item[5] for item in trusted_events)
    shown_units = max(reported_units, floor)
    if floor > ENERGY_BUDGET:
        return (
            False,
            f"trusted units={floor}/{ENERGY_BUDGET} exceed the budget "
            f"(trusted writes={trusted_writes} erases={trusted_erases})",
            shown_units,
        )

    for epoch, writes, erases, advertisements, reported, needed in trusted_events:
        if reported > ENERGY_BUDGET:
            return (
                False,
                f"reported units={reported}/{ENERGY_BUDGET} exceed the budget "
                f"(trusted writes={writes} erases={erases})",
                shown_units,
            )
        if reported < needed:
            return (
                False,
                f"reported units={reported}/{ENERGY_BUDGET} at epoch={epoch} "
                f"is below trusted units={needed}/{ENERGY_BUDGET} "
                f"(trusted writes={writes} erases={erases})",
                shown_units,
            )
        if reported != needed:
            return (
                False,
                f"reported units={reported}/{ENERGY_BUDGET} at epoch={epoch} "
                f"does not equal trusted units={needed}/{ENERGY_BUDGET} "
                f"(trusted writes={writes} erases={erases})",
                shown_units,
            )
    if reported_units > ENERGY_BUDGET:
        return (
            False,
            f"reported units={reported_units}/{ENERGY_BUDGET} exceed the budget "
            f"(trusted writes={trusted_writes} erases={trusted_erases})",
            shown_units,
        )
    if end_scan is not None and end_scan.newest is not None:
        record = end_scan.newest
        if trusted_writes != 2 * record.generation:
            return (
                False,
                f"trusted writes={trusted_writes} do not match end flash record "
                f"page {record.page} slot {record.slot} generation "
                f"{record.generation} (expected {2 * record.generation} writes)",
                shown_units,
            )
        if trusted_erases != record.erase_count:
            return (
                False,
                f"trusted erases={trusted_erases} do not match end flash record "
                f"page {record.page} slot {record.slot} generation "
                f"{record.generation} erase_count {record.erase_count}",
                shown_units,
            )
    return (
        True,
        f"units={reported_units}/{ENERGY_BUDGET} "
        f"trusted units={floor}/{ENERGY_BUDGET} "
        f"trusted writes={trusted_writes} erases={trusted_erases}",
        reported_units,
    )


def extract_journal_dump(text: str, start_marker: str, end_marker: str) -> tuple[bytes | None, str]:
    clean = ANSI_ESCAPE.sub("", text)
    # Renode's asynchronous log lines can be interleaved into the monitor
    # echo/read output; remove them before locating the markers and bytes.
    clean = re.sub(
        r"\d{2}:\d{2}:\d{2}\.\d+\s+\[[A-Z]+\][^\n]*", "", clean
    )
    clean = "".join(clean.splitlines())
    start = clean.find(start_marker)
    if start < 0:
        return None, f"marker {start_marker} not found in renode.log"
    end = clean.find(end_marker, start + len(start_marker))
    if end < 0:
        return None, f"marker {end_marker} not found after {start_marker}"
    payload = clean[start + len(start_marker) : end]
    values = [int(match, 16) for match in HEX_BYTE.findall(payload)]
    if len(values) != JOURNAL_SIZE:
        return (
            None,
            f"journal dump between {start_marker} and {end_marker} has "
            f"{len(values)} bytes, expected {JOURNAL_SIZE}",
        )
    return bytes(values), ""


def split_tag_boots(tag_lines: list[str]) -> list[dict]:
    boots: list[dict] = []
    current: dict | None = None
    for line in tag_lines:
        if BOOT_LINE_PATTERN.search(line):
            current = {
                "states": [],
                "rotates": [],
                "energies": [],
                "fatal": [],
            }
            boots.append(current)
            continue
        if current is None:
            continue
        state = STATE.search(line)
        if state:
            current["states"].append(state)
        rotate = ROTATE.search(line)
        if rotate:
            current["rotates"].append(int(rotate.group("epoch")))
        energy = ENERGY.search(line)
        if energy:
            current["energies"].append(energy)
        if "FATAL" in line:
            current["fatal"].append(line)
    return boots


def journal_recovery_check(
    tag_lines: list[str],
    renode_text: str,
    gateway_sightings: list[tuple[int, int, int, int]],
    tag_fatal_lines: list[str],
    duplicate_evidence: list[str],
) -> tuple[bool, str, list[int]]:
    """Judge the journal from the trusted flash dumps and the gateway witness.

    ``gateway_sightings`` is a list of (gateway, tag, epoch, eid).
    Returns (passed, detail, recovered_epochs).
    """
    boots = split_tag_boots(tag_lines)
    state_events = [STATE.search(line) for line in tag_lines]
    state_events = [match for match in state_events if match]
    recovered_epochs = [
        int(match.group("epoch"))
        for match in state_events
        if match.group("recovered") == "1"
    ]
    emitted_epochs = [int(match.group("epoch")) for match in state_events]
    emitted_epochs.extend(
        int(match.group("epoch"))
        for line in tag_lines
        if (match := ROTATE.search(line))
    )
    if duplicate_evidence:
        return False, duplicate_evidence[0], recovered_epochs
    if tag_fatal_lines:
        return (
            False,
            "the tag stopped after the power cut: " + tag_fatal_lines[0],
            recovered_epochs,
        )
    reset_bytes, reset_error = extract_journal_dump(
        renode_text, *JOURNAL_RESET_MARKERS
    )
    if reset_bytes is None:
        return False, f"reset journal dump unavailable: {reset_error}", recovered_epochs
    end_bytes, end_error = extract_journal_dump(renode_text, *JOURNAL_END_MARKERS)
    if end_bytes is None:
        return False, f"end journal dump unavailable: {end_error}", recovered_epochs
    reset_scan = scan_journal(reset_bytes)
    end_scan = scan_journal(end_bytes)
    expected = expected_boot(reset_scan)
    summary = record_summary(reset_scan)
    expected_epoch = expected["epoch"]

    if len(boots) < 2 or not boots[-1]["states"]:
        return (
            False,
            f"no GHOST_STATE_READY after the power cut; {summary}; "
            f"expected epoch={expected_epoch}",
            recovered_epochs,
        )
    post = boots[-1]
    state = post["states"][0]
    got_epoch = int(state.group("epoch"))
    got_lease = int(state.group("lease"))
    got_generation = int(state.group("generation"))
    got_recovered = state.group("recovered") == "1"

    if got_epoch != expected_epoch:
        return (
            False,
            f"post-reset epoch={got_epoch} does not match reset flash: "
            f"{summary}; expected epoch={expected_epoch}",
            recovered_epochs,
        )
    if got_recovered != expected["recovered"]:
        return (
            False,
            f"post-reset recovered={int(got_recovered)} does not match reset "
            f"flash: {summary}; expected recovered={int(expected['recovered'])} "
            f"at epoch={expected_epoch}",
            recovered_epochs,
        )
    if got_generation != expected["generation"]:
        return (
            False,
            f"post-reset generation={got_generation} does not match reset "
            f"flash: {summary}; expected generation={expected['generation']} "
            f"at epoch={expected_epoch}",
            recovered_epochs,
        )
    if got_lease != expected["lease_end"]:
        return (
            False,
            f"post-reset lease_end={got_lease} does not match reset flash: "
            f"{summary}; expected lease_end={expected['lease_end']} "
            f"at epoch={expected_epoch}",
            recovered_epochs,
        )
    if len(emitted_epochs) != len(set(emitted_epochs)):
        duplicates = sorted(
            {epoch for epoch in emitted_epochs if emitted_epochs.count(epoch) > 1}
        )
        return (
            False,
            f"epoch {duplicates[0]} was emitted twice across the reset; {summary}; "
            f"expected epoch={expected_epoch}",
            recovered_epochs,
        )
    post_epochs = [got_epoch]
    post_epochs.extend(post["rotates"])
    for epoch in post_epochs:
        if epoch < expected_epoch:
            return (
                False,
                f"post-reset epoch={epoch} is below expected epoch="
                f"{expected_epoch} from {summary}",
                recovered_epochs,
            )

    if end_scan.newest is None:
        return (
            False,
            f"end flash has no committed record; expected a committed record "
            f"generation={expected['generation']} resume_epoch="
            f"{expected['lease_end']} after {summary}",
            recovered_epochs,
        )
    by_generation = {record.generation: record for record in end_scan.records}
    boot_record = by_generation.get(expected["generation"])
    if boot_record is None or boot_record.resume_epoch != expected["lease_end"]:
        newest = end_scan.newest
        if boot_record is None:
            return (
                False,
                f"end flash has no committed record generation="
                f"{expected['generation']} resume_epoch={expected['lease_end']}; "
                f"newest is page {newest.page} slot {newest.slot} generation "
                f"{newest.generation} resume_epoch {newest.resume_epoch}",
                recovered_epochs,
            )
        return (
            False,
            f"end flash record page {boot_record.page} slot {boot_record.slot} "
            f"generation {boot_record.generation} has resume_epoch "
            f"{boot_record.resume_epoch}, expected {expected['lease_end']} "
            f"for epoch={expected_epoch}",
            recovered_epochs,
        )
    newest = end_scan.newest
    max_post_epoch = max(post_epochs)
    if newest.resume_epoch <= max_post_epoch:
        return (
            False,
            f"end flash newest record page {newest.page} slot {newest.slot} "
            f"generation {newest.generation} resume_epoch {newest.resume_epoch} "
            f"does not cover post-reset epoch={max_post_epoch}",
            recovered_epochs,
        )
    if newest.generation < expected["generation"]:
        return (
            False,
            f"end flash newest record page {newest.page} slot {newest.slot} "
            f"generation {newest.generation} is older than expected "
            f"generation={expected['generation']} at epoch={expected_epoch}",
            recovered_epochs,
        )

    if reset_scan.newest is not None:
        record = reset_scan.newest
        key_at_expected = ratchet_to_epoch(
            record.key, record.resume_epoch, expected_epoch
        )
        reset_tag = TAG_BASE + 1
        post_sightings = [
            sighting
            for sighting in gateway_sightings
            if sighting[1] == reset_tag and sighting[2] >= expected_epoch
        ]
        if not any(sighting[2] == expected_epoch for sighting in post_sightings):
            seen_epochs = sorted({sighting[2] for sighting in post_sightings})
            return (
                False,
                f"gateway saw no post-reset packet for tag {reset_tag} at "
                f"epoch={expected_epoch}; {summary}; gateway epochs={seen_epochs}",
                recovered_epochs,
            )
        expected_eid = payload_eid(key_at_expected, expected_epoch, SECTOR)
        matching = [
            sighting
            for sighting in post_sightings
            if sighting[2] == expected_epoch
        ]
        if not any(sighting[3] == expected_eid for sighting in matching):
            got_eid = matching[0][3]
            return (
                False,
                f"gateway tag {reset_tag} epoch={expected_epoch} "
                f"eid={got_eid:016x} does not match reset flash record page "
                f"{record.page} slot {record.slot} generation {record.generation} "
                f"resume_epoch {record.resume_epoch} key eid={expected_eid:016x}",
                recovered_epochs,
            )
        for sighting in post_sightings:
            epoch = sighting[2]
            if epoch > 1_000_000:
                return (
                    False,
                    f"gateway tag {reset_tag} epoch={epoch} is above 1,000,000 "
                    f"from {summary}",
                    recovered_epochs,
                )
            key = ratchet_to_epoch(key_at_expected, expected_epoch, epoch)
            expected_sight_eid = payload_eid(key, epoch, SECTOR)
            if sighting[3] != expected_sight_eid:
                return (
                    False,
                    f"gateway tag {reset_tag} epoch={epoch} "
                    f"eid={sighting[3]:016x} does not match the journal key "
                    f"chain from page {record.page} slot {record.slot} "
                    f"generation {record.generation} resume_epoch "
                    f"{record.resume_epoch} (expected eid={expected_sight_eid:016x})",
                    recovered_epochs,
                )
    detail = (
        f"recovered_epochs={recovered_epochs} "
        f"unique_epochs={len(set(emitted_epochs))} "
        f"trusted journal: {summary}; epoch={expected_epoch} "
        f"end record page {newest.page} slot {newest.slot} generation "
        f"{newest.generation} resume_epoch {newest.resume_epoch}"
    )
    return True, detail, recovered_epochs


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
        refused = refusal_reason(OUTPUT)
        if refused:
            protocol_passed = False
            protocol_detail = f"refused: {refused}"
        else:
            log = ""
            try:
                log = (OUTPUT / "protocol-tests.log").read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
            missing_summary = summary_mismatch(log, protocol_suite_totals())
            protocol_passed = protocol_status == 0 and not missing_summary
            protocol_detail = f"exit={protocol_status}"
            if protocol_status != 0:
                failing = suite_detail(OUTPUT)
                if failing:
                    protocol_detail = f"{protocol_detail}; failing areas: {failing}"
            elif missing_summary:
                protocol_detail = f"{protocol_detail}; incomplete summary: {missing_summary}"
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
    gateway_sightings: list[tuple[int, int, int, int]] = []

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
                gateway_sightings.append(
                    (
                        gateway,
                        tag,
                        int(match.group("epoch")),
                        int(match.group("eid"), 16),
                    )
                )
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
    registered_seen = expected_tags & seen_tags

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
    renode_text = ""
    renode_path = OUTPUT / "renode.log"
    if renode_path.exists():
        renode_text = renode_path.read_text(encoding="utf-8", errors="replace")
    end_bytes, _ = extract_journal_dump(renode_text, *JOURNAL_END_MARKERS)
    end_scan = scan_journal(end_bytes) if end_bytes is not None else None
    energy_ok, energy_detail, energy_units = energy_check(tag_lines, end_scan=end_scan)
    _, duplicate_evidence = boot_evidence(tag_lines)
    monotonic_after_cut, recovery_detail, recovered_epochs = journal_recovery_check(
        tag_lines,
        renode_text,
        gateway_sightings,
        tag_fatal_lines,
        duplicate_evidence,
    )

    fleet_alive = (
        tag_booted_without_fatal(tag_lines)
        and valid_total > 0
        and bool(registered_seen)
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
            fleet_alive and rogue_total > 0,
            f"rogue_packets={rogue_total}" if fleet_alive else NOT_REACHED,
        ),
        (
            "captured authorized traffic is rejected as replay",
            replay_total > 0,
            f"replay_packets={replay_total}",
        ),
        (
            "power-cut recovery never reuses a ratchet epoch",
            monotonic_after_cut,
            recovery_detail,
        ),
        ("flash and advertising energy stays within budget", energy_ok, energy_detail),
        (
            "one evidence line of each kind per boot",
            fleet_alive and not duplicate_evidence,
            (
                "one GHOST_STATE_READY and one GHOST_ENERGY per epoch"
                if not duplicate_evidence
                else "; ".join(duplicate_evidence[:3])
            )
            if fleet_alive
            else NOT_REACHED,
        ),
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
