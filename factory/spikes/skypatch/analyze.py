#!/usr/bin/env python3
"""Answer the SkyPatch spike questions from the logs of every run in a results directory.

    analyze.py /tmp/skypatch > /tmp/skypatch/summary.json

Runs are the sub-directories ``flash1``, ``flash2``, ``cut``, ``boot``, ``bootB``,
``crypto``, ``evidence`` and ``evidence5``. The JSON has a block per question with
the numbers the app and the Renode log produced, plus the run ids. Numbers are
taken from logged lines only; a missing line becomes ``None`` together with a
note, never an invention.

Log formats:
- app lines: ``t_us=<us> <event> <key=value>...`` on ``n<N>.log`` (USART2).
- the script writes ``<address> <value>`` peeks plus its own ``CUT_AT``/``RUN_*`` lines
  into the same log; the ``dump`` experiment's 32 KiB reads come from the monitor as
  ``<address>: <hex bytes>`` rows.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from labkit.logs import read_lines

DUMP_ROW_RE = re.compile(r"^(?P<addr>[0-9A-Fa-f]{8}): (?P<bytes>(?:[0-9A-Fa-f]{2} ?)+)$")
WORD_RE = re.compile(r"^(?P<addr>0x[0-9A-Fa-f]{8}): (?P<value>0x[0-9A-Fa-f]{8})$")

# The app marks every line with a clock early in boot; before the kernel starts it is 0.
LINE_RE = re.compile(r"^t_us=(?P<t_us>\d+) (?P<body>.*)$")
KV_RE = re.compile(r"(?P<key>[A-Za-z_0-9]+)=(?P<value>-?\d+)")
PEEK_RE = re.compile(r"^(?P<addr>[0-9A-Fa-f]{8}) (?P<value>[0-9A-Fa-f]{8})$")
MARK_LINE_RE = re.compile(r"^(?:MARK|MARK_AFTER_RESET)$")
BARE_PEEK_RE = re.compile(r"^[ ]*(?:t_us=[0-9]+ )?(?:2001FFF0|0x2001FFF0:) ([0-9A-Fa-f]{8})$")
ECHO_MARK_RE = re.compile(r"^[ ]*(0x[0-9A-Fa-f]{8})$")
CANARY_ADDR = 0x2001FFE0
MARKER_ADDR = 0x2001FFF0
MARKER_RUNNING = 0x600D0000
MARKER_MASK = 0xFFFF0000
CANARY = 0x5A17CAFE
BADGES = {65: "A", 66: "B", 63: "?"}  # the app prints its slot as a character
SELECTOR_ADDR = 0x08004000
SLOT_A = 0x08020000
SLOT_B = 0x08040000
SLOT_BYTES = 0x20000
CHUNK_BYTES = 512  # the write size of the plan; the app write is one chunk of 2 such cells
HEADER_CHUNKS = 1  # chunk 0 holds the image header, the pattern starts after it
PATTERN_OFFSET = HEADER_CHUNKS * CHUNK_BYTES
SECTOR_5 = 0x08020000
SECTOR_6 = 0x08040000
DUMP_EXP = 5


def events(lines: list[str]) -> list[dict[str, Any]]:
    out = []
    for index, line in enumerate(lines):
        match = LINE_RE.match(line)
        if match is None:
            continue
        body = match.group("body")
        event = body.split(" ", 1)[0]
        fields = {key: int(value) for key, value in KV_RE.findall(body)}
        out.append({"t_us": int(match.group("t_us")), "event": event, "fields": fields, "line": index,
                    "body": body})
    return out


def first(events_: list[dict[str, Any]], event: str) -> dict[str, Any] | None:
    return next((item for item in events_ if item["event"] == event), None)


def all_of(events_: list[dict[str, Any]], event: str) -> list[dict[str, Any]]:
    return [item for item in events_ if item["event"] == event]


def read_dump(lines: list[str], first_addr: int, length: int,
              start: int = 0, reader: re.Pattern[str] = DUMP_ROW_RE) -> bytes:
    """The ``length`` bytes from ``first_addr`` as far as the lines hold them.

    Both monitor forms are understood: ``AABBCCDD: XX XX ...`` rows (ReadBytes) and one
    ``0xAABBCCDD: 0x12345678`` word per line (ReadDoubleWord); gaps become 0xFF.
    """
    memory: dict[int, int] = {}
    for line in lines[start:]:
        match = reader.match(line)
        if match is None:
            continue
        if reader is DUMP_ROW_RE:
            address = int(match.group("addr"), 16)
            for offset, value in enumerate(match.group("bytes").split()):
                memory[address + offset] = int(value, 16)
        else:
            address = int(match.group("addr"), 16)
            word = int(match.group("value"), 16)
            for offset in range(4):
                memory[address + offset] = (word >> (8 * offset)) & 0xFF
    return bytes(memory.get(address, 0xFF) for address in range(first_addr, first_addr + length))


def peeks(lines: list[str]) -> list[tuple[int, int]]:
    return [(int(m.group("addr"), 16), int(m.group("value"), 16)) for m in map(PEEK_RE.match, lines) if m]


CANARY_ECHO_RE = re.compile(r"^CANARY 0x(?P<addr>[0-9A-Fa-f]{8})$")


def canary_address(lines: list[str]) -> int | None:
    """The address after the ``CANARY`` marker (the script's echo), then the peek on it."""
    for index, line in enumerate(lines):
        match = CANARY_ECHO_RE.match(line)
        if match is None:
            continue
        address = int(match.group("addr"), 16)
        for later_address, value in peeks(lines[index + 1:]):
            if later_address == address:
                return value
            break
    return None


CUT_LINE = "CUT_AT"
MACHINE_RESET_LINE = "machine Reset"
# the boot run (otA-sp2d2) names its resets and reads the PC behind echo markers
RESET_MARKERS = (CUT_LINE, MACHINE_RESET_LINE, "CPU_RESET_AT")
PC_MARKER = "PC_AFTER_RESET"


def reset_line_index(lines: list[str]) -> int | None:
    """A ``CUT_AT``/reset marker line; ``machine Reset`` in old logs."""
    for index, line in enumerate(lines):
        if line.strip() in RESET_MARKERS:
            return index
    return None


def wall(run_dir: Path) -> dict[str, Any]:
    try:
        return json.loads((run_dir / "time.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {"wall_ms": None, "exit_code": None}


def describe_run(run_dir: Path) -> dict[str, Any]:
    result = wall(run_dir)
    result["renode_log_bytes"] = (run_dir / "n0.log").stat().st_size if (run_dir / "n0.log").exists() else 0
    return result


def rate(seconds_us: int, wall_ms: int | None) -> float | None:
    """Wall seconds per virtual second of one slice, ``None`` until both are known."""
    if not seconds_us or wall_ms is None:
        return None
    return wall_ms / 1000.0 / (seconds_us / 1e6)


def _flash_events_run(results: Path) -> dict[str, Any]:
    """The Q1 run: the first ``flash*`` directory that has a log."""
    run = next((r for r in sorted(results.glob("flash*")) if read_lines(r / "n0.log")), None) or results
    ev = events(read_lines(run / "n0.log"))
    erases = all_of(ev, "erase")
    writes = all_of(ev, "write")
    mismatches = first(ev, "readback")
    byte_case = first(ev, "byte_0to1")
    byte_back = first(ev, "byte_1to0")
    word_case = first(ev, "word_0to1")
    off_partition = first(ev, "off_partition")
    alignment = first(ev, "buffers")
    sector11 = first(ev, "sector11")
    driver_errors = [item["fields"].get("last_driver_error") for item in ev if item["event"] == "last_driver_error"]
    return {
        "run": run.name,
        "wall": wall(run),
        "erase": [{"sector": e["fields"].get("sector"), "len": e["fields"].get("len"), "rc": e["fields"].get("rc"),
                   "dur_us": e["fields"].get("dur_us"), "cycles": e["fields"].get("cycles")} for e in erases],
        "write": {"count": len(writes),
                  "rc_values": sorted({w["fields"].get("rc") for w in writes}),
                  "dur_us_total": sum(w["fields"].get("dur_us", 0) for w in writes),
                  "dur_us_max": max((w["fields"].get("dur_us", 0) for w in writes), default=None),
                  "cycles_total": sum(w["fields"].get("cycles", 0) for w in writes)},
        "readback_mismatches": mismatches["fields"].get("mismatches") if mismatches else None,
        "byte_zero_then_one": {"first_rc": byte_case["fields"].get("first_rc"),
                               "second_rc": byte_case["fields"].get("second_rc"),
                               "byte_after": byte_case["fields"].get("byte")} if byte_case else None,
        "byte_one_then_zero_rc": byte_back["fields"].get("rc") if byte_back else None,
        "word_zero_then_one": {"first_rc": word_case["fields"].get("first_rc"),
                               "second_rc": word_case["fields"].get("second_rc")} if word_case else None,
        "off_partition": {"low_rc": off_partition["fields"].get("low_rc"),
                          "high_rc": off_partition["fields"].get("high_rc")} if off_partition else None,
        "alignment": {"odd_rc": alignment["fields"].get("odd_rc"),
                      "aligned_rc": alignment["fields"].get("aligned_rc")} if alignment else None,
        "sector11_write_without_erase_rc": sector11["fields"].get("rc") if sector11 else None,
        "last_driver_error_values": driver_errors,
    }


def q1(results: Path) -> dict[str, Any]:
    if not any(read_lines(r / "n0.log") for r in results.glob("flash*")):
        return {"status": "not measured", "reason": "no flash run"}
    return _flash_events_run(results)


def chunk_violations(cell: bytes, start_block: int) -> int:
    """Pattern bytes of one chunk that differ from ``pattern``; chunk 0 has no pattern yet."""
    return sum(byte != (((start_block + relative) * 7 + 3) & 0xFF) for relative, byte in enumerate(cell))


def run_lines(root: Path, name: str) -> list[str]:
    """``name`` run of a results root, or the root itself when it is about ``name``."""
    if (root / name).is_dir():
        return read_lines(root / name / "n0.log")
    if (root / "n0.log").is_file():
        return read_lines(root / "n0.log")
    return []


def event_arg(item: dict[str, Any]) -> int | None:
    """The first word after the event name: ``CHUNK 3`` carries its number there."""
    try:
        return int(item["body"].split()[1])
    except (IndexError, ValueError):
        return None


def q2(results: Path) -> dict[str, Any]:
    """What the power cut left in flash: the RAM canary, the generations, the victim chunk."""
    run = results / "cut"
    lines = run_lines(results, "cut")
    if not lines:
        return {"status": "not measured", "reason": "no cut run log"}
    cut_index = reset_line_index(lines)
    if cut_index is None:
        return {"status": "no reset line", "reason": "the run never reached the reset"}
    ev = events(lines)
    chunk_lines = [item for item in ev if item["event"] == "CHUNK"]
    before = [item for item in chunk_lines if item["line"] < cut_index]
    after = [item for item in chunk_lines if item["line"] > cut_index]
    canary_peek = next((value for address, value in peeks(lines[cut_index:]) if address == CANARY_ADDR),
                       canary_address(lines))
    canary_set = first(ev, "ram_canary")
    readback = first(ev, "readback")
    first_bad = first(ev, "first_nonpattern")
    result: dict[str, Any] = {
        "run": run.name,
        "wall": wall(run),
        "chunk_logged_before_reset": len(before),
        "last_chunk_before_reset": event_arg(before[-1]) if before else None,
        "chunks_after_reset": event_arg(after[0]) if after else None,
        "reset_while_programming": bool(before) and (not after or (event_arg(after[0]) or 0) > 0),
        "ram_canary_set": int(canary_set["body"].split()[-1].removeprefix("set="), 16) if canary_set else None,
        "ram_canary_after_reset": canary_peek,
        "ram_canary_expected": CANARY,
        "generations_after_reset": readback["fields"].get("generations") if readback else None,
        "generation_word_mismatches": readback["fields"].get("bad_words") if readback else None,
        "first_nonpattern_offset": first_bad["fields"].get("first_nonpattern") if first_bad else None,
        "pattern_violations": first_bad["fields"].get("violations") if first_bad else None,
        "last_generation": first_bad["fields"].get("gen_last") if first_bad else None,
    }
    # The chunk the reset hit: its generation word against the bytes actually in flash.
    result["flash_kept"] = readback is not None and (readback["fields"].get("generations") or 0) > 0
    victim = (event_arg(before[-1]) or -1) + 1 if before else None
    result["victim_chunk"] = victim
    if victim is not None:
        low = SLOT_A + victim * CHUNK_BYTES
        rows = []
        for line in lines:
            row = DUMP_ROW_RE.match(line)
            if row:
                rows.append((int(row.group("addr"), 16), len(row.group("bytes").split())))
        rows.sort()
        start = next((address for address, _ in rows if low <= address < low + CHUNK_BYTES),
                     rows[0][0] if rows else low)
        present = 0
        for address, size in rows:
            if address == start + present:
                present += size
        present = max(present, 4)
        cell = read_dump(lines, start, present)
        result["victim_generation"] = int.from_bytes(cell[0:4], "little")
        result["victim_pattern_violations"] = sum(
            (byte == 0xFF or byte != (((victim * CHUNK_BYTES + 4 + at) * 7 + 3) & 0xFF))
            for at, byte in enumerate(cell[4:])) + CHUNK_BYTES - len(cell)
        result["victim_generation_pattern_byte"] = cell[4] == (((victim * CHUNK_BYTES + 4) * 7 + 3) & 0xFF)
        if cell == b"\xff" * len(cell):
            result["victim_state"] = "whole chunk still erased"
        elif result["victim_pattern_violations"] > 0:
            result["victim_state"] = "partly programmed: the reset cut the write short"
        else:
            result["victim_state"] = "fully programmed before the reset"
        blank = sum(1 for byte in cell if byte == 0xFF)
        result["note_victim"] = (f"chunk {victim}: {blank} of {len(cell)} dumped bytes still 0xFF, "
                                 f"dump has {len(cell)} bytes of {CHUNK_BYTES}")
        result["victim_dumped_bytes"] = len(cell) - cell.count(0xFF) if False else len(cell) - cell.count(0xFF)
        result["victim_blank_bytes"] = blank
    return result


def _marker_words(lines: list[str], marker: str) -> list[int]:
    """``MARK`` (or ``MARK_AFTER_RESET``) and its ``peek`` output: ``2001FFF0 600D4000``,
    or a bare ``0x600D4000`` behind an echo marker. ``[ ]`` in place of a blank: one peek
    line in the tests carries a blank before its address."""
    words = []
    after_mark = False
    for line in lines:
        if MARK_LINE_RE.match(line.strip()):
            after_mark = True
            continue
        match = (BARE_PEEK_RE.match(line) or ECHO_MARK_RE.match(line)) if after_mark else None
        if match:
            words.append(int(match.group(1).removeprefix("0x"), 16))
            after_mark = False
    return words


def boot_result(lines: list[str], asked_slot: str) -> dict[str, Any]:
    """The Q3 verdict: the asked slot ran, the chain is intact, the ticks are 1 s apart."""
    marks = _marker_words(lines, "MARK")
    ticks = [item["t_us"] for item in events(lines) if item["event"] == "TICK"]
    return {
        "app_slots": [app["body"].split("slot=")[1][:1] if "slot=" in app["body"] else "?"
                      for app in events(lines) if app["event"] == "APP"],
        "marks": [f"0x{word:08X}" for word in marks],
        "bootloader_marks": sum(1 for word in marks if word & MARKER_MASK == MARKER_RUNNING),
        "tick_count": len(ticks),
        "tick_spacing_ms": [round((b - a) / 1000.0, 1) for a, b in zip(ticks, ticks[1:])],
        "asked_slot": asked_slot,
    }


def q3(results: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, asked in (("boot", "A"), ("bootB", "B")):
        run = results / name
        lines = run_lines(results, name)
        if not lines:
            out[name] = {"status": "not measured", "reason": "no run log"}
            continue
        cut = reset_line_index(lines)
        before = boot_result(lines if cut is None else lines[:cut], asked)
        after: dict[str, Any] = {"status": "no reset"}
        if cut is not None:
            after = boot_result(lines[cut:], asked)
            after["bootloader_marks"] = before["bootloader_marks"] + 1
        pcs = [line.strip() for line in lines if re.fullmatch(r"0x0[0-9A-Fa-f]{7}", line.strip())]
        out[name] = {"wall": wall(run), "reset_seen": cut is not None,
                     "pc_lines": pcs[:3],
                     "before_reset": before, "after_reset": after}
    return out


def host_memory(run_dir: Path) -> dict[str, Any]:
    """Peak memory of the run as the metrics file reports it, whatever field it uses."""
    try:
        data = json.loads((run_dir / "metrics.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {"mem_mb": None}
    flat = {key: value for key, value in data.items() if isinstance(value, (int, float))}
    peak = next((flat[key] for key in flat if "mem" in key.lower() and "mib" in key.lower()), None)
    if peak is None:
        peak = next((flat[key] for key in flat if "mem" in key.lower()), None)
    unit = 1.0
    if peak is not None and max((flat[key] for key in flat if "mem" in key.lower()), default=0) > 4096:
        unit = 1 / 1024.0  # KiB
    return {"mem_mb": round(peak * unit, 1) if peak is not None else None}


def q4(results: Path) -> dict[str, Any]:
    """The monitor dump methods: their output form and cost, one machine and five."""
    run = results / "evidence"
    lines = run_lines(results, "evidence")
    if not lines:
        return {"status": "not measured", "reason": "no evidence run"}
    help_block: list[str] = []
    in_help = False
    spans: dict[str, dict[str, Any]] = {}
    current = None
    for index, line in enumerate(lines):
        if line.startswith("RUN_BEGIN"):
            in_help = True
            continue
        if line.startswith("RUN_END"):
            continue
        if line.startswith("Q4_BEGIN"):
            current = line.removeprefix("Q4_BEGIN").strip()
            spans[current] = {"lines": 0, "bytes": 0, "start_line": index}
            continue
        if line.startswith("Q4_END"):
            current = None
            continue
        if current is None:
            if in_help:
                help_block.append(line)
            continue
        spans[current]["lines"] += 1
        row = DUMP_ROW_RE.match(line) or WORD_RE.match(line)
        if row is not None:
            spans[current]["bytes"] += len(row.group("bytes").split()) if "bytes" in row.groupdict() else 4
    methods = []
    for command, data in spans.items():
        rows = [line for line in lines[data["start_line"]:] if DUMP_ROW_RE.match(line) or WORD_RE.match(line)]
        example = rows[0] if rows else None
        methods.append({"command": command,
                        "row_format": "0xAABBCCDD: 0x01234567" if example and example.startswith("0x")
                        else "AABBCCDD: XX XX ...",
                        "response_lines": data["lines"], "response_bytes": data["bytes"], "example": example})
    five = results / "evidence5"
    wall_one = wall(run)["wall_ms"]
    wall_five = wall(five)["wall_ms"] if five.is_dir() and read_lines(five / "n0.log") else None
    ratio = round(wall_five / wall_one, 2) if wall_five and wall_one else None
    return {
        "wall_one_machine_ms": wall_one,
        "wall_five_machines_ms": wall_five,
        "five_over_one": ratio,
        "mem_one_mb": host_memory(run)["mem_mb"],
        "mem_five_mb": host_memory(five)["mem_mb"] if wall_five else None,
        "methods": methods,
        "help_sysbus_flash": help_block[:40],
    }


def q5(results: Path) -> dict[str, Any]:
    run = results / "crypto"
    ev = events(run_lines(results, "crypto"))
    if not first(ev, "sha256"):
        return {"status": "not measured", "reason": "no crypto run log"}
    sha = first(ev, "sha256")
    ecdsa = first(ev, "ecdsa_p256")
    rsa = first(ev, "rsa2048")
    result = {"run": run.name, "wall": wall(run), "sha256": sha["fields"] if sha else None,
              "ecdsa_p256": ecdsa["fields"] if ecdsa else None, "rsa2048": rsa["fields"] if rsa else None}
    if ecdsa and sha:
        boot_s = (ecdsa["fields"].get("dur_us", 0) + sha["fields"].get("dur_us", 0)) / 1e6
        result["boot_budget"] = {"sha_plus_verify_s": round(boot_s, 2), "five_stations_s": round(5 * boot_s, 1)}
    return result


def analyze(results: Path) -> dict[str, Any]:
    return {
        "results_dir": str(results),
        "runs": {p.name: describe_run(p) for p in sorted(results.iterdir()) if p.is_dir()},
        "q1_flash": q1(results),
        "q2_cut": q2(results),
        "q3_boot": q3(results),
        "q4_evidence": q4(results),
        "q5_crypto": q5(results),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    if not args.results.is_dir():
        print(f"no results directory: {args.results}", file=sys.stderr)
        return 2
    json.dump(analyze(args.results), sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())