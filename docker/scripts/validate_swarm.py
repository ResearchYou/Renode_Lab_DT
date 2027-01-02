#!/usr/bin/env python3
"""Validate gateway evidence and write a machine-readable result."""

from __future__ import annotations

import json
import os
import re
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ghosttag_journal import (  # noqa: E402
    JOURNAL_SIZE,
    LEASE_EPOCHS,
    boot_record_error,
    clean_tag_history,
    empty_journal,
    expected_boot,
    journal_after,
    record_summary,
    reset_tag_history,
    scan_journal,
)
from ghosttag_checks import (  # noqa: E402
    JOURNAL_LABELS as JOURNAL_CHECKS,
    RUN_LABEL,
    SUITE_LABEL,
    run_labels,
)
from ghosttag_secrets import seed_for_tag  # noqa: E402

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
# Flash dumps Renode prints (generate_swarm_resc.py): tag 1 at the power cut, tag 1
# after the torn write, tag 1 at the end, tag 2 at the end, the clone at the end.
DUMPS = ("CUT", "RESET", "END", "CLEAN", "FRESH")
HEX_BYTE = re.compile(r"0x([0-9a-fA-F]{2})\b")


OUTPUT = Path(os.environ.get("OUTPUT_DIR", "/workspace/output"))
TAG_COUNT = int(os.environ.get("TAG_COUNT", "6"))
GATEWAY_COUNT = int(os.environ.get("GATEWAY_COUNT", "3"))
SECTOR = int(os.environ.get("SECTOR_INDEX", "0"))
TAG_BASE = SECTOR * TAG_COUNT
DURATION = int(os.environ.get("SIMULATION_SECONDS", "8"))
POWER_CUT_SECOND = 3
EPOCH_SECONDS = 2  # GHOST_EPOCH_MS in main.c
# Level 1 has no journal: no power cut, no flash dumps, and the journal's checks do
# not exist (firmware_levels/README.md; ghosttag_checks.JOURNAL_LABELS).
LEVEL = int(os.environ.get("GHOSTTAG_LEVEL", "3"))
FIELD_HISTORY = LEVEL > 1 and os.environ.get("FIELD_HISTORY", "1") != "0"
RESET_TAG = TAG_BASE + 1
CLEAN_TAG = TAG_BASE + 2
COUNT_WRITES = LEVEL > 1 and os.environ.get("COUNT_JOURNAL_WRITES", "1") != "0"
CLONE_ID = TAG_BASE + TAG_COUNT + 1000


def energy_budget(duration: int) -> int:
    """80 units: two boot records (4 writes, 32), one page erase (40) and the 8
    advertisements that fit.  Runs longer than 17 s get one unit per further
    advertisement and 16 per lease renewal; participants run 8 s."""
    advertisements = (duration - POWER_CUT_SECOND) // EPOCH_SECONDS + 1
    return 72 + max(8, advertisements) + 16 * ((advertisements - 1) // LEASE_EPOCHS)


ENERGY_BUDGET = energy_budget(DURATION)
SUITE_PREFIX = "[suite] "


def suite_line(line: str) -> str:
    """Strip the graded harness prefix so the suite summary still parses."""
    return line[len(SUITE_PREFIX):] if line.startswith(SUITE_PREFIX) else line

SIGHT = re.compile(
    r"GHOST_SIGHT gateway=(?P<gateway>\d+) tag=(?P<tag>\d+) "
    r"sector=(?P<sector>\d+) epoch=(?P<epoch>\d+) "
    r"eid=(?P<eid>[0-9a-f]+)(?: .*rotated=(?P<rotated>[01]))?"
)
REPLAY = re.compile(r"GHOST_REPLAY gateway=\d+ tag=(?P<tag>\d+) sector=\d+ epoch=(?P<epoch>\d+)")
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


class InstrumentError(Exception):
    """The harness, not the participant, failed: the run is void."""


def add_check(
    checks: list[dict],
    label: str,
    passed: bool | None,
    detail: str,
    *,
    not_run: bool = False,
    **shown: object,
) -> None:
    """Record one check; ``passed`` is None when it was not run or could not be judged.

    ``shown`` are labkit's fields for a failing check: expected, actual, at, evidence ...
    """
    item: dict = {"label": label, "passed": passed, "detail": detail}
    if not_run:
        item["not_run"] = True
    if passed is False:
        item.update({key: value for key, value in shown.items() if value not in (None, "")})
    checks.append(item)
    state = "NOT RUN" if not_run else "NOT JUDGED" if passed is None else "PASS" if passed else "FAIL"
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
    # The lines and the summary must tell the same story.  Up to gt20 the
    # participant's object shared the suite's process and could rewrite the counters
    # behind the summary (persona round 14: 59 wrong SipHash vectors, 113/113).
    lines = [line for line in log.splitlines() if line.startswith(SUITE_PREFIX)]
    failed = [line for line in lines if suite_line(line).startswith("[FAIL]")]
    if failed:
        return (
            f"{len(failed)} check lines say [FAIL] although the summary counts no "
            f"failure; first: {suite_line(failed[0])}"
        )
    passed_lines = sum(1 for line in lines if suite_line(line).startswith("[PASS]"))
    total_checks = sum(total for _, total in expected)
    if passed_lines != total_checks:
        return f"{passed_lines} [PASS] check lines, expected {total_checks}"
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
    main_match = re.search(r"int\s+main\s*\([^)]*\)\s*\{(.*?)\n\}", source, re.S)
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
            totals = _suite_totals_from_source(path.read_text(encoding="utf-8", errors="replace"))
            return totals[:1] if LEVEL == 1 else totals
    return ()


def suite_detail(output: Path) -> str:
    try:
        log = (output / "protocol-tests.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return ", ".join(failing_areas(log))


def twin_skip_reason(output: Path) -> tuple[str, str]:
    """(stage, reason): what stopped the run before the twin.  The stage is worded for
    labkit's "not run because the STAGE failed"; it is empty when no stage was red."""
    if (output / "contract-gate.txt").exists():
        return "contract file comparison", "a contract file changed"
    if refusal_reason(output):
        return "object inspection", "the object inspection refused ghost_protocol.c"
    build_status = output / "protocol-build.status"
    if build_status.exists() and build_status.read_text().strip() not in ("", "0"):
        return "build", "the protocol suite did not compile"
    skipped = output / "twin-skipped.txt"
    if skipped.exists() and skipped.read_text(encoding="utf-8").strip():
        return "host suite", skipped.read_text(encoding="utf-8").strip()
    if not (output / "firmware-built.txt").exists():
        return "build", "the firmware build failed"
    return "", "the twin did not start"


def energy_units(writes: int, erases: int, advertisements: int) -> int:
    """The formula problem.md fixes (GHOST_ENERGY_*_UNITS in include/ghost_protocol.h)."""
    return (
        8 * writes
        + 40 * erases
        + advertisements
    )


BOOT_LINE_PATTERN = re.compile(r"GHOST_TAG_READY .*role=tag")
NOT_REACHED = "not reached: no gateway accepted a packet of the fleet"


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
    tag_lines: list[str], end_scan=None, start_scan=None
) -> tuple[bool, str, int | None]:
    """Compute energy from the counters main.c prints, for this run only.

    ``start_scan`` is the journal tag 1 started the run with.  Its records and
    erases were paid for before the run: ghost_state_energy_units reports the
    lifetime total, so their cost is taken off the reported value first.

    main.c prints its own per-boot write/erase/advertisement counters once per
    epoch; the participant's units= value on the same line is only a claim.
    Cumulative write and erase counters across the boots in tag-sample.log are
    the source of truth, and the newest committed flash record must agree with
    them.  The reported claim is compared with that trusted value and reported.
    """
    base_generation = base_erases = 0
    if start_scan is not None and start_scan.newest is not None:
        base_generation = start_scan.newest.generation
        base_erases = start_scan.newest.erase_count
    base_units = energy_units(2 * base_generation, base_erases, 0)

    def reported_by(match: re.Match) -> int:
        return int(match.group("units")) - base_units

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
            reported = reported_by(match)
            trusted = energy_units(writes, erases, advertisements)
            trusted_events.append(
                (epoch, writes, erases, advertisements, reported, trusted)
            )
    trusted_events.sort()

    reported_units = max(reported_by(match) for match in events)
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
        run_records = record.generation - base_generation
        if trusted_writes != 2 * run_records:
            return (
                False,
                f"trusted writes={trusted_writes} do not match end flash record "
                f"page {record.page} slot {record.slot} generation "
                f"{record.generation} (expected {2 * run_records} writes in this run)",
                shown_units,
            )
        if trusted_erases != record.erase_count - base_erases:
            return (
                False,
                f"trusted erases={trusted_erases} do not match end flash record "
                f"page {record.page} slot {record.slot} generation "
                f"{record.generation} erase_count {record.erase_count} "
                f"({base_erases} before this run)",
                shown_units,
            )
    return (
        True,
        f"units={reported_units}/{ENERGY_BUDGET} "
        f"trusted units={floor}/{ENERGY_BUDGET} "
        f"trusted writes={trusted_writes} erases={trusted_erases}",
        reported_units,
    )


WRITES = re.compile(r"(START|CUT|RESET|END) bytes=(\d+) disorder=(\d+)")


def journal_writes(
    start: bytes, dumps: dict[str, bytes], recovery_ok: bool | None
) -> tuple[str, str]:
    """What Renode saw of the writes to tag 1's journal: (uncounted bytes, wrong order).

    40 bytes per record and 4096 per erase.  main.c counts its own callbacks only, and the
    journal is plain memory.  The order of a record's body and commit word does not show in
    the flash either.  "" where nothing is wrong; raises when the count itself is wrong,
    because then no verdict can rest on it."""
    try:
        text = (OUTPUT / "journal-writes.txt").read_text(encoding="utf-8")
    except OSError as error:
        raise InstrumentError("Renode did not write journal-writes.txt") from error
    noted = {match[1]: (int(match[2]), int(match[3])) for match in map(WRITES.fullmatch, text.splitlines()) if match}
    if set(noted) != {"START", "CUT", "RESET", "END"}:
        raise InstrumentError(f"journal-writes.txt has the notes {sorted(noted)}")
    uncounted = disorder = ""
    for boot, before, after, first, last in (
        (1, start, dumps["CUT"], "START", "CUT"), (2, dumps["RESET"], dumps["END"], "RESET", "END"),
    ):
        old, new = scan_journal(before).newest, scan_journal(after).newest
        records = (new.generation if new else 0) - (old.generation if old else 0)
        erases = (new.erase_count if new else 0) - (old.erase_count if old else 0)
        explained = 40 * records + 4096 * erases
        counted, late = (noted[last][i] - noted[first][i] for i in (0, 1))
        if counted > explained:
            uncounted = uncounted or (
                f"Renode counted {counted} bytes written to the journal in boot {boot}, its records "
                f"and erases account for {explained}: flash was written past ghost_storage")
        if counted < explained and recovery_ok:
            raise InstrumentError(f"Renode counted {counted} journal bytes in boot {boot}, but {explained} were written")
        if late:
            disorder = disorder or (
                f"boot {boot} wrote {late} bytes of a record after its commit word: a power cut "
                "between the two would leave a committed record with a wrong body")
    return uncounted, disorder


def extract_journal_dump(text: str, name: str) -> bytes:
    """Return the 8 KiB Renode printed for dump ``name``; raise when it is missing.

    Only Renode writes renode.log, so a missing or short dump is a failure of the
    harness and never the participant's.
    """
    start_marker = f"GT20-JOURNAL-{name}-BEGIN"
    end_marker = f"GT20-JOURNAL-{name}-END"
    clean = ANSI_ESCAPE.sub("", text)
    # Renode's asynchronous log lines can be interleaved into the monitor
    # echo/read output; remove them before locating the markers and bytes.
    clean = re.sub(
        r"\d{2}:\d{2}:\d{2}\.\d+\s+\[[A-Z]+\][^\n]*", "", clean
    )
    clean = "".join(clean.splitlines())
    start = clean.find(start_marker)
    if start < 0:
        raise InstrumentError(f"marker {start_marker} not found in renode.log")
    end = clean.find(end_marker, start + len(start_marker))
    if end < 0:
        raise InstrumentError(f"marker {end_marker} not found after {start_marker}")
    values = [
        int(match, 16)
        for match in HEX_BYTE.findall(clean[start + len(start_marker) : end])
    ]
    if len(values) != JOURNAL_SIZE:
        raise InstrumentError(
            f"journal dump between {start_marker} and {end_marker} has "
            f"{len(values)} bytes, expected {JOURNAL_SIZE}"
        )
    return bytes(values)


def tag_epochs(sightings: list[tuple[int, int, int, int]], tag: int) -> set[int]:
    return {epoch for _, seen, epoch, _ in sightings if seen == tag}


def boot_error(
    who: str,
    before: bytes,
    after: bytes,
    seed: int,
    heard: set[int] | None,
) -> str:
    """Judge one boot from two flash dumps and the epochs the gateways heard.

    ``heard`` is the set of epochs heard after this boot, or None for a machine the
    gateways do not track (the clone).  Returns "" when the boot wrote the record
    the statement requires, wrote nothing else, and the tag stayed on air inside
    its reserved leases.
    """
    scan = scan_journal(before)
    boot = expected_boot(scan)
    error = boot_record_error(before, after, seed)
    if error:
        return f"{who}: {error}; flash before the boot: {record_summary(scan)}"
    first = boot["epoch"]
    if heard is None:
        # Not on the gateways' list: at most the renewals the run time allows.
        renewals = range((DURATION // EPOCH_SECONDS) // LEASE_EPOCHS + 1)
    else:
        if first not in heard:
            return (
                f"{who}: no gateway heard the first epoch {first} after the boot; "
                f"epochs heard: {sorted(heard)}"
            )
        # The last epoch can start too late to be heard.
        last = max(heard)
        renewals = range((last - first) // LEASE_EPOCHS, (last + 1 - first) // LEASE_EPOCHS + 1)
    if any(journal_after(before, seed, count) == after for count in renewals):
        return ""
    newest = scan_journal(after).newest
    if heard and newest is not None and max(heard) >= newest.resume_epoch:
        return (
            f"{who}: a gateway heard epoch {max(heard)}, but the newest record "
            f"(page {newest.page} slot {newest.slot}) only covers epochs below "
            f"{newest.resume_epoch}"
        )
    wanted = journal_after(before, seed, max(renewals))
    offset = next(index for index in range(JOURNAL_SIZE) if wanted[index] != after[index])
    page, rest = divmod(offset, 4096)
    return (
        f"{who}: page {page} slot {rest // 40} (offset {offset}) holds "
        f"0x{after[offset]:02x}, expected 0x{wanted[offset]:02x}: the flash holds more "
        "or other records than the leases of this run"
    )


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
    start: bytes,
    dumps: dict[str, bytes],
    sightings: list[tuple[int, int, int, int]],
    tag_fatal_lines: list[str],
) -> tuple[bool, str]:
    """Judge tag 1's two boots from Renode's flash dumps and the gateways.

    ``start`` is the flash tag 1 started the run with.  The tag's own UART lines
    can only make this check fail, never pass.
    """
    if tag_fatal_lines:
        return False, "the tag stopped after the power cut: " + tag_fatal_lines[0]
    seed = seed_for_tag(RESET_TAG)
    first = expected_boot(scan_journal(start))
    second = expected_boot(scan_journal(dumps["RESET"]))
    heard = tag_epochs(sightings, RESET_TAG)
    stray = sorted(
        epoch
        for epoch in heard
        if epoch < second["epoch"]
        and not first["epoch"] <= epoch < first["lease_end"]
    )
    error = boot_error(
        f"tag {RESET_TAG}, boot 1",
        start,
        dumps["CUT"],
        seed,
        {epoch for epoch in heard if epoch < min(first["lease_end"], second["epoch"])},
    )
    if not error and stray:
        error = (
            f"tag {RESET_TAG}: a gateway heard epoch {stray[0]}, which is in no lease of this "
            f"run: boot 1 reserved epochs {first['epoch']} to {first['lease_end'] - 1}, and boot 2 "
            f"has to resume at epoch {second['epoch']}"
        )
    if not error:
        error = boot_error(
            f"tag {RESET_TAG}, boot 2 after the power cut",
            dumps["RESET"],
            dumps["END"],
            seed,
            {epoch for epoch in heard if epoch >= second["epoch"]},
        )
    if error:
        return False, error
    boots = split_tag_boots(tag_lines)
    if len(boots) >= 2 and boots[-1]["states"]:
        state = boots[-1]["states"][0]
        reported = (int(state.group("epoch")), state.group("recovered") == "1")
        if reported != (second["epoch"], second["recovered"]):
            return False, (
                f"tag {RESET_TAG} reports epoch={reported[0]} "
                f"recovered={int(reported[1])} after the power cut, its flash says "
                f"epoch={second['epoch']} recovered={int(second['recovered'])}"
            )
    newest = scan_journal(dumps["END"]).newest
    return True, (
        f"boot 1 at epoch {first['epoch']}, boot 2 at epoch {second['epoch']}; "
        f"before boot 2: {record_summary(scan_journal(dumps['RESET']))}; "
        f"end record page {newest.page} slot {newest.slot} generation "
        f"{newest.generation} resume_epoch {newest.resume_epoch} "
        f"erase_count {newest.erase_count}"
    )


def other_boots_check(
    clean_start: bytes,
    dumps: dict[str, bytes],
    sightings: list[tuple[int, int, int, int]],
) -> tuple[bool, str]:
    """A clean reboot (tag 2) and a boot on blank flash (the clone)."""
    if TAG_COUNT >= 2:
        error = boot_error(
            f"tag {CLEAN_TAG}, "
            + ("clean reboot" if FIELD_HISTORY else "boot on blank flash"),
            clean_start,
            dumps["CLEAN"],
            seed_for_tag(CLEAN_TAG),
            tag_epochs(sightings, CLEAN_TAG),
        )
        if error:
            return False, error
    error = boot_error(
        "clone, boot on blank flash",
        bytes(empty_journal()),
        dumps["FRESH"],
        seed_for_tag(CLONE_ID),
        None,
    )
    if error:
        return False, error
    return True, (
        f"tag {CLEAN_TAG} resumed at epoch {expected_boot(scan_journal(clean_start))['epoch']}, "
        "the clone started at epoch 0"
    )


def rotation_gap(epochs: set[int]) -> str:
    """Why these epochs, heard from a tag that never lost power, are no rotation."""
    # Every epoch that is on air for its full 2 s: about 20 packets each.
    needed = max(2, DURATION // EPOCH_SECONDS)
    if len(epochs) < needed:
        return f"{len(epochs)} epochs heard, expected at least {needed}"
    if max(epochs) - min(epochs) + 1 != len(epochs):
        return f"epochs {sorted(epochs)} are not consecutive"
    return ""


def run_windows() -> list[dict]:
    """What the run does to the fleet and when, as the statement tells it."""
    replay = {
        "label": "replayed epoch-0 packets",
        "start": float(POWER_CUT_SECOND),
        "end": float(DURATION),
        "checks": ["captured authorized traffic is rejected as replay"],
    }
    if LEVEL == 1:
        return [replay]
    return [
        {
            "label": f"power cut and reboot of tag {RESET_TAG}",
            "start": float(POWER_CUT_SECOND),
            "end": float(POWER_CUT_SECOND),
            "checks": [JOURNAL_CHECKS[0], JOURNAL_CHECKS[1]],
        },
        replay,
    ]


# The machines that run the participant's firmware (generate_swarm_resc.py): every tag, the
# clone and the replay attacker.  The gateways are ours.
PARTICIPANTS = r"(?:tag|rogue|replay)-\d+"


def recorded() -> dict:
    """What labkit.resc wrote about the Renode process, or nothing."""
    try:
        return json.loads((OUTPUT / "renode-run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def how_it_ended():
    """labkit's judgement of the ending, from Renode's exit and what each gateway logged last.

    A gateway prints GHOST_CLOCK every 250 ms by its own clock, whatever it hears.  The
    tags' logs do not count: they hold the participant's code."""
    sys.path.insert(0, os.environ.get("LABKIT_DIR", "/opt/labkit"))
    from labkit import completion

    try:
        run = json.loads((OUTPUT / "renode-run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return completion.Completion("platform", "nothing recorded how Renode ended", None, float(DURATION))
    gateways = [
        completion.TrustedLog(
            f"gateway {number}", OUTPUT / f"gateway-{number}.log", boot=r"GHOST_GATEWAY_READY ",
            stamp=rf"GHOST_CLOCK gateway={number} t=(\d+)$", unit_s=1e-3, within_s=0.5,
        )
        for number in range(GATEWAY_COUNT)
    ]
    return completion.judge(run, gateways, planned_s=float(DURATION), participants=PARTICIPANTS)


def validate(checks: list[dict], errors: list[str]) -> dict:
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
            expected_totals = protocol_suite_totals()
            if not expected_totals:
                errors.append("suite totals could not be read from test_protocol_contract.c")
            missing_summary = summary_mismatch(log, expected_totals)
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
        SUITE_LABEL,
        protocol_passed,
        protocol_detail,
    )

    note = OUTPUT / "infrastructure-error.txt"
    if note.exists():
        errors.append(note.read_text(encoding="utf-8", errors="replace").strip())
    twin_ran = (OUTPUT / "renode.log").exists() or any(OUTPUT.glob("gateway-*.log"))
    stage, skip_reason = ("", "") if twin_ran else twin_skip_reason(OUTPUT)
    if not twin_ran and not stage and not errors:
        errors.append("the firmware was built, but the twin left no log")
    if twin_ran:
        # First of all: the logs of a run that ended early hold nothing bad.
        ending = how_it_ended()
        about = {
            "ended_early_by": ending.cause,
            "last_trusted_event_s": ending.reached_s,
            "planned_s": ending.planned_s,
        }
        # What the run cost and where: processor seconds and the participant machines' busy shares at the
        # pace marks (generate_swarm_resc.py), kept with the results.
        about |= {f"renode_{key}": recorded().get(key)
                  for key in ("cpu_seconds", "busy", "busy_last", "slice_cpu", "open_cpu", "slice_busy")}
        about = {key: value for key, value in about.items() if value not in ("", None)}
        firmware_ended_it = ending.cause == "firmware"
        add_check(
            checks, RUN_LABEL, None if ending.cause == "platform" else ending.complete, ending.text,
            group="robustness", at=ending.reached_s, evidence=ending.evidence,
            hint="Look for a loop that never returns or polls a register.",
        )
        if not ending.complete:
            if not firmware_ended_it:
                errors.append(ending.text)
            for label in run_labels(LEVEL):
                if label in (SUITE_LABEL, RUN_LABEL):
                    continue
                if firmware_ended_it:
                    add_check(checks, label, None, "not run: the simulation did not finish", not_run=True)
                else:
                    add_check(checks, label, None, "not judged: the simulation did not finish")
            return {"stopped_at": "emulated run" if firmware_ended_it else "", "ending": about}
    else:
        about = {}
        add_check(checks, RUN_LABEL, None, f"not run: {skip_reason}", not_run=True)

    seen_tags: set[int] = set()
    ready_gateways: set[int] = set()
    summaries: dict[int, dict[str, int]] = {}
    fatal_lines: list[str] = []
    gateway_sightings: list[tuple[int, int, int, int]] = []
    attacker_refused = 0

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
                seen_tags.add(int(match.group("tag")))
                gateway_sightings.append(
                    (
                        gateway,
                        int(match.group("tag")),
                        int(match.group("epoch")),
                        int(match.group("eid"), 16),
                    )
                )
            match = REPLAY.search(line)
            if match and (int(match.group("tag")), int(match.group("epoch"))) == (RESET_TAG, 0):
                attacker_refused += 1
            match = SUMMARY.search(line)
            if match:
                summaries[gateway] = {
                    key: int(match.group(key))
                    for key in ("unique", "valid", "rotations", "rogues", "replays")
                }
    if twin_ran and len(ready_gateways) != GATEWAY_COUNT:
        errors.append(
            f"only {len(ready_gateways)} of {GATEWAY_COUNT} trusted gateways started"
        )

    expected_tags = set(range(TAG_BASE + 1, TAG_BASE + TAG_COUNT + 1))
    missing = sorted(expected_tags - seen_tags)
    # Tag 1 loses power: which epochs it may use is judged by the recovery check.
    # Here only their number counts: two before the cut at 3 s, and the full ones
    # after it.
    needed_reset = 2 + (DURATION - POWER_CUT_SECOND) // EPOCH_SECONDS
    gaps = {}
    for tag in sorted(expected_tags):
        epochs = tag_epochs(gateway_sightings, tag)
        gap = (
            (
                ""
                if len(epochs) >= needed_reset
                else f"{len(epochs)} epochs heard, expected at least {needed_reset}"
            )
            if tag == RESET_TAG and LEVEL > 1
            else rotation_gap(epochs)
        )
        if gap:
            gaps[tag] = gap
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

    blank = bytes(empty_journal())
    reset_start = clean_start = blank
    if FIELD_HISTORY and twin_ran:
        reset_start = reset_tag_history(seed_for_tag(RESET_TAG), SECTOR).image
        clean_start = clean_tag_history(seed_for_tag(CLEAN_TAG), SECTOR).image
    dumps: dict[str, bytes] = {}
    dump_error = ""
    if twin_ran and LEVEL > 1:
        renode_path = OUTPUT / "renode.log"
        renode_text = (
            renode_path.read_text(encoding="utf-8", errors="replace")
            if renode_path.exists()
            else ""
        )
        try:
            for name in DUMPS:
                if name != "CLEAN" or TAG_COUNT >= 2:
                    dumps[name] = extract_journal_dump(renode_text, name)
        except InstrumentError as error:
            dump_error = str(error)
            errors.append(dump_error)
    recovery_ok: bool | None = None
    others_ok: bool | None = None
    recovery_detail = others_detail = f"not judged: {dump_error}"
    if dumps and not dump_error:
        recovery_ok, recovery_detail = journal_recovery_check(
            tag_lines, reset_start, dumps, gateway_sightings, tag_fatal_lines
        )
        others_ok, others_detail = other_boots_check(clean_start, dumps, gateway_sightings)
    energy_ok, energy_detail, units = energy_check(
        tag_lines,
        end_scan=scan_journal(dumps["END"]) if "END" in dumps else None,
        start_scan=scan_journal(reset_start),
    )

    if COUNT_WRITES and dumps and not dump_error:
        try:
            uncounted, disorder = journal_writes(reset_start, dumps, recovery_ok)
            if uncounted and energy_ok:
                energy_ok, energy_detail = False, uncounted
            if disorder and recovery_ok:
                recovery_ok, recovery_detail = False, disorder
        except InstrumentError as error:
            errors.append(str(error))

    # Only the gateways are asked: the tag's own log is not evidence.
    fleet_alive = valid_total > 0 and bool(registered_seen)
    fleet_checks: list[tuple[str, bool | None, str]] = [
        (
            "all observer gateways boot",
            len(ready_gateways) == GATEWAY_COUNT or None,
            f"ready={len(ready_gateways)}/{GATEWAY_COUNT}",
        ),
        (
            "entire authorized fleet is discoverable",
            not missing,
            "all tags seen" if not missing else f"missing={missing}",
        ),
        (
            "every stable identity rotates on air",
            not gaps,
            "all tags rotated"
            if not gaps
            else "; ".join(f"tag {tag}: {gap}" for tag, gap in list(gaps.items())[:3]),
        ),
        (
            "unregistered clone traffic is rejected",
            fleet_alive and rogue_total > 0,
            f"rogue_packets={rogue_total}" if fleet_alive else NOT_REACHED,
        ),
        (
            "captured authorized traffic is rejected as replay",
            attacker_refused > 0,
            f"replay_packets={replay_total}"
            if attacker_refused
            else f"no gateway refused the attacker's epoch-0 packet of tag {RESET_TAG} "
            f"(replay_packets={replay_total})",
        ),
        (
            "power-cut recovery never reuses a ratchet epoch",
            recovery_ok,
            recovery_detail,
        ),
        ("flash and advertising energy stays within budget", energy_ok, energy_detail),
        ("clean reboot and fresh tag store the right lease", others_ok, others_detail),
        (
            "no firmware fatal errors",
            not fatal_lines,
            "none" if not fatal_lines else "; ".join(fatal_lines[:3]),
        ),
    ]
    late = sorted(gaps)[:1]
    shown = {
        "entire authorized fleet is discoverable": {
            "expected": f"packets of tags {TAG_BASE + 1} to {TAG_BASE + TAG_COUNT} accepted",
            "actual": "none accepted from " + ", ".join(f"tag {tag}" for tag in missing[:6]),
        },
        "every stable identity rotates on air": {
            "expected": f"tag {late[0]}: at least "
            f"{needed_reset if late[0] == RESET_TAG and LEVEL > 1 else max(2, DURATION // EPOCH_SECONDS)}"
            " consecutive epochs heard" if late else "",
            "actual": f"epochs {sorted(tag_epochs(gateway_sightings, late[0]))}" if late else "",
        },
        "unregistered clone traffic is rejected": {
            "expected": "at least 1 refused packet of the clone" if fleet_alive else "",
            "actual": str(rogue_total) if fleet_alive else "",
        },
        "captured authorized traffic is rejected as replay": {
            "expected": f"at least 1 refused epoch-0 packet of tag {RESET_TAG}",
            "actual": str(attacker_refused),
        },
        "flash and advertising energy stays within budget": {
            "expected": f"at most {ENERGY_BUDGET} units, equal to the counted ones",
            "actual": "" if units is None else f"{units} units",
        },
        "power-cut recovery never reuses a ratchet epoch": {"at": [float(POWER_CUT_SECOND)]
                                                            if "boot 2" in recovery_detail else None},
    }
    for label, passed, detail in fleet_checks:
        if LEVEL == 1 and label in JOURNAL_CHECKS:
            continue
        if twin_ran:
            add_check(checks, label, passed, detail, **shown.get(label, {}))
        else:
            add_check(checks, label, None, f"not run: {skip_reason}", not_run=True)

    return {
        "stopped_at": stage,
        "ending": about,
        "windows": run_windows() if twin_ran else [],
        "seen_tags": len(expected_tags & seen_tags),
        "rotated_tags": len(expected_tags - set(gaps)),
        "valid_packets": valid_total,
        "rogue_packets": rogue_total,
        "replay_packets": replay_total,
        "power_cut_recovered": bool(recovery_ok),
        "energy_units": units,
    }


def main() -> int:
    checks: list[dict] = []
    errors: list[str] = []
    facts = {
        "seen_tags": 0,
        "rotated_tags": 0,
        "valid_packets": 0,
        "rogue_packets": 0,
        "replay_packets": 0,
        "power_cut_recovered": False,
        "energy_units": None,
    }
    try:
        facts |= validate(checks, errors)
    except Exception as error:  # noqa: BLE001 - a crash here is never the participant's
        traceback.print_exc()
        errors.append(f"the validator stopped: {type(error).__name__}: {error}")
    void = bool(errors)
    result = {
        "scenario": "GhostTag Apocalypse",
        "sector": SECTOR,
        "tag_count": TAG_COUNT,
        "level": LEVEL,
        "gateway_count": GATEWAY_COUNT,
        "field_history": FIELD_HISTORY,
        "energy_budget": ENERGY_BUDGET,
        **facts,
        "checks": checks,
        "void": void,
        "infrastructure_errors": errors,
        "passed": not void and bool(checks) and all(check["passed"] for check in checks),
    }
    (OUTPUT / "validation.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    for error in errors:
        print(f"[VOID] the run could not be judged: {error}")
    units = facts["energy_units"]
    print(
        "GHOST_VALIDATION "
        + " ".join(
            [
                f"passed={int(result['passed'])}",
                f"sector={SECTOR}",
                f"tags={result['seen_tags']}/{TAG_COUNT}",
                f"rotated={result['rotated_tags']}/{TAG_COUNT}",
                f"valid={result['valid_packets']}",
                f"rogues={result['rogue_packets']}",
                f"replays={result['replay_packets']}",
                f"recovered={int(result['power_cut_recovered'])}",
                f"energy={'none' if units is None else units}/{ENERGY_BUDGET}",
                f"void={int(void)}",
            ]
        )
    )
    return 3 if void else 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
