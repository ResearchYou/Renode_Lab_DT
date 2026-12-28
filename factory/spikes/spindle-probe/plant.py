#!/usr/bin/env python3
"""Host copy of MotorPlant.cs's arithmetic (PLANT.md) and the five Q0 cases on 20 drawn motors."""
import math
import random

VBUS = 24.0        # V
VD = 0.7           # V, body diode drop
POLE_PAIRS = 2
ILIM = 5.0         # A, rated phase current
# name: (nominal, relative tolerance of the draw)
NOMINAL = {
    "r": (1.0, 0.10),       # ohm per phase
    "l": (1.0e-3, 0.10),    # H per phase
    "ke": (0.010, 0.05),    # V s/rad per phase (mechanical speed)
    "j": (2.0e-5, 0.15),    # kg m2
    "b": (5.0e-6, 0.20),    # N m s/rad
    "tc": (0.005, 0.20),    # N m, Coulomb friction
}
# Hall code (A + 2B + 4C) -> (phase driven high, phase held low); 0 = A, 1 = B, 2 = C.
FORWARD = {5: (0, 1), 1: (0, 2), 3: (1, 2), 2: (1, 0), 6: (2, 0), 4: (2, 1)}
REVERSE = {k: (lo, hi) for k, (hi, lo) in FORWARD.items()}


def draw_motor(seed):
    rng = random.Random(seed)
    return {k: v * (1.0 + tol * (2.0 * rng.random() - 1.0)) for k, (v, tol) in NOMINAL.items()}


def trap(deg):
    """Trapezoidal back-EMF shape: +1 on 30..150, -1 on 210..330, linear between."""
    d = deg % 360.0
    if d < 30.0:
        return d / 30.0
    if d <= 150.0:
        return 1.0
    if d < 210.0:
        return (180.0 - d) / 30.0
    if d <= 330.0:
        return -1.0
    return (d - 360.0) / 30.0


def hall(theta):
    d = math.degrees(theta * POLE_PAIRS) % 360.0
    a = (d - 30.0) % 360.0 < 180.0
    b = (d - 150.0) % 360.0 < 180.0
    c = (d - 270.0) % 360.0 < 180.0
    return int(a) + 2 * int(b) + 4 * int(c)


class Motor:
    def __init__(self, m):
        self.m = m
        self.i = [0.0, 0.0, 0.0]
        self.w = 0.0
        self.theta = math.radians(60.0 / POLE_PAIRS)  # middle of Hall code 5
        self.jam = False

    def step(self, h, en, duty, load):
        m, i = self.m, self.i
        deg = math.degrees(self.theta * POLE_PAIRS)
        f = [trap(deg), trap(deg - 120.0), trap(deg - 240.0)]
        e = [m["ke"] * self.w * f[k] for k in range(3)]
        v = [0.0, 0.0, 0.0]
        on = [False, False, False]
        for k in range(3):
            if en[k]:
                v[k], on[k] = duty[k] * VBUS, True
            elif i[k] > 0.0:
                v[k], on[k] = -VD, True
            elif i[k] < 0.0:
                v[k], on[k] = VBUS + VD, True
        n = sum(on)
        if n >= 2:
            vn = sum(v[k] - e[k] for k in range(3) if on[k]) / n
            for k in range(3):  # an open terminal outside the rails starts its diode
                if not on[k] and not -VD <= vn + e[k] <= VBUS + VD:
                    v[k], on[k] = (VBUS + VD if vn + e[k] > 0.0 else -VD), True
            n = sum(on)
            vn = sum(v[k] - e[k] for k in range(3) if on[k]) / n
            new = [i[k] + h / m["l"] * (v[k] - vn - e[k] - m["r"] * i[k]) if on[k] else 0.0
                   for k in range(3)]
            for k in range(3):  # a diode does not let the current change sign
                if not en[k] and on[k] and new[k] * i[k] < 0.0:
                    new[k] = 0.0
                    on[k] = False
            rest = [k for k in range(3) if on[k]]
            if len(rest) >= 2:
                excess = sum(new) / len(rest)
                for k in rest:
                    new[k] -= excess
            else:
                new = [0.0, 0.0, 0.0]
            i[:] = new
        else:
            i[:] = [0.0, 0.0, 0.0]
        torque = m["ke"] * sum(f[k] * i[k] for k in range(3))
        drag = m["tc"] + load
        if self.jam:
            self.w = 0.0
        elif self.w == 0.0:
            if abs(torque) > drag:
                self.w = h / m["j"] * (torque - math.copysign(drag, torque))
        else:
            new_w = self.w + h / m["j"] * (torque - math.copysign(drag, self.w) - m["b"] * self.w)
            self.w = 0.0 if new_w * self.w < 0.0 else new_w
        self.theta += h * self.w


def hand_speed(m, duty, load):
    """Steady speed by hand: D V = 2 ke w + 2 R I + (3 p w L / pi) I, I = (tc + load + b w) / (2 ke).

    The last term is the voltage lost while the current moves from one phase to the next.
    """
    w = 0.0
    for _ in range(50):
        current = (m["tc"] + load + m["b"] * w) / (2 * m["ke"])
        w = (duty * VBUS - 2 * m["r"] * current) / (
            2 * m["ke"] + 3 * POLE_PAIRS * m["l"] * current / math.pi)
    return w


def run(m, table, seconds, duty, load=0.02, h=20e-6, limit=False, jam_at=None):
    """Ideal commutation every step; returns (mean speed of the last 20 %, peak |i|, at_jam_100ms)."""
    mot = Motor(m)
    peak, total, count, ceil = 0.0, 0.0, 0, (0.0 if limit else 1.0)
    jam_i, jam_w, out = 0.0, None, None
    steps = int(round(seconds / h))
    for n in range(steps):
        t = n * h
        hi, lo = table[hall(mot.theta)]
        if limit and n % int(round(200e-6 / h)) == 0:
            ceil = min(1.0, max(0.0, ceil + (4.0 - mot.i[hi]) * 0.004))
        en, d = [False] * 3, [0.0] * 3
        en[hi] = en[lo] = True
        d[hi] = min(duty, ceil)
        if jam_at is not None and t >= jam_at:
            mot.jam = True
        mot.step(h, en, d, load)
        cur = max(abs(x) for x in mot.i)
        peak = max(peak, cur)
        if n >= steps * 4 // 5:
            total += mot.w
            count += 1
        if jam_at is not None and jam_at <= t < jam_at + 0.1:
            jam_i = max(jam_i, cur)
            jam_w = mot.w
    if jam_at is not None:
        out = (jam_i, jam_w)
    return total / count, peak, out


def summary(name, values, unit):
    s = sorted(values)
    print(f"{name}: n={len(s)} min={s[0]:.3f} median={s[len(s) // 2]:.3f} max={s[-1]:.3f} {unit}")


def main():
    wrong = dict(FORWARD)
    wrong[3] = (0, 1)
    err, wr, rev, pk, pkl, ji, jw = [], [], [], [], [], [], []
    for seed in range(1, 21):
        m = draw_motor(seed)
        ref = hand_speed(m, 0.5, 0.02)
        w, _, _ = run(m, FORWARD, 1.0, 0.5)
        err.append(100.0 * (w - ref) / ref)
        wr.append(run(m, wrong, 1.0, 0.5)[0] / ref)
        rev.append(run(m, REVERSE, 1.0, 0.5)[0] / ref)
        pk.append(run(m, FORWARD, 0.1, 0.6)[1])
        pkl.append(run(m, FORWARD, 0.1, 0.6, limit=True)[1])
        _, _, (i100, w100) = run(m, FORWARD, 0.8, 0.5, jam_at=0.6)
        ji.append(i100)
        jw.append(w100)
    summary("case1 correct table, speed error against hand value", err, "%")
    summary("case2 one wrong entry, speed / hand value", wr, "")
    summary("case3 reversed table, speed / hand value", rev, "")
    summary("case4 no current limit at duty 0.6, peak |i|", pk, f"A (limit {ILIM} A)")
    summary("case4b with a 200 us limiter set at 4 A, peak |i|", pkl, "A")
    summary("case5 jam, peak |i| in 100 ms", ji, "A")
    summary("case5 jam, speed after 100 ms", jw, "rad/s")


if __name__ == "__main__":
    main()
