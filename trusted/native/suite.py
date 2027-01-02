"""UnderDeck host suite, trusted side: inputs, measurements and limits.

driver.c runs the participant's fusion.c, control.c and health.c in a process of another user
and returns raw answers; everything that decides is here.  The controller's altitude is not
taken from that process either: its pulses are flown again through ``fly_pulses``.

Some inputs are drawn from the suite seed, so a table of answers from an earlier run is worth
nothing.  Limits are the statement's; where the flight has the same rule it has the same number.
"""

from __future__ import annotations

import math
import os
import random
import struct
from array import array
from dataclasses import dataclass
from typing import Callable

from labkit.hostjudge import Case, CaseResult, Verdict

STEP_S = 0.002
RAMP_US = 100
INVALID = 0xFFFFFFFF
TRACES = 6  # barometer noise is averaged over this many flights


@dataclass(frozen=True)
class Check:
    """One line of the suite: what was measured (a number, or None) and whether it is allowed."""

    id: str
    calls: tuple[str, ...]
    measure: Callable[..., float]
    low: float
    high: float
    unit: str = ""
    ok: Callable[..., bool] | None = None
    expected: str | None = None
    describe: Callable[..., str] | None = None

    @property
    def limit(self) -> str:
        if self.expected is not None:
            return self.expected
        unit = f" {self.unit}" if self.unit else ""
        if self.low == self.high:
            return f"{self.low:g}{unit}"
        if self.low == -math.inf:
            return f"at most {self.high:g}{unit}"
        if self.high == math.inf:
            return f"at least {self.low:g}{unit}"
        return f"{self.low:g} to {self.high:g}{unit}"


def _pack(code: str, values) -> bytes:
    return array(code, values).tobytes()


def _unpack(code: str, data: bytes) -> array:
    out = array(code)
    out.frombytes(data)
    return out


# --- fusion ----------------------------------------------------------------------------------


def _smooth(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3.0 - 2.0 * u)


def _climb(t: float) -> float:
    return 1.5 * _smooth((t - 0.2) / 2.8) + 4.5 * _smooth((t - 7.0) / 4.0)


def _landing(t: float) -> float:
    """Hold 2 m, then down at 0.4 m/s from 3 s, reached with a 0.25 s lag."""
    s = max(t - 3.0, 0.0)
    return max(2.0 - 0.4 * (s - 0.25 * (1.0 - math.exp(-s / 0.25))), 0.0)


def _sensors(rng: random.Random, path: Callable[[float], float], seconds: float, *, stuck_from: float | None = None):
    bias, p0 = rng.uniform(-0.3, 0.3), rng.uniform(99000.0, 103000.0)
    pressure = lambda z: round((p0 - 11.9 * z + rng.gauss(0, 4.0)) * 16)  # noqa: E731
    # Motors off: the accelerometer is steady on the platform, as in the flight.
    calib = (_pack("i", [round((9.81 + bias) * 1000)] * 500), _pack("I", [pressure(path(0.0)) for _ in range(50)]))
    acc, baro, ranges, truth = [], [], [], []
    held = pressure(path(0.0) + 2.2)
    for step in range(1, round(seconds / STEP_S) + 1):
        t = step * STEP_S
        z = path(t)
        a = (path(t + 0.001) - 2 * z + path(t - 0.001)) / 1e-6
        acc.append(round((a + 9.81 + bias + rng.gauss(0, 0.15)) * 1000))
        if step % 10 == 0:
            baro.append(held if stuck_from is not None and t >= stuck_from else pressure(path(t - 0.02)))
        if step % 20 == 0:
            m = z + rng.gauss(0, 0.010)
            ranges.append(round(m * 1000) if 0.05 <= m <= 4.0 else INVALID)
        if step % 5 == 0:
            truth.append((t, z))
    return bias, p0, calib, (_pack("i", acc), _pack("I", baro), _pack("I", ranges)), truth


# --- control ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Flight:
    """The vehicle and script of one closed-loop run; the order is that of driver.c."""

    mass: float
    force: float
    volts: float
    step_at: float
    first: float
    second: float
    brown_from: float = 1e9
    brown_to: float = 1e9
    seconds: float = 16.0
    arm: float = 1.0

    def args(self) -> tuple[bytes]:
        return (struct.pack("<12d", self.mass, self.force, self.volts, self.arm, self.step_at, self.first,
                            self.second, self.brown_from, self.brown_to, self.seconds, 0.0, 0.0),)


def fly_pulses(flight: Flight, pulses) -> list[tuple[float, float, float]]:
    """(t, z, vz) before every step: the vehicle of driver.c, operation for operation."""
    out = []
    z = vz = motor = armed_s = 0.0
    for step, pulse in enumerate(pulses):
        t = step * 0.002
        out.append((t, z, vz))
        if t < flight.arm:
            continue
        u = min(max((pulse - 1000.0) / 1000.0, 0.0), 1.0)
        motor += (u - motor) * 0.002 / 0.040
        volt = (flight.volts - 0.012 * armed_s) / 16.8
        thrust = 32.0 * (0.3 * motor + 0.7 * motor * motor) * volt * volt
        if flight.brown_from <= t < flight.brown_to:
            thrust = min(thrust, 0.30 * 32.0 * volt * volt)
        vz += ((thrust - 0.25 * vz * abs(vz) + flight.force) / flight.mass - 9.81) * 0.002
        z += vz * 0.002
        if z <= 0:
            z, vz = 0.0, max(vz, 0.0)
        armed_s += 0.002
    return out


def _mean(values) -> float:
    values = list(values)
    return sum(values) / len(values)


# --- the suite -------------------------------------------------------------------------------


def build(seed: int, level: int | str | None = None) -> tuple[list[Case], list[Check]]:
    """The calls to make and the checks on their answers, for one suite seed."""
    if level is None:
        level = int(os.environ.get("QUAD_LEVEL", "1").strip() or "1")
    level = int(level)
    rng = random.Random(seed)
    calls: dict[str, tuple[str, tuple]] = {}
    checks: list[Check] = []

    def check(name, on, measure, low=-math.inf, high=math.inf, unit="", ok=None, expected=None, describe=None):
        checks.append(Check(name, (on,) if isinstance(on, str) else tuple(on), measure, low, high, unit, ok,
                            expected, describe))

    # Fusion.
    bias, p0, calib, _, _ = _sensors(rng, _climb, 0.1)
    calls["calibrate"] = ("est_calibrate", calib)
    cal = lambda i: lambda v: _unpack("f", v[0])[i]  # noqa: E731
    check("accelerometer bias error", "calibrate", lambda v: abs(cal(0)(v) - bias), high=0.01, unit="m/s^2")
    check("barometer reference error", "calibrate", lambda v: abs(cal(1)(v) - p0), high=4.0, unit="Pa")
    check("altitude and speed are zero after calibration", "calibrate",
          lambda v: abs(cal(2)(v)) + abs(cal(3)(v)), high=1e-4)
    check("calibrated is set", "calibrate", lambda v: v[1], 1, 1)

    truths = []
    for i in range(TRACES):
        _, _, calib_i, flight, truth = _sensors(rng, _climb, 15.0)
        calls[f"climb{i}"] = ("est_fly", (*calib_i, *flight, 0))
        truths.append(truth)

    def pooled(keep):
        def measure(*answers):
            errors = [(z - want) ** 2 for (data,), truth in zip(answers, truths)
                      for z, (t, want) in zip(_unpack("f", data), truth) if keep(t, want)]
            return math.sqrt(_mean(errors))
        return measure

    climbs = [f"climb{i}" for i in range(TRACES)]
    check("altitude error with the rangefinder in range (RMS)", climbs, pooled(lambda t, z: 0.2 < z < 3.9),
          high=0.05, unit="m")
    check("altitude error above 5.5 m on the barometer (RMS)", climbs, pooled(lambda t, z: z > 5.5 and t > 11.5),
          high=0.10, unit="m")
    _, _, calib_l, flight, landing = _sensors(rng, lambda t: 2.0 - _landing(0) + _landing(t), 7.5, stuck_from=1.0)
    calls["landing"] = ("est_fly", (*calib_l, *flight, 1))
    # The filter starts at 0 and the vehicle holds 2 m: the rangefinder must pull it there.
    check("altitude error in a landing with the barometer off (largest)", "landing",
          lambda v: max(abs(z - want) for z, (t, want) in zip(_unpack("f", v[0]), landing) if t > 2.5 and want > 0.1),
          high=0.10, unit="m")
    # A flight lands on the rangefinder and hides this error when the fault comes at 2 m.
    other = _pack("I", [value + 500 for value in _unpack("I", flight[1])])
    calls["landing_other"] = ("est_fly", (*calib_l, flight[0], other, flight[2], 1))
    check("change of the altitude when a barometer that is off reads otherwise", ("landing", "landing_other"),
          lambda a, b: max(abs(x - y) for x, y in zip(_unpack("f", a[0]), _unpack("f", b[0]))), high=1e-4, unit="m")
    for mm, used in ((49, 0), (50, 1), (4000, 1), (4001, 0), (INVALID, 0)):
        calls[f"range{mm}"] = ("est_range", (*calib, mm))
        label = "0xFFFFFFFF" if mm == INVALID else str(mm)
        value_m = mm * 0.001 if mm != INVALID else 0.0

        def ok(v, used=used, value_m=value_m):
            z, base = _unpack("f", v[0])[0], _unpack("f", v[0])[1]
            if used:
                span = value_m - base
                return (z - base) / span >= 0.5 if span else abs(z - base) <= 1e-6
            return abs(z - base) <= 0.001

        check(f"rangefinder value {label} is {'used' if used else 'ignored'}", f"range{mm}",
              lambda v: _unpack("f", v[0])[0], unit="m", ok=ok,
              expected=(f"at least half way from the estimate without values to {value_m:g} m" if used
                        else "within 0.001 m of the estimate without values"))

    # Control: closed loop on a vehicle drawn from the flight's own ranges.
    def vehicle(base, **script):
        return Flight(mass=base * rng.uniform(0.92, 1.08), volts=rng.uniform(14.4, 14.8), **script)

    up = vehicle(1.40, force=0.0, step_at=8.0, first=1.5, second=6.0)
    down = vehicle(1.15, force=0.0, step_at=10.0, first=6.0, second=2.0)
    brown = vehicle(1.15, force=0.0, step_at=4.0, first=1.5, second=6.0, brown_from=10.0, brown_to=11.5, seconds=20.0)
    push = rng.choice((-1.0, 1.0)) * rng.uniform(1.0, 1.5)
    pushed = vehicle(1.30, force=push, step_at=99.0, first=2.0, second=2.0, seconds=20.0)
    for name, flight in (("up", up), ("down", down), ("brown", brown), ("pushed", pushed)):
        calls[name] = ("ctl_fly", flight.args())

    def path(flight, measure):
        return lambda v: measure(fly_pulses(flight, _unpack("H", v[0])))

    def between(track, a, b):
        return [z for t, z, _ in track if a <= t < b]

    def first_time(track, reached):
        return next((t for t, z, _ in track if reached(z)), math.inf)

    check("largest pulse before ARM", "up", lambda v: max(_unpack("H", v[0])[:500]), 1000, 1000, "us")
    check("smallest pulse", "up", lambda v: min(_unpack("H", v[0])), low=1000, unit="us")
    check("largest pulse", "brown", lambda v: max(_unpack("H", v[0])), high=2000, unit="us")
    check("largest pulse rise in 10 ms", "up",
          lambda v: max(b - a for a, b in zip(_unpack("H", v[0]), _unpack("H", v[0])[5:])), high=RAMP_US, unit="us")
    check("time from ARM to 1.5 m +-0.35 m", "up", path(up, lambda k: first_time(k, lambda z: z >= 1.15) - 1.0),
          high=3.0, unit="s")
    check("takeoff overshoot", "up", path(up, lambda k: max(between(k, 1, 8)) - _mean(between(k, 7, 8))),
          high=0.30, unit="m")
    check("step 1.5 to 6.0 m, rise from 10 to 90 %", "up",
          path(up, lambda k: first_time(k, lambda z: z >= 5.55) - first_time(k, lambda z: z >= 1.95)),
          high=4.0, unit="s")
    check("step overshoot", "up", path(up, lambda k: max(between(k, 8, 16)) - _mean(between(k, 15, 16))),
          high=0.50, unit="m")
    check("altitude error after the step", "up", path(up, lambda k: abs(_mean(between(k, 15, 16)) - 6.0)),
          high=0.05, unit="m")
    check("largest climb speed", "up", path(up, lambda k: max(v for _, _, v in k)), high=2.5, unit="m/s")
    check("largest sink speed", "down", path(down, lambda k: max(-v for _, _, v in k)), high=1.2, unit="m/s")
    check("overshoot after 1.5 s of reduced thrust", "brown",
          path(brown, lambda k: max(between(k, 11.5, 20)) - _mean(between(k, 19, 20))), high=0.50, unit="m")
    check("altitude error with a constant vertical force", "pushed",
          path(pushed, lambda k: abs(_mean(between(k, 18, 20)) - 2.0)), high=0.05, unit="m")
    check("mode on the first armed step (1 TAKEOFF)", "up", lambda v: v[1][500], 1, 1)
    check("mode after the takeoff (2 HOLD)", "up", lambda v: v[1][-1], 2, 2)

    # Control: single answers.
    hold = [1, 2.0, 2.0, 0.0, 0, 0, -0.4]
    rows, commands = [hold] * 50, (-0.35, -0.8, -0.81, -1.5, -0.2, -0.19, 0.3)
    rows += [[1, 2.0, 2.0, 0.0, 1, 0, c] for c in commands]
    rows += [[1, 2.0, 2.0, 0.0, 0, 0, -0.4]] * 5   # the flag goes away: the mode must not
    rows += [[1, 2.0, 0.0, 0.0, 0, 1, -0.4]] + [[1, 2.0, 0.0, 0.0, 0, 0, -0.4]] * 5
    calls["modes"] = ("ctl_feed", (_pack("f", [x for r in rows for x in r]),))
    fault, clear, landed = 50, 50 + len(commands), 55 + len(commands)
    check("mode on the step with baro_fault (3 FAILSAFE_LAND)", "modes", lambda v: v[1][fault], 3, 3)
    check("mode_changed on that step", "modes", lambda v: v[2][fault], 1, 1)
    check("mode after baro_fault went back to 0 (3 FAILSAFE_LAND)", "modes", lambda v: v[1][clear + 4], 3, 3)
    check("failsafe speed command, largest distance from failsafe_vz limited to -0.8..-0.2", "modes",
          lambda v: max(abs(got - min(max(c, -0.8), -0.2)) for c, got in zip(commands, _unpack("f", v[3])[fault:])),
          high=0.001, unit="m/s")
    check("mode after touchdown (4 LANDED)", "modes", lambda v: v[1][landed], 4, 4)
    check("mode 10 ms after touchdown (4 LANDED)", "modes", lambda v: v[1][-1], 4, 4)
    check("largest pulse after touchdown", "modes", lambda v: max(_unpack("H", v[0])[landed:]), 1000, 1000, "us")

    # A second flight must start like the first.
    # 0.1 m low for 1.2 s: a small error, so that an integral band does not keep the integral at 0.
    sag = [[1, 2.0, 1.9, 0.0, 0, 0, -0.4]] * 600
    again = sag + [[0, 0, 0, 0, 0, 0, 0]] * 5 + [[2, 2.0, 1.9, 0.0, 0, 0, -0.4]] + sag[1:]
    calls["again"] = ("ctl_feed", (_pack("f", [x for r in again for x in r]),))
    check("second flight after control_begin_flight, largest pulse difference from the first", "again",
          lambda v: max(abs(a - b) for a, b in zip(_unpack("H", v[0])[:600], _unpack("H", v[0])[605:])),
          high=1, unit="us")

    # Health. One row per 2 ms step; a barometer sample every tenth.
    start = rng.randrange(100, 100000)
    base = rng.randrange(1500000, 1600000)

    def feed(samples, tail=0, z=2.0, failsafe=0, baro_alt=None):
        """samples: pressure of each new barometer sample, None for one that does not come."""
        seq, value, out = start, 0, []
        alt = z if baro_alt is None else baro_alt
        for sample in samples:
            for step in range(10):
                if step == 0 and sample is not None:
                    seq, value = seq + 1, sample
                out.append((seq, value, z, alt, failsafe))
        return out + [(seq, value, z, alt, failsafe)] * tail

    def pack(rows_):
        raw = b"".join(struct.pack("<IIffI", *row) for row in rows_)
        return tuple(raw[i:i + 60000] for i in range(0, len(raw), 60000))

    healthy = [base + rng.randrange(1, 4000) * 2 + i % 2 for i in range(60)]  # neighbours always differ
    held3 = healthy[:30] + [healthy[29]] * 3 + healthy[30:]
    held4 = healthy[:30] + [healthy[29]] * 4 + healthy[30:]
    gap = healthy[:30] + [None] * 22 + healthy[30:]
    calls["held3"] = ("health_feed", (start, *pack(feed(held3))))
    calls["held4"] = ("health_feed", (start, *pack(feed(held4))))
    calls["gap"] = ("health_feed", (start, *pack(feed(gap))))
    calls["lost"] = ("health_feed", (start, *pack(feed(healthy[:30], tail=400) + feed(healthy[:1]))))

    def fault_at(flags):
        return next((i for i, f in enumerate(flags) if f & 4), math.inf)

    last = 29 * 10  # the step of the last fresh sample
    check("steps with new_baro_sample, for 63 samples", "held3", lambda v: sum(f & 1 for f in v[0]), 63, 63)
    check("A, A, A, A is harmless, A, A, A, A, A is a fault (0 none)", "held3",
          lambda v: max(f & 4 for f in v[0]) // 4, 0, 0)
    # found on the fourth repeat, or before the next sample: a design may judge the barometer every 20 ms
    check("repeats of a value until the stuck fault", "held4", lambda v: (fault_at(v[0]) - last) / 10, 4, 4.9)
    check("steps with new_fault", "held4", lambda v: sum(f >> 1 & 1 for f in v[0]), 1, 1)
    check("stuck fault is still set at the end (1 set)", "held4", lambda v: v[0][-1] >> 2 & 1, 1, 1)
    check("fault after 0.46 s without a sample (0 none)", "gap", lambda v: max(f & 4 for f in v[0]) // 4, 0, 0)
    check("time without a sample until the missing fault", "lost",
          lambda v: (fault_at(v[0]) - last) * STEP_S, 0.499, 0.60, "s")
    check("missing fault is still set after a new sample (1 set)", "lost", lambda v: v[0][-1] >> 2 & 1, 1, 1)
    check("descent command while the fault is present", "lost", lambda v: _unpack("f", v[1])[-1], -0.8001, -0.1999,
          "m/s")
    end = feed(healthy[:2], z=-0.03) + feed(healthy[2:4], z=0.05, failsafe=1)
    down_at = len(end)
    end += feed(healthy[4:5], z=-0.016, failsafe=1) + feed(healthy[5:6], z=0.05, failsafe=1)
    calls["touch"] = ("health_feed", (start, *pack(end)))
    check("touchdown before the failsafe, or at 0.05 m (0 none)", "touch",
          lambda v: max(f >> 3 & 1 for f in v[0][:down_at]), 0, 0)
    check("touchdown and disarm at -0.016 m (24 both)", "touch", lambda v: v[0][down_at] & 24, 24, 24)
    check("touchdown stays set (1 set)", "touch", lambda v: v[0][-1] >> 3 & 1, 1, 1)

    # Barometer noise cases: 50 Hz, z constant, noise sd 0.34 m clipped at 4 sigma.
    z_noise = 2.0
    p_base = rng.randrange(1500000, 1600000)
    noise_sd = 0.34

    def clipped(rng_):
        return max(-4.0 * noise_sd, min(4.0 * noise_sd, rng_.gauss(0.0, noise_sd)))

    def pack_noise(samples):
        """samples: [(p, baro_alt), ...] at 50 Hz, each held for ten 2 ms steps by the driver."""
        return b"".join(struct.pack("<If", p_value, alt_value) for p_value, alt_value in samples)

    if level == 2:
        for name, sign in (("up", 1.0), ("down", -1.0)):  # the flight draws one of them, a detector needs both
            shift_i = rng.randrange(round(30.5 * 50), round(52.0 * 50) + 1)
            samples = [(p_base + 2 * i + i % 2, z_noise + clipped(rng) + (sign * 1.5 if i >= shift_i else 0.0))
                       for i in range(60 * 50)]
            calls[f"shift_{name}"] = ("health_noise", (start, pack_noise(samples)))
            check(f"time from a barometer shift of 1.5 m {name} to the fault", f"shift_{name}",
                  lambda v, step=shift_i * 10: (fault_at(v[0]) - step) * STEP_S, 0.0, 0.5, "s")

    samples = []
    for i in range(60 * 50):
        samples.append((p_base + 2 * i + (i % 2), z_noise + clipped(rng)))
    def false_alarm(pattern):
        """Words for a fault reported in a healthy pattern: kind, time and what was fed."""
        def describe(v):
            flags = v[0]
            step = next((i for i, f in enumerate(flags) if f & 4), None)
            if step is None:
                return "no fault"
            t = step * STEP_S
            if step % 10:
                kind = "missing"
            elif pattern == "slow" and (step // 10) % 4:
                kind = "stuck"
            else:
                kind = "jump"
            fed = ("a new value every 20 ms for 60 s, drawn noise sd 0.34 m clipped at +-4 sigma, no repeats and no pause"
                   if pattern == "noise" else "20 s of each value repeated four times, no pause")
            return f"reported a {kind} fault at {t:.2f} s ({fed})"
        return describe

    calls["quiet"] = ("health_noise", (start, pack_noise(samples)))
    check("no fault in a 60 s barometer with drawn noise", "quiet",
          lambda v: max(f & 4 for f in v[0]) // 4, 0, 0, describe=false_alarm("noise"))

    samples = []
    for group in range(20 * 50 // 4):
        p_value, alt_value = p_base + 2 * group + (group % 2), z_noise + clipped(rng)
        samples.extend([(p_value, alt_value)] * 4)
    calls["slow_repeats"] = ("health_noise", (start, pack_noise(samples)))
    check("no fault in the slow barometer pattern of four repeats", "slow_repeats",
          lambda v: max(f & 4 for f in v[0]) // 4, 0, 0, describe=false_alarm("slow"))

    cases = [Case(name, call, args, lambda values: True, timeout_s=20.0) for name, (call, args) in calls.items()]
    return cases, checks


def measure(checks: list[Check], answers: Verdict) -> list[dict]:
    """One row per check: id, ok, detail, expected, actual. A call without an answer fails its checks."""
    got: dict[str, CaseResult] = {r.id: r for r in answers.results}
    rows = []
    for check in checks:
        missing = next((got[c] for c in check.calls if got[c].values is None), None)
        actual = ""
        if missing is None:
            try:
                args = [got[c].values for c in check.calls]
                value = check.measure(*args)
                ok = check.ok(*args) if check.ok is not None else check.low <= value <= check.high  # False for NaN
                actual = f"{value:.4g}{' ' + check.unit if check.unit else ''}"
            except (ArithmeticError, IndexError, TypeError, ValueError, struct.error) as err:
                ok, actual = False, f"an answer of the wrong form ({type(err).__name__})"
        else:
            ok, actual = False, f"no answer: {missing.detail}"
        if not ok and missing is None and check.describe is not None:
            try:
                actual = check.describe(*args)
            except (ArithmeticError, IndexError, TypeError, ValueError, struct.error):
                pass
        rows.append({"id": check.id, "ok": ok, "expected": check.limit, "actual": actual})
    return rows
