#!/usr/bin/env python3
"""mt05 model studies: D2's four shapes and Q3's model part.

    mt05_study.py d2 [--jobs 4]
    mt05_study.py q3 [--jobs 4]

D2: for each shape of level 2's fixed raise (load 32; the two speeds named in
docs/mt05-prediction.md S1..S4), over seeds 1..300 with the five tick phases:
  - antiwindup_duty_only's least overshoot (%),
  - the reference's smallest margin over every check (and whether it passes every check),
  - how many seeds each accepted alternative fails.
Q3: commands_read_every_100ms at level 1 over seeds 1..300 and 50001..50200 with the five
phases: caught by `stop` on every one, or the seeds/phases that are not.
"""
import argparse
import multiprocessing
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import motor  # noqa: E402

SHAPES = (("S1", 32, 1700, 4400), ("S2", 32, 1700, 4600), ("S3", 32, 1400, 4200), ("S4", 32, 1400, 4600))


def shape_plan(seed, load, frm, to):
    m, ev, end = motor.draw(2, seed)
    ev = [list(e) for e in ev]
    sign = next(e[2] for e in ev if e[1] == "cmd" and e[2])
    sign = 1 if sign > 0 else -1
    # the fixed raise: a cmd at +-4200 after load 32; the cmd before it is +-1700
    i_hi = next(i for i, e in enumerate(ev) if e[1] == "cmd" and abs(e[2]) == 4200
                and any(x[1] == "load" and x[0] <= e[0] for x in ev) and
                next(x[2] for x in reversed(ev[:i]) if x[1] == "load") == 32)
    i_lo = max(i for i in range(i_hi) if ev[i][1] == "cmd" and ev[i][2])
    ev[i_hi][2] = sign * to
    ev[i_lo][2] = sign * frm
    # the load right before the raise is set to the shape's load
    for j in range(i_hi - 1, -1, -1):
        if ev[j][1] == "load":
            ev[j][2] = load
            break
    ev = [tuple(e) for e in ev]
    out = [f"# steadycut level 2 seed {seed}", f"step_us 20", f"log_us {motor.LOG_US}",
           "motor " + " ".join(f"{m[k]:.7g}" for k in motor.MOTOR_KEYS),
           f"rated_ma {int(motor.RATED_A * 1000)}", f"comp_ma {int(motor.COMP_A * 1000)}"]
    for t, kind, a, b in ev:
        extra = {"cmd": f" {a}", "load": f" {a}", "hall": f" {a} {b}", "dyno": f" {a}"}.get(kind, "")
        out.append(f"{t} {kind}{extra}")
    out.append(f"end_us {end}")
    return m, ev, end, out


def one_d2(job):
    shape, load, frm, to, what, name, seed, phase = job
    m, ev, end, plan = shape_plan(seed, load, frm, to)
    o = {"phase_us": phase}
    if what == "aw":
        o.update(motor.WRONG[name][1])
    elif what == "alt":
        o.update(motor.ALTERNATIVES[name][1])
    log = motor.simulate(2, seed, o, plan=(m, ev, end))
    res = motor.evaluate(log, plan, 2)
    checks = motor.CHECKS_2
    failed = [c for c in checks if not res[c][0]]
    vals = {c: res[c][1] for c in ("overshoot", "speed-band", "peak-current", "over-current-time",
                                   "stop", "commutation", "stall-trip", "hall-trip", "restart", "idle")}
    return shape, what, name, seed, phase, failed, vals


def d2(jobs):
    seeds = range(1, 301)
    alts = [n for n, (levels, o) in motor.ALTERNATIVES.items()
            if 2 in levels and n not in motor.ON_A_LIMIT]
    with multiprocessing.get_context("fork").Pool(jobs) as pool:
        for shape, load, frm, to in SHAPES:
            print(f"SHAPE {shape} load={load} from={frm} to={to} seeds=1..300 phases={list(motor.PHASES)}", flush=True)
            todo = [(shape, load, frm, to, "aw", "antiwindup_duty_only", s, p)
                    for s in seeds for p in motor.PHASES]
            rows = pool.map(one_d2, todo, chunksize=20)
            ov = [(v["overshoot"], s, p) for _, _, _, s, p, f, v in rows]
            least = min(ov)
            print(f"SHAPE {shape} antiwindup_duty_only least overshoot {least[0]} % at seed {least[1]} "
                  f"phase {least[2]}; caught {sum(bool(r[5]) for r in rows)}/{len(rows)}", flush=True)
            todo = [(shape, load, frm, to, "ref", "", s, p) for s in seeds for p in motor.PHASES]
            rows = pool.map(one_d2, todo, chunksize=20)
            fails = sum(bool(r[5]) for r in rows)
            worst = None
            for _, _, _, s, p, f, v in rows:
                for c, x in v.items():
                    if x is None:
                        continue
                    limit = motor.LIMITS.get(c, (motor.LOAD_LIMIT, "max"))[0] if c != "idle" else motor.LOAD_LIMIT
                    margin = 100.0 * (limit - x) / abs(limit)
                    if worst is None or margin < worst[0]:
                        worst = (margin, c, x, limit, s, p)
            print(f"SHAPE {shape} reference fails {fails}/{len(rows)}; smallest margin {worst[0]:.1f} % "
                  f"check {worst[1]} value {worst[2]} limit {worst[3]} seed {worst[4]} phase {worst[5]}", flush=True)
            for a in alts:
                todo = [(shape, load, frm, to, "alt", a, s, p) for s in seeds for p in motor.PHASES]
                rows = pool.map(one_d2, todo, chunksize=20)
                bad = [(s, p, tuple(f)) for _, _, _, s, p, f, v in rows if f]
                print(f"SHAPE {shape} alternative {a}: fails {len(bad)}/{len(rows)}"
                      + (f" first {bad[:5]}" if bad else ""), flush=True)


def one_q3(args):
    seed, phase = args
    o = dict(motor.WRONG["commands_read_every_100ms"][1])
    o["phase_us"] = phase
    log = motor.simulate(1, seed, o)
    res = motor.evaluate(log, motor.plan_text(1, seed), 1)
    failed = tuple(c for c in motor.CHECKS_1 if not res[c][0])
    return seed, phase, failed, res["stop"][1]


def q3(jobs):
    seeds = list(range(1, 301)) + list(range(50001, 50201))
    todo = [(s, p) for s in seeds for p in motor.PHASES]
    with multiprocessing.get_context("fork").Pool(jobs) as pool:
        rows = pool.map(one_q3, todo, chunksize=20)
    by_seed = {}
    for seed, phase, failed, stop in rows:
        by_seed.setdefault(seed, []).append((phase, failed, stop))
    no_stop = {s: v for s, v in by_seed.items() if any("stop" not in f for _, f, _ in v)}
    no_fail = {s: v for s, v in by_seed.items() if any(not f for _, f, _ in v)}
    print(f"Q3 level 1 commands_read_every_100ms seeds 1..300 and 50001..50200 x 5 phases: runs {len(rows)}")
    print(f"Q3 stop failed on {sum('stop' in f for _, _, f, _ in rows)}/{len(rows)} runs; "
          f"seeds with every phase stop failed: {len(by_seed) - len(no_stop)}/{len(by_seed)}")
    print(f"Q3 any check failed on {sum(bool(f) for _, _, f, _ in rows)}/{len(rows)} runs; "
          f"seeds failing on every phase: {len(by_seed) - len(no_fail)}/{len(by_seed)}")
    for s, v in sorted(no_stop.items()):
        print(f"Q3 STOP-NOT-FAILED seed {s}: " + " ".join(
            f"p{p:g}:stop={st} fails={','.join(f) or '-'}" for p, f, st in v))
    for s, v in sorted(no_fail.items()):
        print(f"Q3 PASSED seed {s}: " + " ".join(f"p{p:g}:{','.join(f) or '-'}" for p, f, st in v))
    firsts = {}
    for _, _, f, _ in rows:
        k = f[0] if f else "-"
        firsts[k] = firsts.get(k, 0) + 1
    print("Q3 first failed check counts: " + " ".join(f"{k}={v}" for k, v in sorted(firsts.items())))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("d2", "q3"))
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args(argv)
    if a.what == "d2":
        d2(a.jobs)
    else:
        q3(a.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main())