"""The statement's formula taken literally: needed = 60.4 + reserve, asked again with `h` points more to switch on.
Both ends of the range the statement promises for each kind of planner, 200 draws, 44.0 % floor and 30.0 % share."""
import multiprocessing as mp
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import budget

N = 200
BENCH = dict(nominal_after=budget.NOMINAL_AFTER_55_S, end=budget.END_S)
NEEDED = 60.4


def rate(watts, wh):
    return watts * budget.SPEED / wh * 100


def planner(kind, reserve, h, arr):
    """`arr`: the reported array power in W. `careful` predictions take every tolerance at its worst."""
    off = {"payload off, careful": rate(4.2 - 1.6 * 1.04, 8.4), "payload off, reported array": rate(arr - 1.6, 8.0),
           "payload running, careful": rate(4.2 - 5.6 * 1.04, 7.6), "payload running, reported array": rate(arr - 5.6, 8.0),
           "fixed": 0.0}[kind]
    return lambda rep, sun, tte, on: rep + off * tte >= NEEDED + reserve + (0 if on else h)


ROWS = [(kind, r, h) for kind, ends in (("payload off, careful", (8, 24)), ("payload off, reported array", (8, 24)),
                                        ("payload running, careful", (4, 18, 20)),
                                        ("payload running, reported array", (4, 18, 20)),
                                        ("fixed", (2, 10))) for r in ends for h in (0.5, 1.0, 2.0, 3.0)]


def one(seed):
    d = budget.draw(seed)
    top = budget.best(d, **BENCH)
    arr = round(d["p_sun"] * 10) / 10
    flown = (budget.fly(d, planner(*row, arr), **BENCH) for row in ROWS)
    return [(f["low"], f["pay"] / top * 100) for f in flown]


if __name__ == "__main__":
    with mp.Pool(2) as pool:
        res = pool.map(one, range(N), chunksize=5)
    print("| Planner | Reserve | Hysteresis | Below 44.0 % | Worst true charge | Below 30.0 % share | Worst share |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for i, (kind, r, h) in enumerate(ROWS):
        low, share = [x[i][0] for x in res], [x[i][1] for x in res]
        print(f"| {kind} | {r} | {h} | {sum(v < 44 for v in low)} | {min(low):.2f} | "
              f"{sum(v < budget.SHARE * 100 for v in share)} | {min(share):.1f} % |")
