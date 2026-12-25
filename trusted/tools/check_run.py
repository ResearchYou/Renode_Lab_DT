#!/usr/bin/env python3
"""The judge of one CarpatSat run, or of one native flight.

    check_run.py OUT      reads OUT/bus.log, OUT/radio.log and OUT/plan.json

One line per requirement R1 to R10 (SPEC section 3): id, PASS or FAIL, the worst measured value, the
limit and the time of the worst value (virtual ms). A requirement whose situation did not occur is a
FAIL with that reason. Exit 0: all pass; 1: a requirement failed; 3: the run cannot be judged (a
trusted node did not end, reports are missing, the battery left the twin, or at level 2 a power cut
did not happen).

The judge keeps its own copy of the computer's mode, from what the trusted nodes know: the unit
reports of bus.log and the accepted SET_MODE of radio.log. R7, R8, R9 and R10 compare the switch
requests and the mode in the housekeeping packets with it.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "trusted" / "model"))

from cs_plan import draw  # noqa: E402
from cs_twin import fly, report_times  # noqa: E402

SAFE, DETUMBLE, NOMINAL = 0, 1, 2
HK_PERIOD_MS, HK_JITTER_MS = 1000, 100        # R1
AGE_MS = 300                                  # R3
ACK_MS = 250                                  # R4
TRIP_MS = 400                                 # R7
ACT_MS = 500                                  # R8, R9, R10
TRIP_U8, LEAVE_U8 = 80, 110
BOOT_MS = 10
BATTERY_LIMIT = 0.1                           # points between the bus and the twin


@dataclass
class Result:
    ok: bool
    worst: float | None
    limit: float
    unit: str
    at: int | None
    reason: str = ""

    def line(self, rid: str) -> str:
        worst = "-" if self.worst is None else f"{self.worst:g}"
        at = "-" if self.at is None else str(self.at)
        text = f"{rid:3s} {'PASS' if self.ok else 'FAIL'} worst={worst} limit={self.limit:g} " \
               f"unit={self.unit} t={at}"
        return text + (f"  {self.reason}" if self.reason else "")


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
        return [c for c in self.commands
                if (c["kind"] == "T" and c["time_ms"] < self.end_ms) or c["row"] == "mode_cmds"]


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
        j.value(abs(b - a - HK_PERIOD_MS), b)
    j.value(max(0, run.end_ms - times[-1] - HK_PERIOD_MS), run.end_ms)
    return j.result()


def r2_header(run: Run) -> Result:
    j = Judged(0, "packets")
    j.worst = 0
    expected = (run.plan["draw"]["last_seq"] + 1) & 0x3FFF
    wrapped = False
    for t, p in run.telem:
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
        elif count != expected:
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
            when = [at for at, v in sent if at <= t and v == got[name]]
            if not when:
                j.fail(f"{name}={got[name]} never sent by the unit, packet at {t}")
                continue
            # the newest report may be older than the packet by its period: that age counts
            j.value(t - when[-1], t)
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
        if (i + 1 < len(steps) and steps[i + 1][0] == t) or t < BOOT_MS:
            continue
        bits, sun, mode = state["request"], state["sun"], state["mode"]
        ok = (bool(bits & 1) == (mode != SAFE) and bool(bits & 2) == (not sun)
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


def judge(out: Path) -> tuple[list[str], dict[str, Result]]:
    """(why the run cannot be judged, the result of each requirement)."""
    run = Run(out)
    r5, r6 = r5_r6_codes(run)
    results = {"R1": r1_period(run), "R2": r2_header(run), "R3": r3_content(run), "R4": r4_ack(run),
               "R5": r5, "R6": r6, "R7": r7_trip(run), "R8": r8_leave(run), "R9": r9_rate(run),
               "R10": r10_switches(run)}
    cuts = cut_problems(out) if run.plan["level"] == 2 else []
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
