#!/usr/bin/env python3
"""Measurements of the step-1 smoke runs (SPEC section 9 and the task's goal checks b, c, f).

    measure.py OUT [--json]

OUT is one run directory (tm24.log, uart.log, plan.txt), or a directory of run directories.
For a level 1 run it reports the frames by kind and the reset/busy timings; for level 2 the
interrupts, drains, samples per drain, overruns, interrupt-to-drain latencies, the ISR uptime
error and the fault lines.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import logparse  # noqa: E402
import plan as tm_plan  # noqa: E402

EXPECTED = {
    "reset": 2, "reset_other": 2, "identity": 2, "prom": 25, "raw_read": 7,
    "control_write": 2, "int_enable_write": 2, "status_write": 2, "status_read": 2,
    "fifo_level": 2,
}


def classify(frame: logparse.Frame) -> str:
    if not frame.tx:
        return "empty"
    cmd = frame.tx[0]
    rw = cmd & 0x80
    addr = cmd & 0x3F
    if not rw:
        if addr == 0x0F:
            return "reset" if len(frame.tx) == 2 and frame.tx[1] == 0x5A else "reset_other"
        if addr == 0x02:
            return "control_write"
        if addr == 0x03:
            return "int_enable_write"
        if addr == 0x01:
            return "status_write"
        return f"write_0x{addr:02x}"
    if addr == 0x00:
        return "identity"
    if addr == 0x20:
        return "prom"
    if addr == 0x10:
        return "raw_read"
    if addr == 0x01:
        return "status_read"
    if addr == 0x04:
        return "fifo_level"
    if addr == 0x05:
        return "fifo_data"
    return f"read_0x{addr:02x}"


def stats(values: list[int]) -> dict:
    if not values:
        return {"n": 0}
    return {"n": len(values), "min": min(values), "median": statistics.median(values),
            "max": max(values), "first": values[:3], "last": values[-3:]}


def parse_uart(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(errors="replace").splitlines() if line.strip()]


def l1_report(parsed: logparse.ParsedLog, uart: list[str]) -> dict:
    frames = parsed.frames
    kinds = Counter(classify(f) for f in frames)
    bytes_total: Counter = Counter()
    lengths: dict[str, Counter] = {}
    for f in frames:
        k = classify(f)
        bytes_total[k] += len(f.bytes)
        lengths.setdefault(k, Counter())[len(f.bytes)] += 1
    unexpected = []
    bad_shape = 0
    for f in frames:
        k = classify(f)
        if k in EXPECTED and len(f.bytes) != EXPECTED[k]:
            unexpected.append({"frame": f.number, "kind": k, "bytes": len(f.bytes)})
        if k == "fifo_data" and (len(f.bytes) - 1) % 6 != 0:
            unexpected.append({"frame": f.number, "kind": k, "bytes": len(f.bytes)})
        if f.bytes and (any(b.t_us < f.start_us for b in f.bytes)
                        or any(a.t_us > b.t_us for a, b in zip(f.bytes, f.bytes[1:]))
                        or f.cs_rise_us < f.bytes[-1].t_us):
            bad_shape += 1
    # reset CS rise to next CS fall
    reset_gaps = []
    for i, f in enumerate(frames):
        if classify(f) == "reset" and i + 1 < len(frames):
            reset_gaps.append(frames[i + 1].start_us - f.cs_rise_us)
    # single-shot trigger (BUSY_START / control write) to raw read
    busy_starts = [e.t_us for e in parsed.events if e.kind == "BUSY_START"]
    busy_done = [e.t_us for e in parsed.events if e.kind == "BUSY_DONE"]
    raw_starts = [f.start_us for f in frames if classify(f) == "raw_read"]
    trig_to_read = [r - b for b, r in zip(busy_starts, raw_starts)]
    reset_to_raw = [r - b for b, r in zip(busy_done, raw_starts)] if len(busy_done) == len(raw_starts) else []
    control_frames = [f for f in frames if classify(f) == "control_write"]
    return {
        "kind": "level1",
        "frames_total": len(frames),
        "frames_by_kind": {k: {"count": kinds[k], "bytes": bytes_total[k],
                               "lengths": dict(lengths[k])} for k in sorted(kinds)},
        "unexpected_shapes": unexpected[:10],
        "frames_with_odd_timing": bad_shape,
        "frame_cs_fall_to_rise_us": stats([f.cs_rise_us - f.start_us for f in frames]),
        "byte_time_from_cs_fall_us": stats([b.t_us - f.start_us for f in frames for b in f.bytes]),
        "reset_cs_rise_to_next_cs_fall_us": stats(reset_gaps),
        "trigger_to_raw_read_us": stats(trig_to_read),
        "busy_done_to_raw_read_us": stats(reset_to_raw),
        "busy_start_to_done_us": stats([d - b for b, d in zip(busy_starts, busy_done)]),
        "control_writes": len(control_frames),
        "raw_reads": len(raw_starts),
        "uart_l1_lines": sum(1 for l in uart if l.startswith("SMOKE L1")),
        "uart_id_lines": [l for l in uart if l.startswith("SMOKE ID")][:3],
        "uart_prom_lines": [l for l in uart if l.startswith("SMOKE PROM")][:2],
        "over_length_frames": sum(1 for f in frames if len(f.bytes) > 97),
        "bad_cmd": sum(1 for e in parsed.events if e.kind == "BAD_CMD"),
        "reserved_writes": sum(1 for e in parsed.events if e.kind == "RESERVED_WRITE"),
    }


def l2_report(parsed: logparse.ParsedLog, uart: list[str]) -> dict:
    frames = parsed.frames
    kinds = Counter(classify(f) for f in frames)
    bytes_total: Counter = Counter()
    lengths: dict[str, Counter] = {}
    for f in frames:
        k = classify(f)
        bytes_total[k] += len(f.bytes)
        lengths.setdefault(k, Counter())[len(f.bytes)] += 1
    irq_rises = [e.t_us for e in parsed.events if e.kind == "IRQ" and e.rest.strip() == "1"]
    irq_falls = [e.t_us for e in parsed.events if e.kind == "IRQ" and e.rest.strip() == "0"]
    fifo_data_frames = [f for f in frames if classify(f) == "fifo_data"]
    fifo_level_frames = [f for f in frames if classify(f) == "fifo_level"]
    drain_samples = Counter((len(f.bytes) - 1) // 6 for f in fifo_data_frames)
    fifo_pushes = [e for e in parsed.events if e.kind == "FIFO_PUSH"]
    fifo_pops = [e for e in parsed.events if e.kind == "FIFO_POP"]
    overruns = [e for e in parsed.events if e.kind == "FIFO_OVERRUN"]
    brownouts = [e for e in parsed.events if e.kind == "BROWNOUT"]
    bursts = [e for e in parsed.events if e.kind == "CONT_START"]
    # Pair each IRQ rise with the next FIFO_LEVEL frame (work starts) and the next FIFO_DATA frame.
    first_frame_lat = []
    drain_lat = []
    paired_drains = 0
    fi = 0
    di = 0
    for t_irq in irq_rises:
        while fi < len(fifo_level_frames) and fifo_level_frames[fi].start_us < t_irq:
            fi += 1
        while di < len(fifo_data_frames) and fifo_data_frames[di].start_us < t_irq:
            di += 1
        if fi < len(fifo_level_frames):
            first_frame_lat.append(fifo_level_frames[fi].start_us - t_irq)
        if di < len(fifo_data_frames):
            drain_lat.append(fifo_data_frames[di].start_us - t_irq)
            paired_drains += 1
    # firmware k_uptime_get() at the ISR against the model IRQ rise time
    isr_diffs = []
    isr_ms_values = []
    for line in uart:
        m = re.search(r"^SMOKE L2 .*isr_ms=(-?\d+)", line)
        if m:
            isr_ms_values.append(int(m.group(1)))
    for t_irq, isr_ms in zip(irq_rises, isr_ms_values):
        # k_uptime_get() is in ms since boot; model time is us since machine start.
        isr_diffs.append(isr_ms * 1000 - t_irq)
    isr_floor_diff = [isr_ms * 1000 - (t_irq // 1000) * 1000
                      for t_irq, isr_ms in zip(irq_rises, isr_ms_values)]
    uart_por = [l for l in uart if l.startswith("SMOKE POR")]
    uart_reconfig = [l for l in uart if l.startswith("SMOKE RECONFIG")]
    ignored = [e for e in parsed.events if e.kind == "IGNORED_FRAME"]
    status_values = Counter(e.rest for e in parsed.events if e.kind == "STATUS")
    return {
        "kind": "level2",
        "frames_total": len(frames),
        "frames_by_kind": {k: {"count": kinds[k], "bytes": bytes_total[k],
                               "lengths": dict(lengths[k])} for k in sorted(kinds)},
        "irq_rises": len(irq_rises),
        "irq_falls": len(irq_falls),
        "drains": len(fifo_data_frames),
        "fifo_level_reads": len(fifo_level_frames),
        "samples_per_drain_histogram": {str(k): v for k, v in sorted(drain_samples.items())},
        "pushes": len(fifo_pushes),
        "pops": len(fifo_pops),
        "overruns": len(overruns),
        "cont_starts": len(bursts),
        "brownouts": [{"t_us": e.t_us, "rest": e.rest} for e in brownouts],
        "irq_to_work_first_frame_us": stats(first_frame_lat),
        "irq_to_fifo_data_drain_us": stats(drain_lat),
        "paired_drains": paired_drains,
        "isr_ms_count": len(isr_ms_values),
        "isr_uptime_minus_model_irq_us": stats(isr_diffs),
        "isr_floor_minus_model_irq_us": stats(isr_floor_diff),
        "frame_cs_fall_to_rise_us": stats([f.cs_rise_us - f.start_us for f in frames]),
        "byte_time_from_cs_fall_us": stats([b.t_us - f.start_us for f in frames for b in f.bytes]),
        "ignored_frames": len(ignored),
        "uart_por_lines": uart_por[:5],
        "uart_reconfig_lines": uart_reconfig[:3],
        "uart_id_lines_first": [l for l in uart if l.startswith("SMOKE ID")][:2],
        "uart_id_lines_last": [l for l in uart if l.startswith("SMOKE ID")][-2:],
        "uart_id_lines_count": sum(1 for l in uart if l.startswith("SMOKE ID")),
        "uart_prom_lines": [l for l in uart if l.startswith("SMOKE PROM")][:2],
        "status_values": dict(status_values),
        "uart_l2_lines": sum(1 for l in uart if l.startswith("SMOKE L2")),
        "reserved_writes": sum(1 for e in parsed.events if e.kind == "RESERVED_WRITE"),
        "frame_overs": sum(1 for e in parsed.events if e.kind == "FRAME_OVER"),
        "bad_cmd": sum(1 for e in parsed.events if e.kind == "BAD_CMD"),
    }


def one(run_dir: Path) -> dict:
    plan_d = tm_plan.load(run_dir / "plan.txt") if (run_dir / "plan.txt").is_file() else None
    level = int(plan_d["level"]) if plan_d else 2
    log = run_dir / "tm24.log"
    parsed = logparse.parse(log.read_text(encoding="utf-8"))
    uart = parse_uart(run_dir / "uart.log")
    report = l1_report(parsed, uart) if level == 1 else l2_report(parsed, uart)
    if plan_d:
        report["seed"] = plan_d["seed"]
        report["level"] = level
        report["prom_bad"] = plan_d["prom_bad"]
        report["ff_ms"] = plan_d["ff_ms"]
        report["brownout_us"] = plan_d["brownout_us"]
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    runs = sorted([p.parent for p in args.run_dir.rglob("tm24.log")]) if args.run_dir.is_dir() else [args.run_dir]
    reports = []
    for d in runs:
        if not (d / "tm24.log").is_file():
            continue
        r = one(d)
        r["label"] = d.name
        reports.append(r)
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        for r in reports:
            print(f"== {r.get('label')} seed={r.get('seed')} level={r.get('level')}")
            if r["kind"] == "level1":
                print("  frames:", {k: (v["count"], v["bytes"], v["lengths"]) for k, v in r["frames_by_kind"].items()})
                print("  reset_rise->next_fall us:", r["reset_cs_rise_to_next_cs_fall_us"])
                print("  trigger->raw_read us:", r["trigger_to_raw_read_us"])
                print("  busy_done->raw_read us:", r["busy_done_to_raw_read_us"])
                print("  busy_start->done us:", r["busy_start_to_done_us"])
                print("  unexpected_shapes:", r["unexpected_shapes"], "odd_timing:", r["frames_with_odd_timing"])
                print("  uart_l1:", r["uart_l1_lines"], "prom:", r["uart_prom_lines"])
            else:
                print("  frames:", {k: (v["count"], v["bytes"], v["lengths"]) for k, v in r["frames_by_kind"].items()})
                print("  irq_rises:", r["irq_rises"], "drains:", r["drains"], "samples/drain:",
                      r["samples_per_drain_histogram"], "overruns:", r["overruns"])
                print("  irq->work_first_frame us:", r["irq_to_work_first_frame_us"])
                print("  irq->fifo_data_drain us:", r["irq_to_fifo_data_drain_us"])
                print("  isr_uptime-minus-model_irq us:", r["isr_uptime_minus_model_irq_us"])
                print("  brownouts:", r["brownouts"], "ignored:", r["ignored_frames"], "status:", r["status_values"])
                print("  uart_por:", r["uart_por_lines"], "reconfig:", r["uart_reconfig_lines"])
                print("  uart_id_count:", r["uart_id_lines_count"], "first:", r["uart_id_lines_first"],
                      "last:", r["uart_id_lines_last"])
                print("  uart_prom:", r["uart_prom_lines"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())