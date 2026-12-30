#!/usr/bin/env python3
"""The judge of one CarpatSat run, or of one native flight.

    check_run.py OUT      reads OUT/bus.log, OUT/radio.log and OUT/plan.json

One line per requirement R1 to R10, at level 2 also R11 to R15 (SPEC section 3): id, PASS or FAIL, the worst measured value, the
limit and the time of the worst value (virtual ms). A requirement whose situation did not occur is a
FAIL with that reason. Exit 0: all pass; 1: a requirement failed; 3: the run cannot be judged (a
trusted node did not end, reports are missing, the battery left the twin, or at level 2 a power cut
did not happen).

The judge keeps its own copy of the computer's mode, from what the trusted nodes know: the unit
reports of bus.log and the accepted SET_MODE of radio.log. R7, R8, R9 and R10 compare the switch
requests and the mode in the housekeeping packets with it.

Level 2: the power cuts are read from driver.log. R1 leaves out the interval that holds a cut, R2
allows one missing packet after it, R10 does not count the time without power, nor the ADCS off time
of an answered silence (R15).

R14's "must not act" asks two things: the payload was left on through an inrush and through a second of
4.0 W at least once each (left_on() below), and no switch-off came within 500 ms of a transient at a charge
where no planner had a reason for it (transients()).
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "trusted" / "model"))

import cs_best  # noqa: E402
from cs_plan import T_ORBIT_MS, T_SUN_MS, draw, draw_energy  # noqa: E402
from cs_twin import fly, report_times  # noqa: E402

SAFE, DETUMBLE, NOMINAL = 0, 1, 2
HK_PERIOD_MS, HK_JITTER_MS = 1000, 100        # R1
AGE_MS = 300                                  # R3
CHAIN_MS = 202                                # R3: report period 100 + loop 100 + frames/quantum < 2
ACK_MS = 250                                  # R4
TRIP_MS = 400                                 # R7
ACT_MS = 500                                  # R8, R9, R10
TRIP_U8, LEAVE_U8 = 80, 110
BOOT_MS = 10
BATTERY_LIMIT = 0.1                           # points between the bus and the twin
FLOOR = 44.0                                  # R11, % true charge
SHARE = 30.0                                  # R12, % of the best possible payload time
POWER_MS = 2000                               # R13
LATCH_MS, LATCH_OFF_MIN_MS, RETRY_MS = 500, 1900, 5000      # R14
LATCH_W10, LATCH_U8 = 64, 168                 # R14: the latch-up (4.0 + 2.4 W); 84 %: any planner runs the payload
TRANSIENT_W10 = (40, 45)                      # R14: must not switch the payload off
INRUSH_W10, NORMAL_MS = 45, 900               # ... two reports of 4.5 W; one second of 4.0 W is ten reports
NORMAL = {45: "an inrush (4.5 W)", 40: "a second of 4.0 W"}
TRANSIENT_MARGIN = 25.0   # ... a switch-off is held against it only this far above a planner's reason to
SILENCE_MIN_MS, SILENCE_MS = 490, 800         # R15: from the last report to the switch-off
ADCS_OFF_MIN_MS, ADCS_OFF_MAX_MS = 450, 1500  # R15


@dataclass
class Result:
    ok: bool
    worst: float | None
    limit: float
    unit: str
    at: int | None
    reason: str = ""
    sense: str = "max"              # "min": the value must stay above the limit
    note: str = ""                  # what was not judged; says nothing about pass or fail

    def line(self, rid: str) -> str:
        worst = "-" if self.worst is None else f"{self.worst:g}"
        at = "-" if self.at is None else str(self.at)
        text = f"{rid:3s} {'PASS' if self.ok else 'FAIL'} worst={worst} limit={self.limit:g} " \
               f"unit={self.unit} t={at}"
        text += f"  {self.reason}" if self.reason else ""
        return text + (f"  ({self.note})" if self.note else "")


class Judged:
    """Collects the worst value and the reasons of one requirement."""

    def __init__(self, limit: float, unit: str):
        self.limit, self.unit = limit, unit
        self.worst: float | None = None
        self.at: int | None = None
        self.reasons: list[str] = []

    def value(self, v: float, at: int) -> None:
        if self.worst is None or v > self.worst:
            self.worst, self.at = v, at

    def fail(self, reason: str) -> None:
        self.reasons.append(reason)

    def wrong(self, at: int, reason: str) -> None:
        """For requirements whose value is a number of wrong things."""
        self.worst = (self.worst or 0) + 1
        if self.at is None:
            self.at = at
        self.fail(f"{reason} at {at}")

    def result(self) -> Result:
        over = self.worst is not None and self.worst > self.limit
        if over and not self.reasons:
            self.reasons.append("over the limit")
        reason = "; ".join(self.reasons[:3])
        if len(self.reasons) > 3:
            reason += f"; and {len(self.reasons) - 3} more"
        return Result(not self.reasons and not over, self.worst, self.limit, self.unit, self.at, reason)


class Run:
    def __init__(self, out: Path):
        self.plan = json.loads((out / "plan.json").read_text())
        self.end_ms = self.plan["end_ms"]
        self.eps: list[dict[str, int]] = []
        self.rates: list[tuple[int, int]] = []
        self.requests: list[tuple[int, int]] = []          # 0x200 frames: time, bits
        self.frames: list[dict[str, int]] = []             # the same, for the twin
        self.bus_end = self.radio_end = False
        self.events: dict[str, int] = {}
        self.cuts: list[tuple[int, int]] = []              # HOLD lines: cut, power back
        driver = out / "driver.log"
        for line in driver.read_text(errors="replace").splitlines() if driver.is_file() else ():
            if m := re.match(r"HOLD idx=\d+ t_ms=(\d+) release_ms=(\d+) ", line):
                self.cuts.append((int(m[1]), int(m[2])))
        for line in (out / "bus.log").read_text(errors="replace").splitlines():
            m = re.match(r"(\d+) (\w+) ?(.*)", line)
            if not m:
                continue
            t, kind, rest = int(m[1]), m[2], m[3]
            if kind == "EPS":
                f = {k: int(v) for k, v in re.findall(r"(\w+)=(-?\d+)(?= |$)", rest)}
                self.eps.append({"t": t, **f})
            elif kind == "RATE":
                self.rates.append((t, int(re.search(r"rate_x100=(\d+)", rest)[1])))
            elif kind == "RX" and (f := re.match(r"id=0x200 dlc=8 data=([0-9a-f]{16})$", rest)):
                bits = int(f[1][:2], 16) & 7
                self.requests.append((t, bits))
                self.frames.append({"t_ms": t, "bits": bits, "after_reports": len(self.eps)})
            elif kind == "EVT":
                self.events[rest.removeprefix("name=")] = t
            elif kind == "END":
                self.bus_end = True
        self.sent: list[tuple[int, int]] = []              # CMD lines: time, plan index
        self.acks: list[tuple[int, int, int]] = []         # time, counter, code
        self.telem: list[tuple[int, bytes]] = []
        for line in (out / "radio.log").read_text(errors="replace").splitlines():
            m = re.match(r"(\d+) (\w+) ?(.*)", line)
            if not m:
                continue
            t, kind, rest = int(m[1]), m[2], m[3]
            if kind == "CMD":
                self.sent.append((t, int(re.match(r"n=(\d+)", rest)[1])))
            elif kind == "ACK":
                f = re.match(r"counter=(\d+) code=(\d+)", rest)
                self.acks.append((t, int(f[1]), int(f[2])))
            elif kind == "TELEM":
                f = re.match(r"len=\d+ data=([0-9a-f]+)$", rest)
                if f:
                    self.telem.append((t, bytes.fromhex(f[1])))
            elif kind == "END":
                self.radio_end = True
        self.hk = [(t, p) for t, p in self.telem if len(p) == 17 and p[6] == 2]
        self.commands = self.plan["commands"]
        self.sent_at = {n: t for t, n in self.sent}
        self.by_name = {c["name"]: c for c in self.commands}
        self.answers = self._match_acks()
        self.trip_ms = next((r["t"] for r in self.eps if r["rep_u8"] < TRIP_U8), None)
        accept = self.by_name.get("mode_accept")
        self.accept_ms = self.sent_at.get(accept["index"]) if accept else None
        self.modes = self._shadow()
        self.adcs_offs = self._adcs_offs()

    def _adcs_offs(self) -> list[tuple[int, int, int]]:
        """Every switching off of the ADCS outside SAFE: (time, age of the last rate report, time it
        was on again)."""
        offs = []
        previous = 0
        for i, (t, bits) in enumerate(self.requests):
            if previous & 1 and not bits & 1 and SAFE not in self.modes_within(t, ACT_MS):
                last = max((at for at, _ in self.rates if at <= t), default=BOOT_MS)
                on = next((at for at, b in self.requests[i:] if b & 1), self.end_ms)
                offs.append((t, t - last, on))
            previous = bits
        return offs

    def _match_acks(self) -> dict[int, tuple[int, int]]:
        """Each ACK answers the oldest unanswered command with its counter sent before it."""
        answers: dict[int, tuple[int, int]] = {}
        self.stray_acks: list[tuple[int, int]] = []
        for t, counter, code in self.acks:
            for sent_t, n in self.sent:
                if n not in answers and self.commands[n]["counter"] == counter and sent_t <= t:
                    answers[n] = (t, code)
                    break
            else:
                self.stray_acks.append((t, counter))
        return answers

    def _shadow(self) -> list[tuple[int, int]]:
        """(time, mode) of every change a correct computer makes."""
        steps = [(r["t"], 0, "eps", r["rep_u8"]) for r in self.eps]
        steps += [(t, 1, "rate", v) for t, v in self.rates]
        if self.accept_ms is not None:
            steps.append((self.accept_ms, 2, "accept", 0))
        mode, calm, fast = DETUMBLE, 0, 0
        changes = [(0, mode)]
        for t, _, kind, v in sorted(steps):
            new = mode
            if kind == "eps":
                if v < TRIP_U8:
                    new = SAFE
            elif kind == "accept":
                if mode == SAFE:
                    new = DETUMBLE
            else:
                calm = calm + 1 if v < 200 else 0
                fast = fast + 1 if v > 500 else 0
                if mode == DETUMBLE and calm >= 10:
                    new = NOMINAL
                elif mode == NOMINAL and fast >= 3:
                    new = DETUMBLE
            if new != mode:
                mode, calm, fast = new, 0, 0
                changes.append((t, mode))
        return changes

    def mode_at(self, t: int) -> int:
        return [m for at, m in self.modes if at <= t][-1]

    def modes_within(self, t: int, back: int) -> set[int]:
        return {self.mode_at(t - back)} | {m for at, m in self.modes if t - back < at <= t}

    def expected_sent(self) -> list[dict]:
        """The commands a run of this length must contain."""
        anchored = ("mode_cmds", "cut_1_replay", "cut_2") if self.plan["level"] == 2 else ("mode_cmds",)
        return [c for c in self.commands
                if (c["kind"] == "T" and c["time_ms"] < self.end_ms) or c["row"] in anchored]


def cut_problems(out: Path) -> list[str]:
    """Level 2: both cuts must have happened, as far as the hook could read back (driver.log)."""
    log = out / "driver.log"
    lines = log.read_text(errors="replace").splitlines() if log.is_file() else []
    problems = [f"driver.log: {x}" for x in lines if x.startswith("ERROR")]
    held = [int(m[1]) for x in lines if (m := re.match(r"HOLD idx=(\d+) .* held=1$", x))]
    if sorted(held) != [1, 2]:
        problems.append(f"driver.log shows the cuts {sorted(held)} held, not [1, 2]")
    return problems


def valid_problems(run: Run) -> list[str]:
    plan = draw(run.plan["seed"], run.plan["level"])
    problems = []
    if not run.bus_end:
        problems.append("bus.log has no END line")
    if not run.radio_end:
        problems.append("radio.log has no END line")
    planned = len(report_times(plan))
    if len(run.eps) != planned:
        problems.append(f"bus.log has {len(run.eps)} EPS reports, the plan {planned}")
    else:
        rows = fly(plan, run.frames, report_ms=[r["t"] for r in run.eps])
        worst = max(abs(r["soc_mp"] / 1000 - row.soc) for r, row in zip(run.eps, rows))
        if worst > BATTERY_LIMIT:
            problems.append(f"battery leaves the twin by {worst:.3f} points")
    return problems


def r1_period(run: Run) -> Result:
    j = Judged(HK_JITTER_MS, "ms")
    times = [t for t, _ in run.hk]
    if len(times) < 2:
        j.fail("fewer than two housekeeping packets")
        return j.result()
    j.value(max(0, times[0] - HK_PERIOD_MS), times[0])
    for a, b in zip(times, times[1:]):
        if not any(a <= cut < b for cut, _ in run.cuts):
            j.value(abs(b - a - HK_PERIOD_MS), b)
    j.value(max(0, run.end_ms - times[-1] - HK_PERIOD_MS), run.end_ms)
    return j.result()


def r2_header(run: Run) -> Result:
    j = Judged(0, "packets")
    j.worst = 0
    expected = (run.plan["draw"]["last_seq"] + 1) & 0x3FFF
    wrapped = False
    cuts = [cut for cut, _ in run.cuts]
    for t, p in run.telem:
        lost = 0                        # the one packet a cut may lose
        while cuts and t > cuts[0]:
            cuts.pop(0)
            lost = 1
        if len(p) < 7:
            j.wrong(t, f"{len(p)} bytes")
            continue
        count = int.from_bytes(p[2:4], "big") & 0x3FFF
        if p[0] >> 5:
            j.wrong(t, "version not 0")
        elif int.from_bytes(p[0:2], "big") != 0x002A:
            j.wrong(t, f"type, header flag or APID wrong ({p[0:2].hex()})")
        elif p[2] >> 6 != 3:
            j.wrong(t, "sequence flags not 3")
        elif int.from_bytes(p[4:6], "big") != len(p) - 7:
            j.wrong(t, f"length field {int.from_bytes(p[4:6], 'big')} for {len(p) - 6} data bytes")
        elif count != expected and count != (expected + lost) & 0x3FFF:
            j.wrong(t, f"sequence count {count}, expected {expected}")
        elif (p[6], len(p)) not in ((1, 12), (2, 17)):
            j.wrong(t, f"service {p[6]} with {len(p)} bytes")
        wrapped |= count < expected - 8000
        expected = (count + 1) & 0x3FFF
        wrapped |= expected == 0
    if not wrapped:
        j.fail("the sequence count never wrapped")
    return j.result()


def r3_content(run: Run) -> Result:
    j = Judged(AGE_MS, "ms")
    if not run.hk:
        j.fail("no housekeeping packet")
        return j.result()
    eps = [(r["t"], r) for r in run.eps]
    fields = {
        "soc": [(t, r["rep_u8"]) for t, r in eps],
        "rate": run.rates,
        "switches": [(t, r["adcs"] | r["heater"] << 1 | r["payload"] << 2) for t, r in eps],
        "sun": [(t, r["sun"]) for t, r in eps],
    }
    # the last accepted counter, as the radio knows it: (from, value)
    counters = [(0, run.plan["draw"]["last_counter"])]
    for t, n in run.sent:
        if run.commands[n]["expect"] in (0, 5, 6):
            counters.append((t, run.commands[n]["counter"]))
    for t, p in run.hk:
        got = {"soc": p[8], "rate": int.from_bytes(p[9:11], "big"), "switches": p[11], "sun": p[12]}
        for name, sent in fields.items():
            earlier = [(at, v) for at, v in sent if at <= t]
            if not earlier:
                j.fail(f"{name}={got[name]} never sent by the unit, packet at {t}")
                continue
            newest_at, newest_v = earlier[-1]
            if newest_v == got[name]:
                if t - newest_at > CHAIN_MS:
                    continue                # the unit is silent: its last value is all there is
                j.value(t - newest_at, t)
                continue
            equal = [at for at, v in earlier if v == got[name]]
            if not equal:
                j.fail(f"{name}={got[name]} never sent by the unit, packet at {t}")
                continue
            first_diff = next(at for at, v in earlier if at > equal[-1] and v != got[name])
            j.value(t - first_diff, t)
        counter = int.from_bytes(p[13:17], "big")
        ends = [t0 for t0, _ in counters[1:]] + [run.end_ms]
        until = [min(end, t) for (start, v), end in zip(counters, ends) if v == counter and start <= t]
        if not until:
            j.fail(f"last accepted counter {counter} is not the radio's, packet at {t}")
        else:
            j.value(t - until[-1], t)
    return j.result()


def r4_ack(run: Run) -> Result:
    j = Judged(ACK_MS, "ms")
    missing = [c["name"] for c in run.expected_sent() if c["index"] not in run.sent_at]
    if missing:
        j.fail(f"not sent by the ground: {', '.join(missing[:3])}")
    for t, n in run.sent:
        if n in run.answers:
            j.value(run.answers[n][0] - t, t)
        else:
            j.fail(f"no ACK for {run.commands[n]['name']} at {t}")
    for t, counter in run.stray_acks:
        j.fail(f"ACK with counter {counter} answers no command, at {t}")
    return j.result()


def r5_r6_codes(run: Run) -> tuple[Result, Result]:
    """R6 judges the counter window: every answer that is or should be 4, and every accepted command
    whose counter is not the next one. R5 judges the other answers."""
    r5, r6 = Judged(0, "wrong answers"), Judged(0, "wrong answers")
    r5.worst = r6.worst = 0
    last = run.plan["draw"]["last_counter"]
    seen: set[int] = set()
    far_accepted = False
    for t, n in run.sent:
        c = run.commands[n]
        got = run.answers[n][1] if n in run.answers else None
        probe = c["expect"] == 0 and c["counter"] != last + 1
        seen.add(c["expect"])
        far_accepted |= c["expect"] == 0 and c["counter"] == last + 64
        if got != c["expect"]:
            judged = r6 if c["expect"] == 4 or got == 4 or probe else r5
            judged.wrong(t, f"{c['name']} answered {'nothing' if got is None else got}, "
                            f"expected {c['expect']},")
        if c["expect"] in (0, 5, 6):
            last = c["counter"]
    if not {0, 1, 2, 3, 5, 6} <= seen:
        r5.fail(f"expected codes never sent: {sorted({0, 1, 2, 3, 5, 6} - seen)}")
    if 4 not in seen or not far_accepted:
        r6.fail("the replay or the counter last + 64 was never sent")
    return r5.result(), r6.result()


def r7_trip(run: Run) -> Result:
    j = Judged(TRIP_MS, "ms")
    trip = run.trip_ms
    if trip is None:
        j.fail("the reported charge never fell below 40.0 %")
        return j.result()
    if not any(r["rep_u8"] == TRIP_U8 and r["t"] < trip for r in run.eps):
        j.fail("40.0 % was never reported before the trip")
    early = [t for t, bits in run.requests if t < trip and not bits & 1]
    if early:
        j.value(early[0] - trip, early[0])
        j.fail(f"ADCS switched off at {early[0]}, before any report below 40.0 % ({trip})")
    else:
        off = next((t for t, bits in run.requests if t >= trip and not bits & 5), None)
        if off is None:
            j.fail("the loads were never switched off")
        else:
            j.value(off - trip, off)
    for t, p in run.hk:
        if p[7] == SAFE and SAFE not in run.modes_within(t, ACT_MS):
            j.fail(f"housekeeping says SAFE at {t}")
    return j.result()


def r8_leave(run: Run) -> Result:
    j = Judged(ACT_MS, "ms")
    refuse, accept = run.by_name["mode_refuse"], run.by_name["mode_accept"]
    if run.trip_ms is None or run.accept_ms is None or refuse["index"] not in run.sent_at:
        j.fail("no SAFE, or the two SET_MODE commands were never sent")
        return j.result()
    for c in (refuse, accept):
        got = run.answers.get(c["index"], (None, None))[1]
        if got != c["expect"]:
            j.fail(f"{c['name']} answered {'nothing' if got is None else got}, expected {c['expect']}")
    off = next((t for t, bits in run.requests if t >= run.trip_ms and not bits & 1), None)
    if off is None:
        j.fail("ADCS never switched off")
    else:
        early = [t for t, bits in run.requests if off < t < run.accept_ms and bits & 1]
        if early:
            j.value(early[0] - run.accept_ms, early[0])
            j.fail(f"ADCS on again at {early[0]}, before the accepted command ({run.accept_ms})")
    on = next((t for t, bits in run.requests if t >= run.accept_ms and bits & 1), None)
    if on is None:
        j.fail("ADCS not switched on after the accepted command")
    else:
        j.value(on - run.accept_ms, on)
    for t, p in run.hk:
        if p[7] != SAFE and run.modes_within(t, ACT_MS) == {SAFE}:
            j.fail(f"housekeeping says mode {p[7]} at {t}, in SAFE")
    return j.result()


def r9_rate(run: Run) -> Result:
    j = Judged(0, "wrong packets")
    j.worst = 0
    pairs = {(a, b) for (_, a), (_, b) in zip(run.modes, run.modes[1:])}
    if not {(DETUMBLE, NOMINAL), (NOMINAL, DETUMBLE)} <= pairs:
        j.fail("the rate never asked for both DETUMBLE to NOMINAL and back")
    if not any(p[7] in (DETUMBLE, NOMINAL) and run.mode_at(t) == NOMINAL for t, p in run.hk):
        j.fail("no housekeeping packet in NOMINAL")
    for t, p in run.hk:
        allowed = run.modes_within(t, ACT_MS)
        if p[7] not in allowed and p[7] != SAFE and allowed != {SAFE}:
            j.wrong(t, f"mode {p[7]} instead of {run.mode_at(t)}")
    return j.result()


def r10_switches(run: Run) -> Result:
    """The longest time the switch request contradicted the mode table."""
    j = Judged(ACT_MS, "ms")
    steps = [(r["t"], 0, "sun", r["sun"]) for r in run.eps]
    steps += [(t, 1, "mode", m) for t, m in run.modes]
    steps += [(t, 2, "request", bits) for t, bits in run.requests]
    steps.sort(key=lambda s: (s[0], s[1]))
    state = {"sun": 0, "mode": DETUMBLE, "request": 0}
    wrong_since: int | None = BOOT_MS
    j.value(0, BOOT_MS)
    for i, (t, _, kind, v) in enumerate(steps):
        state[kind] = v
        for cut, back in run.cuts:                  # without power it can switch nothing
            if wrong_since is not None and cut - ACT_MS <= wrong_since < back <= t:
                wrong_since = back
        if (i + 1 < len(steps) and steps[i + 1][0] == t) or t < BOOT_MS:
            continue
        bits, sun, mode = state["request"], state["sun"], state["mode"]
        silenced = any(off <= t < min(on, off + ADCS_OFF_MAX_MS)
                       for off, age, on in run.adcs_offs if age >= SILENCE_MIN_MS)
        ok = ((bool(bits & 1) == (mode != SAFE) or (silenced and not bits & 1))
              and bool(bits & 2) == (not sun)
              and (not bits & 4 or (mode == NOMINAL and bool(sun))))
        if ok and wrong_since is not None:
            j.value(t - wrong_since, wrong_since)
            wrong_since = None
        elif not ok and wrong_since is None:
            wrong_since = t
    if wrong_since is not None:
        j.value(run.end_ms - wrong_since, wrong_since)
    if len({r["sun"] for r in run.eps}) != 2 or all(m != SAFE for _, m in run.modes):
        j.fail("the run had no eclipse and sun, or no SAFE")
    return j.result()


def r11_floor(run: Run) -> Result:
    start = next((t for t, m in run.modes if m == NOMINAL), None)
    if start is None or not any(p[7] == NOMINAL for _, p in run.hk):
        return Result(False, None, FLOOR, "%", None, "never in NOMINAL", "min")
    after = [r for r in run.eps if r["t"] >= start]
    low = min(after, key=lambda r: r["soc_mp"])
    soc = low["soc_mp"] / 1000
    reason = "" if soc >= FLOOR else "true charge below the floor"
    if not any(not a["sun"] and b["sun"] for a, b in zip(after, after[1:])):
        reason = "no eclipse ended after the first NOMINAL"
    return Result(not reason, soc, FLOOR, "%", low["t"], reason, "min")


def r12_payload(run: Run) -> Result:
    best = cs_best.best(draw_energy(run.plan["seed"]))
    taken = sum(bool(r["payload"]) and r["pay_w"] != LATCH_W10 for r in run.eps) / 10
    if not best:
        return Result(False, None, SHARE, "% of best", None, "this draw allows no payload", "min")
    share = round(100 * taken / best, 1)
    reason = "" if share >= SHARE else f"{taken:g} s of payload, best {best:.1f} s"
    return Result(not reason, share, SHARE, "% of best", run.end_ms, reason, "min")


def r13_power_cut(run: Run) -> Result:
    j = Judged(POWER_MS, "ms")
    if len(run.cuts) != 2:
        j.fail(f"{len(run.cuts)} power cuts, not 2")
    for n, (cut, back) in enumerate(run.cuts, 1):
        command = run.by_name[f"cut{n}_cmd"]
        if run.answers.get(command["index"], (None, None))[1] != 0:
            j.fail(f"the command before cut {n} was not accepted")
        for name, want in ((f"cut{n}_replay", 4), (f"cut{n}_next", 0)):
            got = run.answers.get(run.by_name[name]["index"], (None, None))[1]
            if got != want:
                j.fail(f"{name} answered {'nothing' if got is None else got}, expected {want}")
        first = next(((t, p) for t, p in run.hk if t > back), None)
        if first is None:
            j.fail(f"no housekeeping packet after cut {n}")
            continue
        t, p = first
        j.value(t - back, t)
        if p[7] != run.mode_at(cut) and p[7] != run.mode_at(t):
            j.fail(f"mode {p[7]} after cut {n}, was {run.mode_at(cut)}")
        counter = int.from_bytes(p[13:17], "big")
        if counter != command["counter"]:
            j.fail(f"last accepted counter {counter} after cut {n}, was {command['counter']}")
        counts = [(at, int.from_bytes(q[2:4], "big") & 0x3FFF) for at, q in run.telem if len(q) >= 7]
        before = next((c for at, c in reversed(counts) if at <= cut), None)
        after = next((c for at, c in counts if at > cut), None)
        if before is None or after is None or (after - before) & 0x3FFF not in (1, 2):
            j.fail(f"sequence count {after} after cut {n}, was {before}")
    return j.result()


def transients(run: Run) -> list[tuple[int, int, int, bool]]:
    """Every stretch of 4.0 or 4.5 W: (power in 0.1 W, first report, end of its window, judged).
    The window ends LATCH_MS after the last report of the stretch, or before the first report of a
    latch-up, where that comes first: from then on there is a reason to switch off.

    A planner may switch the payload off at any moment, so a switch-off says something only if the
    planner had no reason: a transient is judged when in all of its window the sun shines, the
    computer is in NOMINAL, no power cut falls, and every reported charge is TRANSIENT_MARGIN or more above the level at which the schedule that
    predicts the rest of the sun switches off (cs_best.switch_off_level)."""
    found = []
    t0 = run.plan["draw"]["t0_ms"]
    i = 0
    while i < len(run.eps):
        watts, first = run.eps[i]["pay_w"], run.eps[i]["t"]
        j = i
        while j + 1 < len(run.eps) and run.eps[j + 1]["pay_w"] == watts:
            j += 1
        if watts in TRANSIENT_W10:
            last = run.eps[j]["t"]
            latch = next((r["t"] for r in run.eps[j:] if r["pay_w"] == LATCH_W10), run.end_ms)
            end = min(last + LATCH_MS, latch - 1)
            window = [r for r in run.eps[i:] if r["t"] <= end]
            judged = (run.modes_within(end, end - first) == {NOMINAL}
                      and not any(cut <= end and first <= back for cut, back in run.cuts)
                      and all(r["sun"] and r["rep_u8"] / 2 >= TRANSIENT_MARGIN
                              + cs_best.switch_off_level((T_SUN_MS - (r["t"] - t0) % T_ORBIT_MS) / 1000)
                              for r in window))
            found.append((watts, first, end, judged))
        i = j + 1
    return found


def left_on(run: Run, watts: int, changes: list[tuple[int, bool]]) -> tuple[int, int]:
    """(stretches the payload was left on through, stretches long enough to say so) of one normal power: the
    two reports of an inrush, or the first second of 4.0 W, and LATCH_MS more. It counts at any charge: a
    firmware that takes the transient for a latch-up never leaves the payload on, and one that spends its
    energy early never has a charge at which transients() may judge a switch-off."""
    kept = whole = i = 0
    while i < len(run.eps):
        first = last = run.eps[i]["t"]
        j = i
        while j + 1 < len(run.eps) and run.eps[j + 1]["pay_w"] == run.eps[i]["pay_w"]:
            j += 1
            last = run.eps[j]["t"]
        if run.eps[i]["pay_w"] == watts:
            until = min(last, first + NORMAL_MS) + LATCH_MS
            off = next((t for t, want in changes if not want and first <= t <= until), None)
            if watts == INRUSH_W10 or last - first >= NORMAL_MS or off is not None:
                whole += 1
                kept += off is None and until <= run.end_ms and not any(first <= back and cut <= until
                                                                        for cut, back in run.cuts)
        i = j + 1
    return kept, whole


def r14_latch_up(run: Run) -> Result:
    j = Judged(LATCH_MS, "ms")
    powers = {r["pay_w"] for r in run.eps}
    if not {*TRANSIENT_W10, LATCH_W10} <= powers:
        j.fail(f"the run had no inrush, no 4.0 W or no latch-up (reported: {sorted(powers)})")
    changes = []                                    # (time, payload requested)
    on = False
    for t, bits in run.requests:
        if bool(bits & 4) != on:
            on = bool(bits & 4)
            changes.append((t, on))
    high, latched = 0, False
    for r in run.eps:
        high = high + 1 if r["pay_w"] > 40 else 0
        if latched or high != 3 or r["pay_w"] != LATCH_W10:
            continue
        latched = True                              # one latch-up per run
        off = next((t for t, want in changes if t >= r["t"] - 200 and not want), None)
        if off is None:
            j.fail("the payload was not switched off")
            continue
        j.value(off - r["t"], off)
        again = next((t for t, want in changes if t > off and want), None)
        if again is not None and again - off < LATCH_OFF_MIN_MS:
            j.fail(f"payload on again after {again - off} ms at {again}")
        since = None                                # how long any planner would have run it
        for later in run.eps:
            if later["t"] < off + 2000 or (again is not None and later["t"] >= again):
                continue
            wanted = later["sun"] and later["rep_u8"] >= LATCH_U8 and run.mode_at(later["t"]) == NOMINAL
            since = (since if since is not None else later["t"]) if wanted else None
            if since is not None and later["t"] - since >= RETRY_MS:
                j.fail(f"payload not on again by {later['t']}")
                break
    # The nearest cases that must not act.
    counts = []
    for watts in TRANSIENT_W10[::-1]:
        kept, whole = left_on(run, watts, changes)
        if powers >= {watts} and not kept:
            j.fail(f"the payload was never left on through {NORMAL[watts]}")
        counts.append(f"{kept} of {whole} times through {NORMAL[watts]}")
    seen = transients(run)
    for watts, first, end, judged in seen:
        off = next((t for t, want in changes if not want and first <= t <= end), None)
        if judged and off is not None:
            j.fail(f"payload switched off at {off} for a transient of {watts / 10:.1f} W at {first}")
    result = j.result()
    result.note = f"payload left on {', '.join(counts)}"
    return result


def r15_adcs(run: Run) -> Result:
    j = Judged(SILENCE_MS, "ms")
    silence = run.events.get("adcs_silence")
    if silence is None or "adcs_gap" not in run.events:
        j.fail("the run had no gap and no silence of the ADCS")
        return j.result()
    for off, age, _ in run.adcs_offs:
        if age < SILENCE_MIN_MS:
            j.fail(f"ADCS switched off {age} ms after a rate report, at {off}")
    last = max((t for t, _ in run.rates if t <= silence), default=BOOT_MS)
    answer = next(((off, on) for off, _, on in run.adcs_offs if off >= silence), None)
    if answer is None:
        j.fail("the silent ADCS was not switched off")
        return j.result()
    off, on = answer
    j.value(off - last, off)
    if not ADCS_OFF_MIN_MS <= on - off <= ADCS_OFF_MAX_MS:
        j.fail(f"ADCS off for {on - off} ms at {off}")
    if not any(t > on for t, _ in run.rates):
        j.fail("no rate report after the ADCS was switched on again")
    return j.result()


def judge(out: Path) -> tuple[list[str], dict[str, Result]]:
    """(why the run cannot be judged, the result of each requirement)."""
    run = Run(out)
    r5, r6 = r5_r6_codes(run)
    results = {"R1": r1_period(run), "R2": r2_header(run), "R3": r3_content(run), "R4": r4_ack(run),
               "R5": r5, "R6": r6, "R7": r7_trip(run), "R8": r8_leave(run), "R9": r9_rate(run),
               "R10": r10_switches(run)}
    cuts = []
    if run.plan["level"] == 2:
        cuts = cut_problems(out)
        results |= {"R11": r11_floor(run), "R12": r12_payload(run), "R13": r13_power_cut(run),
                    "R14": r14_latch_up(run), "R15": r15_adcs(run)}
    return cuts + valid_problems(run), results


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    problems, results = judge(Path(argv[0]))
    for problem in problems:
        print(f"RUN FAIL {problem}")
    for rid, result in results.items():
        print(result.line(rid))
    if problems:
        return 3
    return 0 if all(r.ok for r in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
