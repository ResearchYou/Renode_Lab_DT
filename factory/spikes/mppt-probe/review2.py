"""The review's two tables of the second probe: every level's designs, and the sweep's settings.

python review2.py table LEVEL DRAWS BASE     worst, 5 %, median, best harvest of the evaluation of both panels
python review2.py grid DRAWS BASE            sweep step x settling time of two triggered trackers, worst/median
"""
import sys

import study2 as s


def table(level, draws, base):
    designs = s.designs()[level - 1]
    res = s.run_family(level, list(range(1, draws + 1)), base, designs)
    print(f"level {level}, {draws} draws from base {base}; harvest worst, 5 %, median, best for each REACT")
    print("%-14s" % "design", *["%-25s" % f"REACT {r} s" for r in s.REACTS])
    for name in designs:
        cells = []
        for k in range(len(s.REACTS)):
            v = sorted(min(x[name][0][k], x[name][1][k]) for x in res)
            cells.append("%.3f %.3f %.3f %.3f  " % (v[0], v[len(v) // 20], v[len(v) // 2], v[-1]))
        print("%-14s" % name, *cells, flush=True)


def grid(draws, base):
    b = dict(kind=s.K_REF, step=10, period_ms=30, settle_ms=15, avg_n=8)
    designs = {f"{nm}, sweep step {st / 10:g} %, settling {settle} ms":
               {**b, "sweep_mode": mode, "sweep_period_ms": 10000.0, "sweep_step": st, "sweep_settle_ms": settle, "sweep_avg": 2}
               for mode, nm in ((2, "at once"), (4, "when steady")) for st in (10, 20, 40, 80) for settle in (3, 5, 10, 20)}
    res = s.run_family(2, list(range(1, draws + 1)), base, designs)
    for name in designs:
        cells = []
        for k, r in enumerate(s.REACTS):
            v = sorted(min(x[name][0][k], x[name][1][k]) for x in res)
            cells.append("%s s %.3f/%.3f " % (r, v[0], v[len(v) // 2]))
        print("%-46s" % name, *cells, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "table":
        table(*(int(x) for x in sys.argv[2:5]))
    else:
        grid(*(int(x) for x in sys.argv[2:4]))
