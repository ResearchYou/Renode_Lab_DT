"""The best payload time possible with one draw, for R12: `fly` and `best` of
factory/plans/carpatsat/budget.py, copied (tests/test_best.py compares them with the original).
The best of the fixed thresholds 56 to 89 % and the predictive rule without reserve, among those
that keep the floor, with no latch-up.
"""
from __future__ import annotations

from cs_plan import ADCS, BASE, DT, FLOOR, HEATER, PAYLOAD, SPEED, T_ECL, T_SUN


def fly(d: dict, planner) -> dict:
    """planner(reported SoC, sun, seconds to eclipse, payload on now) -> payload on."""
    soc, t, mode, pay, on_time = d["soc0"], 0.0, "NOMINAL0", False, 0.0
    low, trips = 100.0, 0
    end = d["t0"] + 2 * (T_SUN + T_ECL)
    while t < end:
        phase = (t - d["t0"]) % (T_SUN + T_ECL)
        sun = t >= d["t0"] and phase < T_SUN
        rep = round((soc + d["bias"]) * 2) / 2
        if mode != "SAFE" and rep < 40.0:
            trips += mode == "NOMINAL"
            mode = "SAFE"
        if mode == "SAFE" and rep >= 55.0:
            mode = "NOMINAL"
        pay = mode == "NOMINAL" and sun and planner(rep, sun, T_SUN - phase, pay)
        watts = BASE + (ADCS if mode != "SAFE" else 0) + (0 if sun else HEATER) \
            + (PAYLOAD if pay else 0)
        if pay:
            on_time += DT
        net = (d["p_sun"] if sun else 0.0) - watts * d["load"]
        soc = min(100.0, soc + net * DT * SPEED / d["cap"] * 100)
        if mode == "NOMINAL":
            low = min(low, soc)
        t += DT
    return {"low": low, "trips": trips, "pay": on_time}


def eclipse_need() -> float:
    return (BASE + ADCS + HEATER) * T_ECL * SPEED / 9.2 * 100


def predictive(margin: float):
    level = FLOOR + eclipse_need() + margin

    def f(rep, sun, tte, on):
        gain_after = (4.7 - (BASE + ADCS) * 1.04) * max(0, tte - 1.0) * SPEED / 10.0 * 100
        return rep + gain_after >= level + (0 if on else 1.0)
    return f


def best(d: dict) -> float:
    """Seconds of payload. `d`: the six values of the energy draw."""
    top = 0.0
    for lvl in range(56, 90):
        r = fly(d, lambda rep, sun, tte, on, level=lvl: rep >= (level - 1 if on else level))
        if r["low"] >= FLOOR and not r["trips"]:
            top = max(top, r["pay"])
    r = fly(d, predictive(0.0))
    if r["low"] >= FLOOR and not r["trips"]:
        top = max(top, r["pay"])
    return top
