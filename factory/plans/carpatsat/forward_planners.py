"""Planners that project the charge at eclipse entry WITH the payload on: 200 draws, as cs15 did for the other family.
rep >= level + drain*tte, drain = loads with payload less the reported array power. Also the five personas' own formulas."""
import json, math, sys, multiprocessing as mp
sys.path.insert(0, "/home/ultra/Renode_Lab_DT-factory/factory/plans/carpatsat")
import budget
N = 200
bench = dict(nominal_after=budget.NOMINAL_AFTER_55_S, end=budget.END_S)
C = lambda a, b: int(a / b)                      # C's division truncates towards zero

def forward(pts, hyst=1.0):
    level = budget.FLOOR + budget.eclipse_need() + pts
    def make(arr):
        rate = (arr / 10 - 1.6 - 4.0) * budget.SPEED / 8.0 * 100
        return lambda rep, sun, tte, on: rep + rate * tte >= level + (0 if on else hyst)
    return make
def ana(arr):
    def f(rep, sun, tte, on):
        delta = C((arr - 16 - 40) * int(tte * 10) * 11, 1440)
        return int(rep * 2) + delta >= (160 if on else 162)
    return f
def andrei(arr):
    def f(rep, sun, tte, on):
        soc = int(rep * 2); proj = soc - C((40 + 16 - arr) * int(tte * 10) * 7639, 1000000)
        return (soc >= 123 and proj >= 123) if on else (soc >= 129 and proj >= 161)
    return f
def darius(arr):
    return lambda rep, sun, tte, on: rep + tte * (arr * .1 - 5.6) * .38194 - 14.4 >= (64 if on else 66)
def ioana(arr):
    return lambda rep, sun, tte, on: int(rep * 2) + C((arr - 56) * int(tte * 10) * 804, 100000) >= 161
def sofia(arr):
    ecl = 2.3 * 1.04 * 15 * .402046; target = 66 + ecl
    return lambda rep, sun, tte, on: rep + (arr * .1 - 5.6 * 1.04) * tte * .402046 >= target + (0 if on else .5)
rows = {"reference +20": lambda arr: budget.predictive(20)} | {f"forward +{p}": forward(p) for p in (0, 4, 8, 12, 16, 20, 24)}
rows |= {f.__name__: f for f in (ana, andrei, darius, ioana, sofia)}
draws = [budget.draw(s) for s in range(N)]
def one(s):
    d = draws[s]; top = budget.best(d, **bench); arr = round(d["p_sun"] * 10)
    return [(r["low"], r["pay"] / top, r["trips"]) for r in (budget.fly(d, m(arr), **bench) for m in rows.values())]
if __name__ == "__main__":
    with mp.Pool(2) as pool: res = pool.map(one, range(N), chunksize=5)
    for i, name in enumerate(rows):
        low = [(r[i][0], s) for s, r in enumerate(res)]; sh = [(r[i][1], s) for s, r in enumerate(res)]
        print(f"{name:14s} floor fails {sum(v < 44 for v, _ in low):3d} worst {min(low)[0]:.2f} (s{min(low)[1]})  "
              f"yield fails {sum(v < budget.SHARE for v, _ in sh):3d} worst {min(sh)[0]*100:.1f} % (s{min(sh)[1]})")
