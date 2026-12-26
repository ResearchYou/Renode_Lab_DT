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
LATCH_ON_MS = 3000           # payload time in total; one latch-up per run, not before sun 2
LATCH_W = PAYLOAD + 2.4
LATCH_OFF_RELEASE_MS = 1900  # off times the board accepts: R14 and R15 less their tolerance
ADCS_OFF_MS = 450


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
    rate_dps: float             # true body rate, deg/s (no script values)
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


# The two rate scripts of the bus node (trusted/node/bus/src/main.c), one value per 0x110 report.
SCRIPT1 = (195,) * 9 + (200,) + (195,) * 9 + (200,) + (199,) * 12
SCRIPT2 = (501, 501, 490) + (500,) * 10 + (550,) * 3 + (500,) * 20 + (199,) * 20


class Twin:
    """The bus node's state, stepped by what happens on it: switch frames and due reports.

    The caller keeps the time order: ``switch`` for a 0x200 frame, ``eps`` for an EPS report
    (which also integrates the next 100 ms) and ``adcs`` for an ADCS rate report.
    """

    def __init__(self, plan: Plan):
        self.plan = plan
        self.switches = 0
        self.soc = plan.soc0
        self._pay_on_ms = self._pay_off_ms = 0
        self._pay_total_ms = 0          # on time of the switch-ons that are over
        self._latched = self._latch_done = False
        # body rate: the integer the node reports, and the exact curve behind the Report
        self.rate_x100 = int(round(plan.rate0 * 100))
        self._decay = int(round((2.0 ** (-0.1 / plan.half_life)) * 1_000_000_000))
        self._rate_base, self._adcs_on_s = plan.rate0, 0.0
        times = {e.name: e.t_ms for e in plan.events}
        self._due_at = [(times["rate_script_2"], "rate_script_2"), (times["adcs_gap"], "adcs_gap"),
                        (times["adcs_gap"] + 3000, "adcs_silence")]
        self.fired: list[tuple[int, str]] = []
        self._script1_armed = False
        self._pending: list[tuple[int, ...]] = []       # scripts whose event has fired
        self.script: list[int] = []                     # values the running script still has
        self.scripts_started = 0
        self._gap_left = 0
        self._silent = False
        self._adcs_off_ms: int | None = None
        # when the units are due, for step()
        self._eps_due = set(report_times(plan))
        self._adcs_due = set(adcs_times(plan))
        self._orbit_due = {max(t, POWER_ON_MS)
                           for t in range(plan.phases["orbit_ms"], plan.end_ms, 500)}
        self._marks = {plan.t0_ms + i * T_ORBIT_MS + at: name
                       for i, names in enumerate((("sun_1", "eclipse_2"), ("sun_2", "eclipse_3"),
                                                  ("sun_3", "eclipse_4")))
                       for at, name in zip((0, T_SUN_MS), names)}
        self._marks[plan.l1_end_ms] = "level_1_end"
        self._reported = 0              # fired events step() has returned

    @property
    def adcs_on(self) -> bool:
        return bool(self.switches & 1)

    def _due(self, t_ms: int) -> None:
        for at, name in sorted(self._due_at):
            if at > t_ms:
                break
            self._due_at.remove((at, name))
            self.fired.append((at, name))
            if name == "rate_script_1":
                self._pending.append(SCRIPT1)
            elif name == "rate_script_2":
                self._pending.append(SCRIPT2)
            elif name == "adcs_gap":
                self._gap_left = 3
            else:
                self._silent = True
                self._adcs_off_ms = None if self.adcs_on else at

    def switch(self, t_ms: int, bits: int) -> None:
        self._due(t_ms)
        new_adcs, new_payload = bool(bits & 1), bool(bits & 4)
        payload = bool(self.switches & 4)
        if self.adcs_on and not new_adcs:
            self._adcs_off_ms = t_ms
        elif new_adcs:
            if (not self.adcs_on and self._silent and self._adcs_off_ms is not None
                    and t_ms - self._adcs_off_ms >= ADCS_OFF_MS):
                self._silent = False
            self._adcs_off_ms = None
        if new_payload and not payload:
            self._pay_on_ms = t_ms
            if self._latched and (t_ms - self._pay_off_ms) >= LATCH_OFF_RELEASE_MS:
                self._latched = False
        elif payload and not new_payload:
            self._pay_off_ms = t_ms
            self._pay_total_ms += t_ms - self._pay_on_ms
        self.switches = bits & 7

    def adcs(self, t_ms: int) -> int | None:
        """The rate value of the report due at t_ms, or None if the unit sends none."""
        self._due(t_ms)
        if (self._silent and not self.adcs_on and self._adcs_off_ms is not None
                and t_ms - self._adcs_off_ms >= ADCS_OFF_MS):
            self._silent = False
        if self._gap_left > 0:
            self._gap_left -= 1
            return None
        if self._silent:
            return None
        if not self.script and self._pending:
            self.script = list(self._pending.pop(0))
            self.scripts_started += 1
        if not self.script:
            return self.rate_x100
        value = self.script.pop(0)
        if not self.script:             # the true rate goes on from the script's last value
            self.rate_x100 = value
            self._rate_base, self._adcs_on_s = value / 100.0, 0.0
        return value

    def eps(self, t_ms: int) -> Report:
        self._due(t_ms)
        plan = self.plan
        adcs, heater, payload = (bool(self.switches & b) for b in (1, 2, 4))
        if not payload and self._latched and (t_ms - self._pay_off_ms) >= LATCH_OFF_RELEASE_MS:
            self._latched = False
        sun = t_ms >= plan.t0_ms and (t_ms - plan.t0_ms) % T_ORBIT_MS < T_SUN_MS
        array_w = plan.p_sun if sun else 0.0
        if not payload:
            payload_w = 0.0
        else:
            elapsed = t_ms - self._pay_on_ms
            if self._latched:
                payload_w = LATCH_W
            elif (plan.level >= 2 and not self._latch_done and t_ms >= plan.t0_ms + T_ORBIT_MS
                  and self._pay_total_ms + elapsed >= LATCH_ON_MS):
                self._latched = self._latch_done = True
                payload_w = LATCH_W
            elif FOUR_W_FROM_MS <= elapsed < FOUR_W_TO_MS:
                payload_w = 4.0
            elif INRUSH_FROM_MS <= elapsed < INRUSH_TO_MS:
                payload_w = INRUSH_W
            else:
                payload_w = PAYLOAD
        load_w = BASE + (ADCS if adcs else 0.0) + (HEATER if heater else 0.0) + payload_w
        rate = self._rate_base * (2.0 ** (-self._adcs_on_s / plan.half_life))
        rep_x2 = round((self.soc + plan.bias) * 2)
        report = Report(
            t_ms=t_ms, soc=self.soc, soc_rep=rep_x2 / 2.0, soc_u8=int(rep_x2), sun=sun,
            adcs=adcs, heater=heater, payload=payload, switches=self.switches,
            array_w=array_w, payload_w=payload_w, load_w=load_w,
            rate_dps=rate, rate_x100=self.rate_x100,
        )
        net = array_w - load_w * plan.load
        self.soc = min(100.0, self.soc + net * DT * SPEED / plan.cap * 100.0)
        if adcs:
            self._adcs_on_s += DT
            self.rate_x100 = (self.rate_x100 * self._decay + 500_000_000) // 1_000_000_000
        if not self._script1_armed and rep_x2 >= 110:
            self._script1_armed = True
            self._due_at.append((t_ms + 2000, "rate_script_1"))
        return report


    def orbit(self, t_ms: int) -> tuple[int, int]:
        """Time to the next eclipse entry and exit, in 0.1 s."""
        t0 = self.plan.t0_ms
        if t_ms < t0:
            to_exit = t0 - t_ms
            to_entry = to_exit + T_SUN_MS
        else:
            phase = (t_ms - t0) % T_ORBIT_MS
            to_exit = T_ORBIT_MS - phase
            to_entry = T_SUN_MS - phase if phase < T_SUN_MS else to_exit + T_SUN_MS
        return (to_entry + 50) // 100, (to_exit + 50) // 100

    def step(self, t_ms: int) -> list[tuple[str, Any]]:
        """Everything the bus node does at t_ms, in its order: events, then the EPS, ORBIT and ADCS
        reports, as ("EVT", name), ("EPS", Report), ("ORB", (entry, exit)) and ("RATE", value).
        Call it for every millisecond, and switch() for the frames that arrive."""
        out: list[tuple[str, Any]] = []
        if t_ms in self._marks:
            out.append(("EVT", self._marks[t_ms]))
        self._due(t_ms)
        out += [("EVT", name) for _, name in self.fired[self._reported:]]
        self._reported = len(self.fired)
        if t_ms in self._eps_due:
            out.append(("EPS", self.eps(t_ms)))
        if t_ms in self._orbit_due:
            out.append(("ORB", self.orbit(t_ms)))
        if t_ms in self._adcs_due:
            value = self.adcs(t_ms)
            if value is not None:
                out.append(("RATE", value))
        return out


def adcs_times(plan: Plan) -> list[int]:
    """When the bus's ADCS unit is due to report."""
    return [max(t, POWER_ON_MS) for t in range(plan.phases["adcs_ms"], plan.end_ms, 100)]


def fly(plan: Plan, obc_frames: Iterable[Any], *, report_ms: Iterable[int] | None = None,
        phase_ms: int | None = None) -> list[Report]:
    frames = sorted(((*_frame_time_bits(f), f.get("after_reports") if isinstance(f, dict) else None)
                     for f in obc_frames), key=lambda x: x[0])
    times = report_times(plan, phase_ms) if report_ms is None else list(report_ms)
    rate_times = adcs_times(plan)
    twin = Twin(plan)
    fi = ri = 0
    rows: list[Report] = []

    def apply_frames(t_ms: int, k: int) -> None:
        nonlocal fi
        while fi < len(frames) and (frames[fi][0] <= t_ms if frames[fi][2] is None
                                    else frames[fi][2] <= k):
            twin.switch(frames[fi][0], frames[fi][1])
            fi += 1

    for k, t_ms in enumerate(times):
        while ri < len(rate_times) and rate_times[ri] < t_ms:
            apply_frames(rate_times[ri], k)
            twin.adcs(rate_times[ri])
            ri += 1
        apply_frames(t_ms, k)
        rows.append(twin.eps(t_ms))
    return rows
