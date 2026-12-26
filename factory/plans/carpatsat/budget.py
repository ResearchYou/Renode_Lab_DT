#!/usr/bin/env python3
"""Offline power budget of CarpatSat: failure rates behind the SPEC's energy limits.

Two compressed orbits (1 virtual second = 110 s of orbit) with the draws of SPEC.md section 4.
A run fails when the true state of charge leaves the floor after the first NOMINAL, when
the planner falls back to SAFE, or when the payload runs for less than the required share of
the best schedule possible with that draw.

  python3 budget.py --runs 5000
"""
import argparse
import random

ORBIT_RATIO = 110        # seconds of orbit per virtual second
SPEED = ORBIT_RATIO / 3600.0   # hours of orbit per virtual second
DT = 0.1                 # EPS report period, virtual s
FLOOR = 46.0             # % true state of charge after the first NOMINAL
SHARE = 0.30             # of the best possible payload time
BASE, ADCS, HEATER, PAYLOAD = 0.90, 0.70, 0.70, 4.00   # W
P_SUN_RANGE, CAP_RANGE = (4.2, 4.8), (7.6, 8.4)   # W, Wh
# a 95-minute orbit, in whole bench milliseconds as the bench keeps it (cs_plan.py)
T_SUN, T_ECL = (4_050_000 // ORBIT_RATIO) / 1000, (1_650_000 // ORBIT_RATIO) / 1000
# SAFE -> DETUMBLE at 55.0 % by command, the rate script starts 2 s later, ten calm reports follow:
# NOMINAL comes about 4.9 s after 55.0 % is reported (cs12's study; without it the model enters
# NOMINAL at 55 % and calls that the lowest charge "in NOMINAL")
NOMINAL_AFTER_55_S = 4.9
# level 2 ends at a fixed time (cs_plan.py): 10 s, one sun, one orbit, 10.2 s
END_S = 10.0 + T_SUN + (T_SUN + T_ECL) + 10.2


def draw(seed):
    r = random.Random(seed)
    return dict(p_sun=r.uniform(*P_SUN_RANGE), cap=r.uniform(*CAP_RANGE), bias=r.uniform(-1, 1),
                load=r.uniform(0.96, 1.04), soc0=r.uniform(43.0, 44.5), t0=r.uniform(8.0, 10.0),
                rng=r)


def fly(d, planner, latchup=True, nominal_after=0.0, end=None):
    """planner(reported SoC, sun, seconds to eclipse, payload on now) -> payload on."""
    soc, t, mode, pay, on_time = d["soc0"], 0.0, "NOMINAL0", False, 0.0
    low, trips, latched_until, latch_at = 100.0, 0, -1.0, 3.0
    t_safe = t_exit = t_pay = None
    bottom = 100.0
    # defaults: NOMINAL at the command and two orbits after the first sunrise, the model the
    # scenario's twin is tested against; main() passes the bench's delay and its fixed end
    end = d["t0"] + 2 * (T_SUN + T_ECL) if end is None else end
    while t < end:
        phase = (t - d["t0"]) % (T_SUN + T_ECL)
        sun = t >= d["t0"] and phase < T_SUN
        rep = round((soc + d["bias"]) * 2) / 2
        if mode != "SAFE" and rep < 40.0:
            trips += mode == "NOMINAL"
            mode = "SAFE"
            t_safe = t_safe or t
        if mode == "SAFE" and rep >= 55.0:
            mode = "DETUMBLE"           # the ground's command, sent once 55.0 % is reported
            t_exit = t_exit or t
        if mode == "DETUMBLE" and t >= t_exit + nominal_after:
            mode = "NOMINAL"
        want = mode == "NOMINAL" and sun and t > latched_until and \
            planner(rep, sun, T_SUN - phase, pay)
        pay = want
        watts = BASE + (ADCS if mode != "SAFE" else 0) + (0 if sun else HEATER) \
            + (PAYLOAD if pay else 0)
        if pay:
            on_time += DT
            t_pay = t_pay or t
            # one latch-up, cleared in 0.5 s; the bench holds it until the second sun
            if latchup and on_time > latch_at and t >= d["t0"] + T_SUN + T_ECL:
                soc -= 2.4 * 0.5 * SPEED / d["cap"] * 100
                latched_until, latch_at = t + 2.0, 1e9
        net = (d["p_sun"] if sun else 0.0) - watts * d["load"]
        soc = min(100.0, soc + net * DT * SPEED / d["cap"] * 100)
        bottom = min(bottom, soc)
        if mode == "NOMINAL":
            low = min(low, soc)
        t += DT
    return dict(low=low, trips=trips, pay=on_time, t_safe=t_safe, t_exit=t_exit, t_pay=t_pay,
                bottom=bottom)


def eclipse_need():
    """% of a 7.6 Wh battery that one eclipse takes in NOMINAL, from the datasheet loads."""
    return (BASE + ADCS + HEATER) * T_ECL * SPEED / CAP_RANGE[0] * 100


def gate(margin, hyst=2.0):
    level = FLOOR + eclipse_need() + margin
    return lambda rep, sun, tte, on: rep >= (level - hyst if on else level)


def predictive(margin):
    """Runs the payload when the sun left still recharges to the level the eclipse needs."""
    level = FLOOR + eclipse_need() + margin

    def f(rep, sun, tte, on):
        # 4.2 W is the datasheet's lowest array power, 8.4 Wh the largest battery.
        gain_after = (P_SUN_RANGE[0] - (BASE + ADCS) * 1.04) * max(0, tte - 1.0) * SPEED / CAP_RANGE[1] * 100
        return rep + gain_after >= level + (0 if on else 1.0)
    return f


def best(d, **bench):
    """Best payload time among fixed thresholds and the predictive rule, for this draw only."""
    top = 0.0
    for lvl in range(56, 90):
        r = fly(d, lambda rep, sun, tte, on, l=lvl: rep >= (l - 1 if on else l), latchup=False, **bench)
        if r["low"] >= FLOOR and not r["trips"]:
            top = max(top, r["pay"])
    p = predictive(0.0)
    r = fly(d, p, latchup=False, **bench)
    if r["low"] >= FLOOR and not r["trips"]:
        top = max(top, r["pay"])
    return top


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1000)
    n = ap.parse_args().runs
    print(f"one eclipse in NOMINAL takes {eclipse_need():.1f} % of the smallest battery")
    plans = {"gate +2": gate(2), "gate +4": gate(4), "gate +6": gate(6), "gate +10 (accepted)": gate(10),
             "predictive +18": predictive(18), "predictive +20 (reference)": predictive(20),
             "predictive +24": predictive(24),
             "MUTANT payload whenever sun": lambda *a: True,
             "MUTANT floor only (55 %)": lambda rep, *a: rep >= 55,
             "MUTANT never": lambda *a: False}
    bench = dict(nominal_after=NOMINAL_AFTER_55_S, end=END_S)   # the level 2 bench as it runs
    rs = [fly(draw(s), gate(3), **bench) for s in range(n)]
    for k in ("t_safe", "t_exit", "t_pay", "bottom"):
        v = [r[k] for r in rs]
        print(f"  {k:7s} {min(v):6.1f} .. {max(v):6.1f}")
    tops = [best(draw(s), **bench) for s in range(n)]
    print(f"best payload time: min {min(tops):.1f} s, median {sorted(tops)[n//2]:.1f} s")
    for name, p in plans.items():
        rs = [fly(draw(s), p, **bench) for s in range(n)]
        lows = sorted(r["low"] for r in rs)
        sh = sorted(r["pay"] / t for r, t in zip(rs, tops))
        fl = sum(r["low"] < FLOOR for r in rs)
        fs = sum(x < SHARE for x in sh)
        print(f"{name:28s} SoC low: worst {lows[0]:5.1f} p1 {lows[n//100]:5.1f} fails {fl:5d} | "
              f"trips {sum(r['trips'] > 0 for r in rs):5d} | share: worst {sh[0]:4.2f} "
              f"median {sh[n//2]:4.2f} fails {fs:5d} | payload {min(r['pay'] for r in rs):5.1f}"
              f"..{max(r['pay'] for r in rs):5.1f} s")


if __name__ == "__main__":
    main()
