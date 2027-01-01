#!/usr/bin/env python3
"""HelioCharge probe study: draws, ctypes bindings, tables (A1-A4)."""
import argparse, ctypes, json, math, os, random, statistics, subprocess, sys, time
from multiprocessing import get_context

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.expanduser("~/lab-runs/helio1")
LIB = os.path.join(os.environ.get("TMPDIR", "/tmp"), "libmppt_helio1.so")

MAXSKY, MAXMAST = 64, 8

class Draw(ctypes.Structure):
    _fields_ = [
        ("level", ctypes.c_int),
        ("voc", ctypes.c_double), ("q0", ctypes.c_double),
        ("nsky", ctypes.c_int),
        ("sky_t", ctypes.c_double * MAXSKY), ("sky_g", ctypes.c_double * MAXSKY),
        ("nmast", ctypes.c_int),
        ("mast_t0", ctypes.c_double * MAXMAST), ("mast_t1", ctypes.c_double * MAXMAST),
        ("mast_f", ctypes.c_double * MAXMAST),
        ("seed", ctypes.c_uint64),
        ("q_init", ctypes.c_double), ("has_q_init", ctypes.c_int),
        ("g_start", ctypes.c_double), ("has_g_start", ctypes.c_int),
    ]

class Cfg(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_int), ("step", ctypes.c_int),
        ("period_ms", ctypes.c_int), ("settle_ms", ctypes.c_int), ("avg_n", ctypes.c_int),
        ("sweep_mode", ctypes.c_int), ("sweep_period_ms", ctypes.c_double),
        ("sweep_step", ctypes.c_int), ("sweep_settle_ms", ctypes.c_int),
        ("sweep_avg", ctypes.c_int), ("battery_mode", ctypes.c_int),
        ("vstep_mv", ctypes.c_int), ("vref_frac", ctypes.c_double),
        ("nowrap", ctypes.c_int), ("exact", ctypes.c_int),
        ("noise_seed", ctypes.c_uint64),
    ]

class Result(ctypes.Structure):
    _fields_ = [
        ("lost", ctypes.c_double), ("e_track", ctypes.c_double),
        ("e_ideal", ctypes.c_double), ("counted_s", ctypes.c_double),
        ("e_track_all", ctypes.c_double), ("e_ideal_all", ctypes.c_double),
        ("counted_ticks", ctypes.c_int),
        ("max_vbat", ctypes.c_double), ("min_vbat", ctypes.c_double),
        ("max_ibat", ctypes.c_double),
        ("vb_at_5", ctypes.c_double), ("max_vbat_after5", ctypes.c_double),
        ("e_sweep", ctypes.c_double), ("ideal_sweep_s", ctypes.c_double),
        ("sweep_time", ctypes.c_double), ("sweeps", ctypes.c_int),
        ("final_q", ctypes.c_double), ("final_vb", ctypes.c_double),
        ("final_vp", ctypes.c_double), ("final_il", ctypes.c_double),
        ("final_duty", ctypes.c_int), ("last_best_duty", ctypes.c_int),
        ("steps", ctypes.c_long),
    ]

K_REF, K_INC, K_PNOV, K_FIXED, K_VOCFRAC, K_NOWRAP, K_SWEEP_START = range(7)

def build(extra=None):
    os.makedirs(os.environ.get("TMPDIR", "/tmp"), exist_ok=True)
    src = [os.path.join(HERE, "plant.c"), os.path.join(HERE, "trackers.c")]
    cmd = ["gcc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC",
           "-o", LIB] + src + ["-lm"]
    if extra: cmd = extra
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr); sys.exit(1)
    lib = ctypes.CDLL(LIB)
    lib.sim_run.argtypes = [ctypes.POINTER(Draw), ctypes.POINTER(Cfg), ctypes.POINTER(Result)]
    lib.sim_run.restype = None
    return lib

def make_sky(rng, level):
    n_edges = rng.randint(4, 8)
    ramps = [rng.uniform(0.3, 3.0) for _ in range(n_edges)]
    rem = 60.0 - sum(ramps)
    raw = [rng.uniform(0.0, 1.0) for _ in range(n_edges + 1)]
    gaps = [rem * x / sum(raw) for x in raw]
    ts = [0.0]; gs = [rng.uniform(0.15, 1.0)]
    t = gaps[0]
    for i in range(n_edges):
        ts.append(t); gs.append(gs[-1])
        t += ramps[i]
        ts.append(t)
        ng = rng.uniform(0.15, 1.0)
        for _ in range(20):
            if abs(ng - gs[-1]) >= 0.15: break
            ng = rng.uniform(0.15, 1.0)
        gs.append(ng)
        t += gaps[i + 1]
    # ensure last time <= 60
    ts.append(60.0); gs.append(gs[-1])
    mast = []
    if level == 2:
        nwin = rng.randint(2, 3)
        durs = [rng.uniform(8.0, 15.0) for _ in range(nwin)]
        remw = 60.0 - sum(durs)
        raw = [rng.uniform(0.0, 1.0) for _ in range(nwin + 1)]
        gaps = [remw * x / sum(raw) for x in raw]
        t = gaps[0]
        for i in range(nwin):
            mast.append((t, t + durs[i], rng.uniform(0.25, 0.45)))
            t += durs[i] + gaps[i + 1]
    return ts, gs, mast

def make_draw(level, idx, base, hard=False):
    rng = random.Random((base << 32) ^ (0xA5A5A5A5 if level == 2 else 0x5A5A5A5A) ^ idx)
    d = Draw()
    d.level = level
    d.voc = rng.uniform(12.2, 13.0)
    d.q0 = rng.uniform(60.0, 120.0)
    ts, gs, mast = make_sky(rng, level)
    if hard:
        # fixed hard part in every sky: 0.3 V for 1 s, 0.5 s ramp 0.3 -> 1.0, 1 s at 1.0, then sky resumes
        keep = [(t, g) for t, g in zip(ts, gs) if t < 9.5 or t > 13.0]
        pts = [(t, g) for t, g in keep if t < 9.5]
        pts += [(10.0, 0.3), (10.5, 0.3), (11.0, 1.0), (12.0, 1.0)]
        # connect the original sky at 13.0
        for t, g in keep:
            if t > 13.0:
                pts.append((t if t > 13.0 else 13.0, g))
                break
        pts = sorted(pts, key=lambda x: x[0])
        ts = [x[0] for x in pts]; gs = [x[1] for x in pts]
    d.nsky = len(ts)
    for i, (t, g) in enumerate(zip(ts, gs)):
        d.sky_t[i] = t; d.sky_g[i] = g
    d.nmast = len(mast)
    for i, (a, b, f) in enumerate(mast):
        d.mast_t0[i] = a; d.mast_t1[i] = b; d.mast_f[i] = f
    d.seed = (base << 40) ^ (idx * 1000003 + level * 7919 + 17)
    d.q_init = 0.0; d.has_q_init = 0; d.g_start = 0.0; d.has_g_start = 0
    return d

def cfg(kind=K_REF, step=10, period_ms=30, settle_ms=15, avg_n=8,
        sweep_mode=0, sweep_period_ms=10000.0, sweep_step=20,
        sweep_settle_ms=5, sweep_avg=2, battery_mode=0,
        vstep_mv=300, vref_frac=0.76, nowrap=0, exact=0, noise_seed=1):
    c = Cfg()
    c.kind = kind; c.step = step; c.period_ms = period_ms; c.settle_ms = settle_ms
    c.avg_n = avg_n; c.sweep_mode = sweep_mode; c.sweep_period_ms = sweep_period_ms
    c.sweep_step = sweep_step; c.sweep_settle_ms = sweep_settle_ms; c.sweep_avg = sweep_avg
    c.battery_mode = battery_mode; c.vstep_mv = vstep_mv; c.vref_frac = vref_frac
    c.nowrap = nowrap; c.exact = exact; c.noise_seed = noise_seed
    return c

def designs(fixed_duty=520):
    ref = dict(kind=K_REF, step=10, period_ms=30, settle_ms=15, avg_n=8)
    inc = dict(kind=K_INC, step=10, period_ms=30, settle_ms=15, avg_n=8)
    pnov = dict(kind=K_PNOV, period_ms=30, settle_ms=15, avg_n=8, vstep_mv=1000)
    l1 = {
        "ref": ref,
        "inc": inc,
        "pnov": pnov,
        "fixed": dict(kind=K_FIXED, step=fixed_duty),
        "vocfrac": dict(kind=K_VOCFRAC, vref_frac=0.76),
        "fastpo": dict(kind=K_REF, step=10, period_ms=1, settle_ms=0, avg_n=1),
        "noavg": dict(kind=K_REF, step=10, period_ms=30, settle_ms=15, avg_n=1),
        "bigstep": dict(kind=K_REF, step=100, period_ms=30, settle_ms=15, avg_n=8),
        "smallstep": dict(kind=K_REF, step=1, period_ms=30, settle_ms=15, avg_n=8),
        "nowrap": dict(kind=K_NOWRAP, step=10, period_ms=30, settle_ms=15, avg_n=8),
    }
    sw = dict(sweep_mode=1, sweep_period_ms=10000.0, sweep_step=20,
              sweep_settle_ms=5, sweep_avg=2)
    trig = dict(sweep_mode=2, sweep_step=20, sweep_settle_ms=5, sweep_avg=2)
    l2 = dict(l1)
    l2.update({
        "ref_sweep": {**ref, **sw},
        "inc_sweep": {**inc, **sw},
        "pnov_sweep": {**pnov, **sw},
        "ref_trig": {**ref, **trig},
        "inc_trig": {**inc, **trig},
        "pnov_trig": {**pnov, **trig},
        "sweep_start": {**ref, "sweep_mode": 3, "sweep_step": 20,
                        "sweep_settle_ms": 5, "sweep_avg": 2},
        "sweep_1s": {**ref, **sw, "sweep_period_ms": 1000.0},
    })
    return l1, l2

_LIB = None
def lib():
    global _LIB
    if _LIB is None: _LIB = build()
    return _LIB

def run_one(d, cfg_obj, noise=None):
    c = cfg_obj
    if noise is not None:
        c.noise_seed = noise
    r = Result()
    lib().sim_run(ctypes.byref(d), ctypes.byref(c), ctypes.byref(r))
    return r

def sky_at(d, t):
    n = d.nsky
    if t <= d.sky_t[0]: return d.sky_g[0]
    if t >= d.sky_t[n - 1]: return d.sky_g[n - 1]
    lo, hi = 0, n - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if d.sky_t[mid] <= t: lo = mid
        else: hi = mid
    t0, t1 = d.sky_t[lo], d.sky_t[hi]
    u = (t - t0) / (t1 - t0) if t1 > t0 else 0
    return d.sky_g[lo] + (d.sky_g[hi] - d.sky_g[lo]) * u

def check():
    """hand check: constant g, reference within 1% of true maximum from a fine sweep of the plant."""
    d = Draw(); d.level = 1
    d.voc = 12.6; d.q0 = 90.0; d.nsky = 2
    d.sky_t[0] = 0; d.sky_t[1] = 60.0; d.sky_g[0] = 0.8; d.sky_g[1] = 0.8
    d.nmast = 0; d.seed = 12345
    d.q_init = 0; d.has_q_init = 0
    # true maximum at constant g: max power / battery v; compare tracker harvested power
    # fine sweep of duty on the plant: use fixed duty designs at 200..900 step 1e-3
    best = -1; bestd = 0
    for du in range(200, 951, 5):
        c = cfg(kind=K_FIXED, step=du)
        r = run_one(d, c, 1)
        p = r.e_track_all / 60.0
        if p > best: best = p; bestd = du
    print(f"fine duty sweep best duty={bestd/1000:.3f} mean panel power={best:.3f} W")
    for name, kw in [("ref", dict(kind=K_REF, step=10, period_ms=30, settle_ms=15, avg_n=8)),
                     ("fixed", dict(kind=K_FIXED, step=480))]:
        rs = [run_one(d, cfg(noise_seed=n, **kw), n) for n in range(1, 6)]
        for r in rs:
            p = r.e_track_all / 60.0
            print(f"{name}: panel power={p:.3f} W ratio to best={p/best:.4f} lost_counted={r.lost:.4f} counted_s={r.counted_s:.2f} sweeps={r.sweeps}")
    # long constant g=0.5 (no battery cut test): check reference vs ideal
    d.sky_g[0] = d.sky_g[1] = 0.5
    best = -1
    for du in range(300, 951, 5):
        r = run_one(d, cfg(kind=K_FIXED, step=du), 1)
        p = r.e_track_all / 60.0
        if p > best: best = p
    r = run_one(d, cfg(noise_seed=7, kind=K_REF, step=10, period_ms=30, settle_ms=15, avg_n=8), 7)
    print(f"g=0.5 best fixed power={best:.3f} W ref={r.e_track_all/60.0:.3f} W ratio={r.e_track_all/60.0/best:.4f} lost={r.lost:.4f}")


def run_a3():
    l1, _ = designs()
    d = Draw(); d.level = 1; d.voc = 12.9; d.q0 = 90.0; d.nsky = 4
    d.sky_t[0] = 0; d.sky_t[1] = 5.0; d.sky_t[2] = 5.3; d.sky_t[3] = 60.0
    d.sky_g[0] = d.sky_g[1] = 0.2; d.sky_g[2] = d.sky_g[3] = 1.0
    d.nmast = 0; d.seed = 777; d.q_init = 87.5; d.has_q_init = 1
    out = {}
    for mode, name in ((1, "reference_cv_cc"), (2, "naive_stop_at_14.4"), (0, "unconstrained")):
        peaks = []; v5 = []; ibs = []
        for n in range(1, 101):
            c = cfg(noise_seed=n, **{**l1["ref"], "battery_mode": mode})
            r = Result(); lib().sim_run(ctypes.byref(d), ctypes.byref(c), ctypes.byref(r))
            peaks.append(r.max_vbat); v5.append(r.vb_at_5); ibs.append(r.max_ibat)
        out[name] = {"v_at_5_median": statistics.median(v5), "peak_max": max(peaks),
                     "peak_median": statistics.median(peaks), "max_ibat_max": max(ibs)}
    # current limit at full sun, empty battery (g = 1)
    d2 = Draw(); d2.level = 1; d2.voc = 12.6; d2.q0 = 90.0; d2.nsky = 2
    d2.sky_t[0] = 0; d2.sky_t[1] = 60.0; d2.sky_g[0] = d2.sky_g[1] = 1.0
    d2.nmast = 0; d2.seed = 778; d2.q_init = 0.0; d2.has_q_init = 1
    for mode, name in ((0, "unconstrained"), (1, "reference_cv_cc"), (2, "naive_stop_at_14.4")):
        ibs = []
        for n in range(1, 21):
            c = cfg(noise_seed=n, **{**l1["ref"], "battery_mode": mode})
            r = Result(); lib().sim_run(ctypes.byref(d2), ctypes.byref(c), ctypes.byref(r))
            ibs.append(r.max_ibat)
        out["fullsun_" + name] = {"max_ibat_max": max(ibs)}
    print(json.dumps(out, indent=1))
    return out

def run_a4(draws=100, workers=2, outpath=""):
    steps = [2, 5, 10, 20]
    periods = [5, 10, 20, 50, 100, 200]
    avgs = [1, 2, 4, 8, 16, 32]
    cfgs = {}
    for st in steps:
        for per in periods:
            for av in avgs:
                if av > per:
                    continue
                setl = min(15, max(0, per - av))
                cfgs[f"s{st}_p{per}_a{av}"] = dict(kind=K_REF, step=st, period_ms=per,
                                                   settle_ms=setl, avg_n=av)
    t = time.time()
    res = run_family(1, list(range(1, draws + 1)), 1, cfgs, workers=workers)
    print(f"A4 {len(cfgs)} settings x {draws} draws time {time.time()-t:.1f}s")
    tab = {}
    for name in cfgs:
        v = sorted(x[name] for x in res)
        tab[name] = {"median": statistics.median(v), "worst": v[-1], "best": v[0],
                     "mean": statistics.mean(v)}
    for L in (0.08, 0.10, 0.12):
        nmed = sum(1 for v in tab.values() if v["median"] <= L)
        nworst = sum(1 for v in tab.values() if v["worst"] <= L)
        print(f"limit {L:.2f}: settings with median<=limit {nmed}/{len(cfgs)} ({nmed/len(cfgs):.2f}), worst<=limit {nworst}/{len(cfgs)} ({nworst/len(cfgs):.2f})")
    for L in (0.10,):
        print("passing median<=0.10 by step/period/average:")
        for st in steps:
            for per in periods:
                cells = []
                for av in avgs:
                    k = f"s{st}_p{per}_a{av}"
                    if k in tab:
                        cells.append(f"a{av}:{tab[k]['median']:.3f}")
                if cells:
                    print(f" step {st/10:.1f}% period {per:3d}ms " + " ".join(cells))
    if outpath:
        with open(outpath, "w") as f:
            json.dump({"draws": draws, "limit_pass_summary": "median/worst",
                       "table": tab}, f, indent=1)
        with open(outpath.replace(".json", ".csv"), "w") as f:
            f.write("step_pct,period_ms,avg,settle_ms,median,worst,best,mean\n")
            for k, v in tab.items():
                parts = k.split("_")
                st = int(parts[0][1:]); per = int(parts[1][1:]); av = int(parts[2][1:])
                setl = min(15, max(0, per - av))
                f.write(f"{st/10:.1f},{per},{av},{setl},{v['median']:.6f},{v['worst']:.6f},{v['best']:.6f},{v['mean']:.6f}\n")
    return tab

def b3plans():
    l1, _ = designs()
    pdir = os.path.join(HERE, "part_b", "plans")
    os.makedirs(pdir, exist_ok=True)
    lib()
    out = {}
    for idx in (1, 2, 3):
        d = make_draw(1, idx, 1)
        ns = 0x5EED0000 + idx
        path = os.path.join(pdir, f"d{idx}.plan")
        with open(path, "w") as f:
            f.write(f"level {d.level}\nvoc {d.voc:.15g}\nq0 {d.q0:.15g}\nseed {d.seed}\nnoise_seed {ns}\nend_us 60000000\n")
            for j in range(d.nsky):
                f.write(f"sky {d.sky_t[j]:.15g} {d.sky_g[j]:.15g}\n")
            for j in range(d.nmast):
                f.write(f"mast {d.mast_t0[j]:.15g} {d.mast_t1[j]:.15g} {d.mast_f[j]:.15g}\n")
        c = cfg(noise_seed=ns, **l1["ref"])
        r = Result(); lib().sim_run(ctypes.byref(d), ctypes.byref(c), ctypes.byref(r))
        out[idx] = {"lost": r.lost, "e_track": r.e_track, "e_ideal": r.e_ideal,
                    "counted_s": r.counted_s, "noise_seed": ns}
        print(f"plan d{idx}: native ref lost={r.lost:.6f} e_track={r.e_track:.2f} e_ideal={r.e_ideal:.2f} counted_s={r.counted_s:.2f}")
    with open(os.path.join(RUNS, "B3_native.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out

def _work_t(idx):
    base = _W["base"]; level = _W["level"]
    d = make_draw(level, idx, base, hard=_W["hard"])
    out = {}
    for j, (name, kw) in enumerate(_W["cfgs"]):
        c = cfg(noise_seed=(d.seed ^ (0x9E3779B97F4A7C15 * (j + 1))) & 0xFFFFFFFFFFFFFFFF, **kw)
        r = Result(); lib().sim_run(ctypes.byref(d), ctypes.byref(c), ctypes.byref(r))
        out[name] = (r.lost, r.sweeps, r.sweep_time, r.ideal_sweep_s - r.e_sweep, r.e_ideal)
    return out

def run_t_sweep(draws=200, workers=2, outpath=""):
    l1, l2 = designs()
    Ts = [0.5, 1, 2, 3, 5, 8, 10, 15, 20, 30, 45, 60]
    cfgs = {}
    for T in Ts:
        cfgs[f"T{T}"] = {**l1["ref"], "sweep_mode": 1, "sweep_period_ms": T * 1000.0,
                         "sweep_step": 20, "sweep_settle_ms": 5, "sweep_avg": 2}
    with get_context("fork").Pool(workers, initializer=_init_worker,
                                 initargs=(list(cfgs.items()), 2, 1, False)) as pool:
        res = pool.map(_work_t, list(range(1, draws + 1)))
    out = {}
    for name in cfgs:
        lost = sorted(x[name][0] for x in res)
        sw = sum(x[name][1] for x in res)
        st = sum(x[name][2] for x in res)
        se = sum(x[name][3] for x in res)
        ei = sum(x[name][4] for x in res)
        med = statistics.median(lost)
        out[name] = {"median": med, "worst": lost[-1], "best": lost[0],
                     "sweeps_per_run": sw / draws, "sweep_time_s": st / draws,
                     "sweep_loss_fraction": se / ei if ei else 0.0,
                     "cost_per_sweep_frac_of_run": (se / ei) / (sw / draws) if sw else 0.0}
        print(f"{name:5s} med={med:.4f} worst={lost[-1]:.4f} sweeps={sw/draws:.1f} sw_time={st/draws:.2f}s sweep_loss={se/ei:.3f} per_sweep={((se/ei)/(sw/draws)*100 if sw else 0):.2f}%")
    if outpath:
        with open(outpath, "w") as f: json.dump({"draws": draws, "base": 1, "T": out}, f, indent=1)
    return out

_W = {}
def _init_worker(cfgs, level, base, hard):
    _W["cfgs"] = cfgs
    _W["level"] = level
    _W["base"] = base
    _W["hard"] = hard
    lib()

def _work_idx(idx):
    base = _W["base"]; level = _W["level"]
    d = make_draw(level, idx, base, hard=_W["hard"])
    out = {}
    for j, (name, kw) in enumerate(_W["cfgs"]):
        c = cfg(noise_seed=(d.seed ^ (0x9E3779B97F4A7C15 * (j + 1))) & 0xFFFFFFFFFFFFFFFF, **kw)
        r = Result()
        lib().sim_run(ctypes.byref(d), ctypes.byref(c), ctypes.byref(r))
        out[name] = r.lost
    return out

def run_family(level, idxs, base, cfgs, hard=False, workers=2):
    with get_context("fork").Pool(workers, initializer=_init_worker,
              initargs=(list(cfgs.items()), level, base, hard)) as pool:
        return pool.map(_work_idx, idxs)

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="HelioCharge mppt-probe study")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("check")
    sub.add_parser("build")
    st = sub.add_parser("study")
    st.add_argument("--level", type=int, default=1)
    st.add_argument("--draws", type=int, default=1000)
    st.add_argument("--hard", action="store_true")
    st.add_argument("--workers", type=int, default=2)
    st.add_argument("--out", default="")
    sub.add_parser("a3")
    sub.add_parser("b3plans")
    a2t = sub.add_parser("a2t")
    a2t.add_argument("--draws", type=int, default=200)
    a2t.add_argument("--workers", type=int, default=2)
    a2t.add_argument("--out", default="")
    a4 = sub.add_parser("a4")
    a4.add_argument("--draws", type=int, default=100)
    a4.add_argument("--workers", type=int, default=2)
    a4.add_argument("--out", default="")
    p1 = sub.add_parser("family")
    p1.add_argument("--level", type=int, default=1)
    p1.add_argument("--draws", type=int, default=100)
    p1.add_argument("--base", type=int, default=1)
    p1.add_argument("--hard", action="store_true")
    p1.add_argument("--designs", default="")
    p1.add_argument("--workers", type=int, default=2)
    p1.add_argument("--out", default="")
    a = ap.parse_args()
    if a.cmd == "build":
        build(); print("built", LIB)
    elif a.cmd == "check":
        check()
    elif a.cmd == "a3":
        run_a3()
    elif a.cmd == "b3plans":
        b3plans()
    elif a.cmd == "a2t":
        run_t_sweep(draws=a.draws, workers=a.workers, outpath=a.out)
    elif a.cmd == "a4":
        run_a4(draws=a.draws, workers=a.workers, outpath=a.out)
    elif a.cmd == "study":
        l1, l2 = designs()
        dd = l2 if a.level == 2 else l1
        allres = {}
        for base in (1, 2):
            t = time.time()
            res = run_family(a.level, list(range(1, a.draws + 1)), base, dd,
                             hard=getattr(a, "hard", False), workers=a.workers)
            allres[base] = res
            print(f"level {a.level} base {base} draws {a.draws} time {time.time()-t:.1f}s")
        out = {"level": a.level, "draws": a.draws, "hard": a.hard}
        tab = {}
        print("| design | base1 median | base1 worst | base1 best | base2 median | base2 worst | base2 best |")
        for name in dd:
            row = {}
            cells = [name]
            for base in (1, 2):
                v = sorted(x[name] for x in allres[base])
                med = statistics.median(v)
                row[base] = {"median": med, "worst": v[-1], "best": v[0],
                             "p05": v[max(0, int(0.05*len(v))-1)],
                             "p95": v[min(len(v)-1, int(0.95*len(v)))],
                             "mean": statistics.mean(v), "n": len(v)}
                cells += [f"{med:.4f}", f"{v[-1]:.4f}", f"{v[0]:.4f}"]
            print("| " + " | ".join(cells) + " |")
            tab[name] = row
        out["table"] = tab
        if a.out:
            with open(a.out, "w") as f: json.dump(out, f)
    elif a.cmd == "family":
        l1, l2 = designs()
        dd = l2 if a.level == 2 else l1
        if a.designs:
            names = a.designs.split(",")
        else:
            names = list(dd.keys())
        cfgs = {k: dd[k] for k in names}
        t = time.time()
        res = run_family(a.level, list(range(1, a.draws + 1)), a.base, cfgs,
                         hard=a.hard, workers=a.workers)
        print(f"level {a.level} base {a.base} hard={a.hard} draws={a.draws} time={time.time()-t:.1f}s")
        for name in names:
            v = sorted(x[name] for x in res)
            med = statistics.median(v)
            print(f" {name:12s} median={med:.4f} best={v[0]:.4f} worst={v[-1]:.4f}")
        if a.out:
            with open(a.out, "w") as f:
                json.dump({"level": a.level, "base": a.base, "hard": a.hard,
                           "draws": a.draws, "results": res}, f)
    else:
        ap.print_help()
