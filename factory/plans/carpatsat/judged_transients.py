"""In how many draws does the bench see no transient it may judge (R14), per planner the statement promises?
A transient (two reports of 4.5 W, then 4.0 W for 1 s, at every switch-on) is judged when every report until 500 ms
after it lies `margin` points above the level at which the payload-off prediction without reserve switches off."""
import multiprocessing as mp
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import budget
from statement_reserves import BENCH, N, planner

ROWS = [(k, r, 1.0) for k, rs in (("payload off, careful", (8, 14, 20, 24)), ("payload running, careful", (4, 12, 18)),
                                  ("fixed", (2, 6, 10))) for r in rs]
WINDOWS = {"4.5 W": (0.1, 0.7), "4.0 W": (0.3, 1.8)}      # s after the switch-on: first report, last report + 0.5 s


def level(tte):
    gain = (4.2 - 1.6 * 1.04) * max(0, tte - 1.0) * budget.SPEED / 8.4 * 100
    return budget.FLOOR + budget.eclipse_need() - gain


def best_room(calls, a, b):
    """The most points any switch-on's window keeps above level(): what the margin may be at most."""
    top = -99.0
    for i, (tte, _, on) in enumerate(calls):
        if on and (i == 0 or not calls[i - 1][2] or calls[i - 1][0] < tte):
            window = [(t, rep) for t, rep, _ in calls[i:i + 40] if a - 1e-6 <= tte - t <= b + 1e-6]
            if window and tte - window[-1][0] >= b - 0.11 and tte >= b:
                top = max(top, min(rep - level(t) for t, rep in window))
    return top


def one(seed):
    d = budget.draw(seed)
    arr = round(d["p_sun"] * 10) / 10
    out = []
    for row in ROWS:
        f, calls = planner(*row, arr), []

        def seen(rep, sun, tte, on):
            want = f(rep, sun, tte, on)
            calls.append((tte, rep, want))
            return want
        budget.fly(d, seen, **BENCH)
        out.append([best_room(calls, *w) for w in WINDOWS.values()])
    return out


if __name__ == "__main__":
    with mp.Pool(2) as pool:
        res = pool.map(one, range(N), chunksize=5)
    print("| Planner | Reserve | " + " | ".join(f"{w}: not judged of {N} at margin 25 / least room" for w in WINDOWS) + " |")
    print("|---|---:|---:|---:|")
    for i, (kind, r, _) in enumerate(ROWS):
        cells = [f"{sum(x[i][j] < 25 for x in res)} / {min(x[i][j] for x in res):.1f}" for j in range(2)]
        print(f"| {kind} | {r} | " + " | ".join(cells) + " |")
