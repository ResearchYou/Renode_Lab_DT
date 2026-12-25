#!/usr/bin/env python3
"""Python twin of the trusted bus node's physics, stepped every 100 ms.

    rows = fly(plan, obc_frames)      # one Report per EPS report of the bus node

The bus reports, and integrates, at its drawn start phase + k * 100 ms, not at k * 100 ms. By
default the twin steps at those planned times; to replay a log, pass the logged times as
`report_ms`. `phase_ms=0` gives the grid of budget.py.

`obc_frames` is the list of 0x200 switch frames the bus saw (or the scripted smoke schedule):
dicts with t_ms (or time_ms) and bits (bit 0 ADCS, bit 1 HEATER, bit 2 PAYLOAD), or raw data bytes,
or (t_ms, bits) tuples.  A frame at t_ms applies to the step whose report time t is >= t_ms, unless
it says how many reports were logged before it (dict key "after_reports"): a log can hold a frame
behind the report of the same millisecond.

The energy update and the sun phase are the same as factory/plans/carpatsat/budget.py (copied,
not imported): one step is DT = 0.1 bench s, which is DT * SPEED hours of orbit.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable

try:
    from .cs_plan import ADCS, BASE, DT, HEATER, PAYLOAD, POWER_ON_MS, SPEED, T_ORBIT_MS, T_SUN_MS, Plan
except ImportError:  # imported from tests that put trusted/model on sys.path
    from cs_plan import ADCS, BASE, DT, HEATER, PAYLOAD, POWER_ON_MS, SPEED, T_ORBIT_MS, T_SUN_MS, Plan

INRUSH_W = 4.5
INRUSH_FROM_MS, INRUSH_TO_MS = 200, 400
FOUR_W_FROM_MS, FOUR_W_TO_MS = 1500, 2500
LATCH_ON_MS = 3000           # payload time in total; one latch-up per run
LATCH_W = 5.6
LATCH_OFF_RELEASE_MS = 2000


@dataclass
class Report:
    t_ms: int
    soc: float                  # true state of charge, %
    soc_rep: float              # reported (gauge) state of charge, 0.5 % steps
    soc_u8: int                 # reported value as the 0x100 u8 (0.5 % units)
    sun: bool
    adcs: bool
    heater: bool
    payload: bool
    switches: int               # bit 0 ADCS, bit 1 HEATER, bit 2 PAYLOAD
    array_w: float              # array power, W
    payload_w: float            # measured payload power including transients, W
    load_w: float               # total load power, W
    rate_dps: float             # true body rate, deg/s (no script overrides)
    rate_x100: int              # body rate in 0.01 deg/s

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _frame_time_bits(frame: Any) -> tuple[int, int]:
    if isinstance(frame, (tuple, list)):
        t_ms, rest = int(frame[0]), frame[1]
        if isinstance(rest, (bytes, bytearray)):
            return t_ms, int(rest[0]) & 7
        return t_ms, int(rest) & 7
    if isinstance(frame, dict):
        t_ms = int(frame.get("t_ms", frame.get("time_ms", 0)))
        if "bits" in frame:
            return t_ms, int(frame["bits"]) & 7
        if "switches" in frame:
            return t_ms, int(frame["switches"]) & 7
        if "data" in frame:
            data = frame["data"]
            if isinstance(data, str):
                data = bytes.fromhex(data)
            return t_ms, int(data[0]) & 7
    t_ms = int(getattr(frame, "t_ms", getattr(frame, "time_ms", 0)))
    if hasattr(frame, "bits"):
        return t_ms, int(frame.bits) & 7
    if hasattr(frame, "data"):
        data = frame.data
        if isinstance(data, str):
            data = bytes.fromhex(data)
        return t_ms, int(data[0]) & 7
    raise ValueError(f"cannot read an OBC switch frame: {frame!r}")


def report_times(plan: Plan, phase_ms: int | None = None) -> list[int]:
    """When the bus sends its EPS reports; the first cannot come before the node has booted."""
    phase = plan.phases["eps_ms"] if phase_ms is None else phase_ms
    return [max(t, POWER_ON_MS) for t in range(phase, plan.end_ms, 100)]


def fly(plan: Plan, obc_frames: Iterable[Any], *, report_ms: Iterable[int] | None = None,
        phase_ms: int | None = None) -> list[Report]:
    frames = sorted(((*_frame_time_bits(f), f.get("after_reports") if isinstance(f, dict) else None)
                     for f in obc_frames), key=lambda x: x[0])
    times = report_times(plan, phase_ms) if report_ms is None else list(report_ms)
    fi = 0
    switches = 0
    adcs = heater = payload = False
    pay_on_ms = 0
    pay_off_ms = 0
    pay_total_ms = 0            # on time of the switch-ons that are over
    latched = latch_done = False
    soc = plan.soc0
    adcs_on_s = 0.0
    rows: list[Report] = []
    for k, t_ms in enumerate(times):
        while fi < len(frames) and (frames[fi][0] <= t_ms if frames[fi][2] is None
                                    else frames[fi][2] <= k):
            f_t, f_bits, _ = frames[fi]
            fi += 1
            new_payload = bool(f_bits & 4)
            if new_payload and not payload:
                pay_on_ms = f_t
                if latched and (f_t - pay_off_ms) >= LATCH_OFF_RELEASE_MS:
                    latched = False
            elif payload and not new_payload:
                pay_off_ms = f_t
                pay_total_ms += f_t - pay_on_ms
            switches = f_bits
            adcs = bool(switches & 1)
            heater = bool(switches & 2)
            payload = bool(switches & 4)
        if not payload and latched and (t_ms - pay_off_ms) >= LATCH_OFF_RELEASE_MS:
            latched = False
        sun = t_ms >= plan.t0_ms and (t_ms - plan.t0_ms) % T_ORBIT_MS < T_SUN_MS
        array_w = plan.p_sun if sun else 0.0
        if not payload:
            payload_w = 0.0
        else:
            elapsed = t_ms - pay_on_ms
            if latched:
                payload_w = LATCH_W
            elif not latch_done and pay_total_ms + elapsed >= LATCH_ON_MS:
                latched = latch_done = True
                payload_w = LATCH_W
            elif FOUR_W_FROM_MS <= elapsed < FOUR_W_TO_MS:
                payload_w = 4.0
            elif INRUSH_FROM_MS <= elapsed < INRUSH_TO_MS:
                payload_w = INRUSH_W
            else:
                payload_w = PAYLOAD
        load_w = BASE + (ADCS if adcs else 0.0) + (HEATER if heater else 0.0) + payload_w
        rate = plan.rate0 * (2.0 ** (-adcs_on_s / plan.half_life))
        rep_x2 = round((soc + plan.bias) * 2)
        rows.append(Report(
            t_ms=t_ms, soc=soc, soc_rep=rep_x2 / 2.0, soc_u8=int(rep_x2), sun=sun,
            adcs=adcs, heater=heater, payload=payload, switches=switches,
            array_w=array_w, payload_w=payload_w, load_w=load_w,
            rate_dps=rate, rate_x100=int(round(rate * 100)),
        ))
        net = (plan.p_sun if sun else 0.0) - load_w * plan.load
        soc = min(100.0, soc + net * DT * SPEED / plan.cap * 100.0)
        if adcs:
            adcs_on_s += DT
    return rows
