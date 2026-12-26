#!/usr/bin/env python3
"""Replay tm24.log's frames through the Python TM24 chip and compare with the C# chip.

The C# model sees each SPI byte at the virtual time Renode calls Transmit(), which can be a
few microseconds after the CS falling edge and after the previous byte (the CPU executes
between register accesses); the CS rising edge can be later again.  tm24.py's Chip.frame()
has one start time and spaces bytes by BYTE_US; the replay below therefore drives the same
Python Chip (its advance_to, _read_reg, _write_reg and logging) with the times and CS rise of
each logged frame, with BYTE_US = 0 for the frame term.  It compares every MISO byte the C#
chip answered and every event line and its virtual time.  The plan file holds the seed,
level and forced faults of the C# run.

    oracle.py --log tm24.log --plan plan.txt [--json] [--end-us N]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import logparse  # noqa: E402
import plan as tm_plan  # noqa: E402
import tm24  # noqa: E402


def _cont_deltas(lines: list[str]) -> dict[int, int]:
    """First FIFO_PUSH delay after each CONT_START: 5800 us, or 5799 us when Renode's
    LimitTimer loses 1 us when arming.  Any other delay is left at 5800 so it shows."""
    deltas: dict[int, int] = {}
    times = []
    for line in lines:
        w = line.split()
        if len(w) < 2:
            continue
        times.append((int(w[0]), w[1]))
    for i, (t, kind) in enumerate(times):
        if kind != "CONT_START":
            continue
        for t2, kind2 in times[i + 1:]:
            if kind2 == "FIFO_PUSH":
                delta = t2 - t
                if delta in (5800, 5799):
                    deltas[t] = delta
                break
    return deltas


def _emulate_frame(chip: "tm24.Chip", frame: logparse.Frame,
                   cont_deltas: dict[int, int] | None = None) -> bytes:
    """tm24.Chip.frame() at the logged per-byte times and logged CS rise time."""
    chip.advance_to(frame.start_us)
    fn = chip.frame_no + 1
    chip.frame_no = fn
    chip.in_frame = True
    chip.frame_end = frame.cs_rise_us
    nbytes = len(frame.bytes)
    chip.log(f"CS_EDGE 0 frame={fn}")
    chip.log(f"FRAME_START n={fn}")
    ignoring = (chip.now < chip.reset_until) or (chip.now < chip.ff_end)
    if chip.now < chip.reset_until:
        reason = "reset"
    elif chip.now < chip.ff_end:
        reason = "boot_ff"
    else:
        reason = ""
    if ignoring:
        chip.ignored_frames += 1
        chip.log(f"IGNORED_FRAME n={fn} reason={reason} remaining_us="
                 f"{max(chip.reset_until, chip.ff_end) - chip.now}")
    cmd = None
    addr = 0
    reading = False
    latch = None
    data_index = 0
    miso = bytearray()
    for b in frame.bytes:
        chip.advance_to(b.t_us)
        if not chip.in_frame:
            chip.in_frame = True
        tx = b.tx
        rx = 0xFF if ignoring else 0
        if not ignoring:
            if b.n == 1:
                cmd = tx
                reading = bool(tx & 0x80)
                addr = tx & 0x3F
                if tx & 0x40:
                    chip.log(f"BAD_CMD frame={fn} tx=0x{tx:02x}")
                rx = 0
            elif reading:
                first = (data_index == 0)
                if first and addr in (tm24.REG_RAW_P, tm24.REG_RAW_T):
                    latch = chip.output[:]
                    if chip.busy:
                        chip.busy_reads += 1
                        chip.log(f"BUSY_READ addr=0x{addr:02x} old=1")
                    chip.data_ready = False
                    chip._set_irq(chip._want_irq())
                    chip.log(f"LATCH frame={fn} sample={chip.sample_id} "
                             f"p_raw={latch[0]} t_raw={latch[1]}")
                if first and addr == tm24.REG_FIFO_DATA:
                    chip.log(f"FIFO_READ_FRAME frame={fn}")
                rx = chip._read_reg(addr, latch)
                if addr != tm24.REG_FIFO_DATA:
                    addr = (addr + 1) & 0x3F
                data_index += 1
            else:
                data_index += 1
                chip._write_reg(addr, tx)
                # Renode's LimitTimer fires the first continuous conversion 1 us early on
                # some re-arms (board: FIFO_PUSH at CONT_START + 5799 instead of 5800).
                if (addr == tm24.REG_CONTROL and (tx & 3) == tm24.MODE_CONTINUOUS
                        and chip.continuous and chip.next_push is not None
                        and cont_deltas):
                    delta = cont_deltas.get(chip.now, 5800)
                    chip.next_push = chip.now + delta
                if not chip.pending_reset:
                    addr = (addr + 1) & 0x3F
                rx = 0
        miso.append(rx)
        chip.log(f"BYTE frame={fn} n={b.n} tx=0x{tx:02x} rx=0x{rx:02x}")
    # Timers that fall between the last byte and the CS rising edge run before FRAME_END.
    chip.advance_to(frame.cs_rise_us)
    if not chip.in_frame:
        chip.in_frame = True
    if nbytes > tm24.MAX_FRAME_US:
        chip.log(f"FRAME_OVER n={fn} bytes={nbytes} max={tm24.MAX_FRAME_US}")
    t_end = frame.cs_rise_us
    chip.now = max(chip.now, t_end)
    chip.in_frame = False
    chip.frame_end = t_end
    chip.log(f"FRAME_END n={fn} bytes={nbytes} dur_us={nbytes * tm24.BYTE_US}")
    chip.log(f"CS_EDGE 1 frame={fn}")
    if chip.pending_reset:
        chip.pending_reset = False
        chip.reset_until = t_end + tm24.RESET_QUIET_US
    return bytes(miso)


def _byte_lines(lines: list[str]) -> list[int]:
    """The rx byte of every BYTE line, in order."""
    out = []
    for line in lines:
        m = logparse.LINE_RE.match(line)
        if m and m.group(2) == "BYTE":
            kv = logparse.parse_kv(m.group(3) or "")
            out.append(int(kv["rx"], 16))
    return out


def _time_of(line: str) -> int:
    return int(line.split(" ", 1)[0])


def replay(log_text: str, plan_d: dict, level: int, end_us: int | None = None) -> dict:
    """Replay the log's frames through tm24.Chip and compare every line and MISO byte."""
    parsed = logparse.parse(log_text)
    # The trusted END marker is not a model line: compare the model's own lines.
    actual_lines = [line for line in parsed.lines
                    if not (len(line.split()) >= 2 and line.split()[1] == "END")]
    if end_us is None and actual_lines:
        end_us = max(_time_of(line) for line in actual_lines)
    old_byte_us = tm24.BYTE_US
    tm24.BYTE_US = 0
    try:
        chip = tm24.Chip(plan_d, level, log_enabled=True)
        deltas = _cont_deltas(actual_lines)
        for frame in parsed.frames:
            _emulate_frame(chip, frame, deltas)
        if end_us is not None:
            chip.advance_to(end_us)
        expected_lines = list(chip.log_lines)
    finally:
        tm24.BYTE_US = old_byte_us

    first_line = None
    compared = min(len(actual_lines), len(expected_lines))
    for i in range(max(len(actual_lines), len(expected_lines))):
        actual = actual_lines[i] if i < len(actual_lines) else None
        expected = expected_lines[i] if i < len(expected_lines) else None
        if actual != expected:
            first_line = {"line": i + 1, "actual": actual, "expected": expected}
            break

    actual_bytes = _byte_lines(actual_lines)
    expected_bytes = _byte_lines(expected_lines)
    byte_diff = None
    bytes_compared = min(len(actual_bytes), len(expected_bytes))
    for i in range(bytes_compared):
        if actual_bytes[i] != expected_bytes[i]:
            byte_diff = {"byte": i + 1, "actual": f"0x{actual_bytes[i]:02x}",
                         "expected": f"0x{expected_bytes[i]:02x}"}
            break
    if byte_diff is None and len(actual_bytes) != len(expected_bytes):
        byte_diff = {
            "byte": bytes_compared + 1,
            "actual": f"0x{actual_bytes[bytes_compared]:02x}" if len(actual_bytes) > bytes_compared else None,
            "expected": f"0x{expected_bytes[bytes_compared]:02x}" if len(expected_bytes) > bytes_compared else None,
        }
    differences = abs(len(actual_lines) - len(expected_lines))
    for i in range(compared):
        if actual_lines[i] != expected_lines[i]:
            differences += 1
    first = first_line
    if first is None and byte_diff is not None:
        first = {"byte_diff": byte_diff}
    return {
        "ok": first is None and byte_diff is None and len(actual_lines) == len(expected_lines),
        "frames": len(parsed.frames),
        "lines_actual": len(actual_lines),
        "lines_expected": len(expected_lines),
        "bytes_compared": bytes_compared,
        "bytes_total_actual": len(actual_bytes),
        "bytes_total_expected": len(expected_bytes),
        "differences": differences,
        "first_difference": first,
        "byte_difference": byte_diff,
    }


def replay_file(log_path: str | Path, plan_path: str | Path, end_us: int | None = None) -> dict:
    d = tm_plan.load(plan_path)
    level = int(d.get("level", 2))
    return replay(Path(log_path).read_text(encoding="utf-8"), d, level, end_us)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compare tm24.log with tm24.py replayed at its frames.")
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--end-us", type=int)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    result = replay_file(args.log, args.plan, args.end_us)
    if args.json:
        print(json.dumps(result))
    else:
        print(f"ORACLE frames={result['frames']} bytes_compared={result['bytes_compared']} "
              f"differences={result['differences']} ok={result['ok']}")
        if result["first_difference"] is not None:
            print("FIRST_DIFFERENCE " + json.dumps(result["first_difference"]))
        if result["byte_difference"] is not None:
            print("BYTE_DIFFERENCE " + json.dumps(result["byte_difference"]))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())