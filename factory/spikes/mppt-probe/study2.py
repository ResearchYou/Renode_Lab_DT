#!/usr/bin/env python3
"""HelioCharge second probe study: two panels, window harvest, REACT."""
import argparse, ctypes, json, math, os, random, statistics, subprocess, sys, time
from multiprocessing import get_context

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.expanduser("~/lab-runs/helio2")
LIB = os.path.join(os.environ.get("TMPDIR", "/tmp"), "libmppt_helio2.so")

MAXSKY, MAXMAST, MAXEDGE = 64, 8, 16
NREACT = 4
REACTS = [0.5, 1.0, 2.0, 3.0]

class Draw(ctypes.Structure):
    _fields_ = [
        ("level", ctypes.c_int), ("nstr", ctypes.c_int),
        ("voc", ctypes.c_double), ("q0", ctypes.c_double),
        ("nsky", ctypes.c_int),
        ("sky_t", ctypes.c_double * MAXSKY), ("sky_g", ctypes.c_double * MAXSKY),
        ("nmast", ctypes.c_int),
        ("mast_t0", ctypes.c_double * MAXMAST), ("mast_t1", ctypes.c_double * MAXMAST),
        ("mast_f", ctypes.c_double * MAXMAST),
        ("nedge", ctypes.c_int),
        ("edge_t0", ctypes.c_double * MAXEDGE), ("edge_t1", ctypes.c_double * MAXEDGE),
        ("seed", ctypes.c_uint64),
        ("q_init", ctypes.c_double), ("has_q_init", ctypes.c_int),
    ]

class Cfg(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_int), ("step", ctypes.c_int),
        ("period_ms", ctypes.c_int), ("settle_ms", ctypes.c_int), ("avg_n", ctypes.c_int),
        ("sweep_mode", ctypes.c_int), ("sweep_period_ms", ctypes.c_double),
        ("sweep_step", ctypes.c_int), ("sweep_settle_ms", ctypes.c_int),
        ("sweep_avg", ctypes.c_int), ("sweep_lo", ctypes.c_int),
        ("sweep_endlast", ctypes.c_int), ("battery_mode", ctypes.c_int),
        ("vstep_mv", ctypes.c_int), ("vref_frac", ctypes.c_double),
        ("nowrap", ctypes.c_int), ("exact", ctypes.c_int),
        ("react_s", ctypes.c_double), ("noise_seed", ctypes.c_uint64),
    ]

class Result(ctypes.Structure):
    _fields_ = [
        ("lost", ctypes.c_double),
        ("harvest", ctypes.c_double * NREACT),
        ("worst_win", ctypes.c_int * NREACT), ("nwin", ctypes.c_int),
        ("worst_t0", ctypes.c_double * NREACT), ("worst_t1", ctypes.c_double * NREACT),
        ("worst_light", ctypes.c_double * NREACT), ("worst_possible_W", ctypes.c_double * NREACT),
        ("worst_duty_start", ctypes.c_int * NREACT), ("worst_duty_end", ctypes.c_int * NREACT),
        ("worst_duty_mean", ctypes.c_double * NREACT),
        ("worst_track_J", ctypes.c_double * NREACT), ("worst_ideal_J", ctypes.c_double * NREACT),
        ("e_track_all", ctypes.c_double), ("e_ideal_all", ctypes.c_double),
        ("e_sweep", ctypes.c_double), ("ideal_sweep_s", ctypes.c_double),
        ("sweep_time", ctypes.c_double), ("max_vbat", ctypes.c_double),
        ("min_vbat", ctypes.c_double), ("max_ibat", ctypes.c_double),
        ("sweeps", ctypes.c_int),
        ("final_q", ctypes.c_double), ("final_vb", ctypes.c_double),
        ("final_vp", ctypes.c_double), ("final_il", ctypes.c_double),
        ("final_duty", ctypes.c_int), ("last_best_duty", ctypes.c_int),
        ("steps", ctypes.c_long),
    ]

K_REF, K_INC, K_PNOV, K_FIXED, K_VOCFRAC, K_NOWRAP, K_VOCFRAC5 = range(7)

def build(force=False):
    os.makedirs(os.environ.get("TMPDIR", "/tmp"), exist_ok=True)
    src = [os.path.join(HERE, "plant2.c"), os.path.join(HERE, "trackers2.c")]
    cmd = ["gcc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC",
           "-o", LIB] + src + ["-lm"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr); sys.exit(1)
    return load()

def load():
    lib = ctypes.CDLL(LIB)
    lib.sim_run.argtypes = [ctypes.POINTER(Draw), ctypes.POINTER(Cfg), ctypes.POINTER(Result)]
    lib.sim_run.restype = None
    lib.panel_pmax.argtypes = [ctypes.c_double, ctypes.c_double, ctypes.c_int]
    lib.panel_pmax.restype = ctypes.c_double
    lib.panel_voc.argtypes = [ctypes.c_double, ctypes.c_double, ctypes.c_int]
    lib.panel_voc.restype = ctypes.c_double
    lib.panel_current_exact.argtypes = [ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_int]
    lib.panel_current_exact.restype = ctypes.c_double
    lib.init_tables()
    return lib

_LIB = None
def lib():
    global _LIB
    if _LIB is None: _LIB = load()
    return _LIB

def pmax_c(g, f, nstr):
    return lib().panel_pmax(g, f, nstr)

def make_sky(rng, level, nstr, stats=None):
    if stats is None: stats = {}
    HIGH = (0.85, 1.0); LOW = (0.25, 0.45)
    if level == 1:
        while True:
            ne = rng.randint(3, 4)
            ramps = [rng.uniform(0.3, 1.5) for _ in range(ne)]
            starts = [rng.uniform(4.5, 6.5)]
            for _ in range(ne - 1):
                starts.append(starts[-1] + rng.uniform(5.0, 5.8))
            if starts[-1] + ramps[-1] <= 26.5:
                break
        high0 = rng.random() < 0.5
        gvals = []
        for i in range(ne + 1):
            hi = (i % 2 == 0) == high0
            lo, hi_ = HIGH if hi else LOW
            gvals.append(rng.uniform(lo, hi_))
        ts = [0.0]; gs = [gvals[0]]
        edges = []
        for i in range(ne):
            ts.append(starts[i]); gs.append(gvals[i])
            ts.append(starts[i] + ramps[i]); gs.append(gvals[i + 1])
            edges.append((starts[i], starts[i] + ramps[i]))
        if ts[-1] < 30.0:
            ts.append(30.0); gs.append(gvals[-1])
        return ts, gs, edges, []
    # level 2
    stats.setdefault("sky_reject", 0)
    stats.setdefault("shadow_reject", 0)
    stats.setdefault("shadow_tries", 0)
    stats.setdefault("draw_attempts", 0)
    for _attempt in range(5000):
        stats["draw_attempts"] += 1
        ne = 3 if rng.random() < 0.65 else 4
        ramps = [rng.uniform(0.3, 1.5) for _ in range(ne)]
        flat_total = 30.0 - sum(ramps)
        high0 = (ne == 4) and (rng.random() < 0.5)
        # segment i is high when (i even) == high0
        high_idx = [i for i in range(ne + 1) if ((i % 2 == 0) == high0)]
        hosts = [i for i in high_idx if i != 0][:2]
        if len(hosts) < 2: continue
        durs = [rng.uniform(4.5, 6.0) for _ in range(2)]
        margins = []
        for _ in range(2):
            margins.append([rng.uniform(2.5, 3.0), rng.uniform(1.0, 1.6)])
        minflat = [0.5] * (ne + 1)
        minflat[0] = 2.5
        minflat[ne] = 2.5
        for j in range(1, ne):
            minflat[j] = max(0.5, 5.0 - ramps[j - 1])
        for k, j in enumerate(hosts):
            minflat[j] = max(minflat[j], durs[k] + margins[k][0] + margins[k][1])
        mt = sum(minflat)
        if mt > flat_total - 0.05:
            stats["sky_reject"] += 1
            continue
        extra = flat_total - mt
        # keep host flat lengths at their margins; put the slack on other flats
        w = [0.0 if i in hosts else rng.uniform(0.3, 1.0) for i in range(ne + 1)]
        sw = sum(w)
        if sw <= 0: sw = 1.0
        flats = [minflat[i] + (extra * w[i] / sw if i not in hosts else 0.0) for i in range(ne + 1)]
        gvals = []
        for i in range(ne + 1):
            hi = ((i % 2 == 0) == high0)
            lo, hi_ = HIGH if hi else LOW
            gvals.append(rng.uniform(lo, hi_))
        # timeline
        starts = []; ramps_start = []
        t = flats[0]
        flat_start = [0.0] * (ne + 1)
        for i in range(ne):
            starts.append(t); ramps_start.append(t + ramps[i])
            flat_start[i + 1] = t + ramps[i]
            t = t + ramps[i] + flats[i + 1]
        # shadows
        mast = []
        ok = True
        for k, j in enumerate(hosts):
            d = durs[k]; L = flats[j]
            m1, m2 = margins[k]
            if abs(L - (d + m1 + m2)) > 1e-6: ok = False; break
            a = flat_start[j] + m1; b = a + d
            g = gvals[j]
            pf = pmax_c(g, 1.0, nstr)
            f_ok = None
            for _try in range(100):
                stats["shadow_tries"] += 1
                f = rng.uniform(0.25, 0.45)
                ps = pmax_c(g, f, nstr)
                if (pf - ps) / pf >= 0.20:
                    f_ok = f; break
                stats["shadow_reject"] += 1
            if f_ok is None: ok = False; break
            mast.append((a, b, f_ok))
        if not ok:
            stats["sky_reject"] += 1
            continue
        ts = [0.0]; gs = [gvals[0]]
        edges = []
        for i in range(ne):
            ts.append(starts[i]); gs.append(gvals[i])
            ts.append(ramps_start[i]); gs.append(gvals[i + 1])
            edges.append((starts[i], ramps_start[i]))
        if ts[-1] < 30.0:
            ts.append(30.0); gs.append(gvals[-1])
        return ts, gs, edges, mast
    raise RuntimeError("make_sky level2 failed")

def make_draw(level, idx, base, nstr, stats=None):
    rng = random.Random(((base * 1000003 + idx) * 2654435761 + level * 97 + nstr * 7919) & 0xFFFFFFFFFFFFFFFF)
    d = Draw()
    d.level = level
    d.nstr = nstr
    d.voc = rng.uniform(12.2, 12.8)
    d.q0 = rng.uniform(60.0, 120.0)
    ts, gs, edges, mast = make_sky(rng, level, nstr, stats)
    d.nsky = len(ts)
    for i, (t, g) in enumerate(zip(ts, gs)):
        d.sky_t[i] = t; d.sky_g[i] = g
    d.nmast = len(mast)
    for i, (a, b, f) in enumerate(mast):
        d.mast_t0[i] = a; d.mast_t1[i] = b; d.mast_f[i] = f
    d.nedge = len(edges)
    for i, (a, b) in enumerate(edges):
        d.edge_t0[i] = a; d.edge_t1[i] = b
    d.seed = ((base & 0xFFFF) << 40) ^ (idx * 1000003 + level * 7919 + nstr * 104729 + 17)
    d.q_init = 0.0; d.has_q_init = 0
    return d

def cfg(kind=K_REF, step=10, period_ms=30, settle_ms=15, avg_n=8,
        sweep_mode=0, sweep_period_ms=10000.0, sweep_step=20,
        sweep_settle_ms=5, sweep_avg=2, sweep_lo=0, sweep_endlast=0,
        battery_mode=0, vstep_mv=1000, vref_frac=0.76, nowrap=0, exact=0,
        noise_seed=1, react_s=1.0):
    c = Cfg()
    c.kind = kind; c.step = step; c.period_ms = period_ms; c.settle_ms = settle_ms
    c.avg_n = avg_n; c.sweep_mode = sweep_mode; c.sweep_period_ms = sweep_period_ms
    c.sweep_step = sweep_step; c.sweep_settle_ms = sweep_settle_ms; c.sweep_avg = sweep_avg
    c.sweep_lo = sweep_lo; c.sweep_endlast = sweep_endlast
    c.battery_mode = battery_mode; c.vstep_mv = vstep_mv; c.vref_frac = vref_frac
    c.nowrap = nowrap; c.exact = exact; c.react_s = react_s; c.noise_seed = noise_seed
    return c

def setting(step_pct, period, avg):
    st = int(round(step_pct * 10))
    settle = max(0, min(15, period - avg))
    return dict(step=st, period_ms=period, settle_ms=settle, avg_n=avg)

FIXED_DUTY = 455

def designs(fixed_duty=None, coarse_step=None):
    if fixed_duty is None: fixed_duty = FIXED_DUTY
    fast = setting(1.0, 10, 2)
    slow = setting(0.5, 200, 32)
    base = dict(step=10, period_ms=30, settle_ms=15, avg_n=8)
    def mk(kind, **kw):
        return dict(kind=kind, **kw)
    l1 = {
        "ref_fast": mk(K_REF, **fast),
        "ref_slow": mk(K_REF, **slow),
        "inc_fast": mk(K_INC, **fast),
        "inc_slow": mk(K_INC, **slow),
        "pnov_fast": mk(K_PNOV, period_ms=10, settle_ms=8, avg_n=2, vstep_mv=1000),
        "pnov_slow": mk(K_PNOV, period_ms=200, settle_ms=15, avg_n=32, vstep_mv=500),
        "fixed": mk(K_FIXED, step=fixed_duty),
        "vocfrac": mk(K_VOCFRAC, vref_frac=0.76),
        "vocfrac5": mk(K_VOCFRAC5, vref_frac=0.76),
        "fastpo": mk(K_REF, step=10, period_ms=1, settle_ms=0, avg_n=1),
        "bigstep": mk(K_REF, **{**base, "step": 100}),
        "smallstep": mk(K_REF, **{**base, "step": 1}),
        "noavg": mk(K_REF, **{**base, "avg_n": 1}),
        "nowrap": mk(K_NOWRAP, **base),
    }
    sw = dict(sweep_step=20, sweep_settle_ms=5, sweep_avg=2)
    l2 = {}
    for nm, kn in (("ref", K_REF), ("inc", K_INC), ("pnov", K_PNOV)):
        b = mk(kn, **base) if kn != K_PNOV else mk(K_PNOV, **base)
        for T in (2, 4):
            l2[f"{nm}_T{T}"] = {**b, "sweep_mode": 1, "sweep_period_ms": T * 1000.0, **sw}
        l2[f"{nm}_steady"] = {**b, "sweep_mode": 4, "sweep_period_ms": 10000.0, **sw}
        l2[f"{nm}_steady24"] = {**b, "sweep_mode": 4, "sweep_period_ms": 10000.0, **{**sw, "sweep_step": 40}}
        l2[f"{nm}_T2c"] = {**b, "sweep_mode": 1, "sweep_period_ms": 2000.0, **{**sw, "sweep_step": 80}}
        l2[f"{nm}_T1c"] = {**b, "sweep_mode": 1, "sweep_period_ms": 1000.0, **{**sw, "sweep_step": 80}}
        l2[f"{nm}_trig"] = {**b, "sweep_mode": 2, "sweep_period_ms": 10000.0, **sw}
    l2.update({
        "no_sweep": mk(K_REF, **base),
        "sweep_start": {**mk(K_REF, **base), "sweep_mode": 3, **sw},
        "sweep_0p5": {**mk(K_REF, **base), "sweep_mode": 1, "sweep_period_ms": 500.0, **sw},
        "sweep_endlast": {**mk(K_REF, **base), "sweep_mode": 1, "sweep_period_ms": 4000.0,
                          "sweep_endlast": 1, **sw},
        "sweep_upper": {**mk(K_REF, **base), "sweep_mode": 1, "sweep_period_ms": 4000.0,
                        "sweep_lo": 500, **sw},
    })
    return l1, l2

def run_one(d, c):
    r = Result()
    lib().sim_run(ctypes.byref(d), ctypes.byref(c), ctypes.byref(r))
    return r

_W = {}
def _init_worker(cfgs, level, base):
    _W["cfgs"] = cfgs; _W["level"] = level; _W["base"] = base
    lib()

def _work_idx(idx):
    level = _W["level"]; base = _W["base"]
    dS = make_draw(level, idx, base, 3)
    dL = make_draw(level, idx, base, 4)
    out = {}
    for j, (name, kw) in enumerate(_W["cfgs"]):
        nsS = (dS.seed ^ (0x9E3779B97F4A7C15 * (j + 1))) & 0xFFFFFFFFFFFFFFFF
        nsL = (dL.seed ^ (0x9E3779B97F4A7C15 * (j + 1))) & 0xFFFFFFFFFFFFFFFF
        cS = cfg(noise_seed=nsS, **kw)
        rS = Result(); lib().sim_run(ctypes.byref(dS), ctypes.byref(cS), ctypes.byref(rS))
        cL = cfg(noise_seed=nsL, **kw)
        rL = Result(); lib().sim_run(ctypes.byref(dL), ctypes.byref(cL), ctypes.byref(rL))
        out[name] = ([rS.harvest[k] for k in range(NREACT)],
                     [rL.harvest[k] for k in range(NREACT)])
    return out

def run_family(level, idxs, base, cfgs, workers=2):
    with get_context("fork").Pool(workers, initializer=_init_worker,
              initargs=(list(cfgs.items()), level, base)) as pool:
        return pool.map(_work_idx, idxs)

def check():
    print("hand D1 check: best voltage (V) at g=0.25, f=1 and f=0.25")
    for nstr in (2, 3, 4):
        for f in (1.0, 0.25):
            bestp = -1; bestv = 0; besti = 0
            iph = 0.25 * 1.5
            imax = iph
            vt = 18 * 1.3 * 0.0257
            i0 = 1.5 / (math.exp(10.8 / vt) - 1.0)
            for k in range(1, 2000):
                I = imax * k / 2000.0
                v = 0.0
                for j in range(nstr):
                    ij = iph * (f if j == nstr - 1 else 1.0)
                    d = ij - I
                    if d <= -i0 * (1.0 - math.exp(-0.5 / vt)):
                        v -= 0.5
                    else:
                        v += vt * math.log(max(1e-12, 1.0 + d / i0))
                p = I * v
                if p > bestp: bestp = p; bestv = v; besti = I
            print(f"  nstr={nstr} f={f}: Vmp={bestv:.2f} V Pmax={bestp:.3f} W I={besti:.3f} A Voc={lib().panel_voc(0.25, f, nstr):.2f} V")
    print("constant light: reference vs fine fixed-duty sweep (30 s, mean panel power)")
    for nstr, pname in ((3, "S54"), (4, "L72")):
        for g, f in ((0.25, 1.0), (1.0, 1.0), (0.8, 0.3)):
            d = make_draw(1, 1, 1, nstr)
            d.nsky = 2; d.sky_t[0] = 0.0; d.sky_t[1] = 30.0
            d.sky_g[0] = g; d.sky_g[1] = g
            d.nedge = 0; d.nmast = 0
            if f < 1.0:
                d.nmast = 1; d.mast_t0[0] = 0.0; d.mast_t1[0] = 30.0; d.mast_f[0] = f
            bestp = -1; bestd = 0
            for du in range(200, 951, 5):
                r = run_one(d, cfg(kind=K_FIXED, step=du, noise_seed=1))
                p = r.e_track_all / 30.0
                if p > bestp: bestp = p; bestd = du
            # finer around best
            for du in range(max(0, bestd - 5), min(950, bestd + 5) + 1):
                r = run_one(d, cfg(kind=K_FIXED, step=du, noise_seed=1))
                p = r.e_track_all / 30.0
                if p > bestp: bestp = p; bestd = du
            kw = setting(1.0, 10, 2)
            r = run_one(d, cfg(kind=K_REF, noise_seed=7, **kw))
            pr = r.e_track_all / 30.0
            print(f"  {pname} g={g} f={f}: sweep best duty={bestd/1000:.3f} P={bestp:.3f} W; ref P={pr:.3f} W ratio={pr/bestp:.4f}")

def skystats(draws, level):
    stats = {}
    for base in (1, 50001):
        for nstr in (3, 4):
            for idx in range(1, draws + 1):
                make_draw(level, idx, base, nstr, stats)
    print(json.dumps({"level": level, "draws_per_base_panel": draws * 4, **stats}, indent=1))

def fixed_scan(draws, base):
    best = None
    for du in range(300, 901, 20):
        cfgs = {"f": dict(kind=K_FIXED, step=du)}
        res = run_family(1, list(range(1, draws + 1)), base, cfgs)
        hs = []
        for x in res:
            hS, hL = x["f"]
            hs.append(min(hS[1], hL[1]))
        m = statistics.mean(hs)
        if best is None or m > best[0]: best = (m, du, min(hs))
        print(f"duty {du}: mean harvest@REACT1 {m:.4f} min {min(hs):.4f}")
    print("best coarse", best)
    c0 = best[1]
    for du in range(c0 - 15, c0 + 16, 5):
        cfgs = {"f": dict(kind=K_FIXED, step=du)}
        res = run_family(1, list(range(1, draws + 1)), base, cfgs)
        hs = []
        for x in res:
            hS, hL = x["f"]
            hs.append(min(hS[1], hL[1]))
        m = statistics.mean(hs)
        print(f"fine duty {du}: mean {m:.4f} min {min(hs):.4f}")
        if m > best[0]: best = (m, du, min(hs))
    print("BEST FIXED DUTY", best[1], "mean", best[0], "min", best[2])

def summarize(vals):
    v = sorted(vals)
    n = len(v)
    return {"median": statistics.median(v), "worst": v[0], "best": v[-1],
            "p05": v[max(0, int(0.05 * n) - 1)], "mean": statistics.mean(v), "n": n}

def study(level, draws, bases, names, outpath, workers=2):
    l1, l2 = designs()
    dd = l2 if level == 2 else l1
    if names:
        dd = {k: dd[k] for k in names.split(",") if k in dd}
    allres = {}
    for base in bases:
        t = time.time()
        res = run_family(level, list(range(1, draws + 1)), base, dd, workers=workers)
        dt = time.time() - t
        print(f"level {level} base {base} draws {draws} time {dt:.1f}s", flush=True)
        tab = {}
        for name in dd:
            row = {"S": [], "L": [], "both": []}
            for k, re in enumerate(REACTS):
                s = [x[name][0][k] for x in res]
                l = [x[name][1][k] for x in res]
                b = [min(a, c) for a, c in zip(s, l)]
                row.setdefault("react", {})[str(re)] = {
                    "S": summarize(s), "L": summarize(l), "both": summarize(b)}
            tab[name] = row
        allres[base] = tab
        print(f"| design | react | S worst/med/best | L worst/med/best | both worst/med/best |")
        for name in dd:
            for re in REACTS:
                c = tab[name]["react"][str(re)]
                print(f"| {name} | {re} | "
                      f"{c['S']['worst']:.3f}/{c['S']['median']:.3f}/{c['S']['best']:.3f} | "
                      f"{c['L']['worst']:.3f}/{c['L']['median']:.3f}/{c['L']['best']:.3f} | "
                      f"{c['both']['worst']:.3f}/{c['both']['median']:.3f}/{c['both']['best']:.3f} |")
    out = {"level": level, "draws": draws, "bases": bases, "table": allres}
    if outpath:
        with open(outpath, "w") as f: json.dump(out, f)
    return allres

def q3(level, react, limit, draws, outpath, workers=2):
    l1, l2 = designs()
    cfgs = {}
    if level == 1:
        steps = [2, 5, 10, 20]
        periods = [5, 10, 20, 50, 100, 200]
        avgs = [1, 2, 4, 8, 16, 32]
        for st in steps:
            for per in periods:
                for av in avgs:
                    if av > per: continue
                    settle = max(0, min(15, per - av))
                    cfgs[f"s{st}_p{per}_a{av}"] = dict(kind=K_REF, step=st, period_ms=per,
                                                       settle_ms=settle, avg_n=av)
    else:
        Ts = [0.5, 1, 2, 4, 8, 20]
        pts = [8, 12, 24, 48, 96]
        base = l1["ref_fast"]
        for T in Ts:
            for P in pts:
                st = max(1, int(round(950.0 / (P - 1))))
                cfgs[f"T{T}_P{P}"] = {**base, "sweep_mode": 1, "sweep_period_ms": T * 1000.0,
                                      "sweep_step": st, "sweep_settle_ms": 5, "sweep_avg": 2}
    res = run_family(level, list(range(1, draws + 1)), 1, cfgs, workers=workers)
    ri = REACTS.index(react)
    tab = {}
    for name in cfgs:
        b = [min(x[name][0][ri], x[name][1][ri]) for x in res]
        sm = summarize(b)
        tab[name] = {"worst": sm["worst"], "median": sm["median"], "best": sm["best"],
                     "pass_worst": sm["worst"] >= limit,
                     "pass_frac_draws": sum(1 for v in b if v >= limit) / len(b)}
    npass = sum(1 for v in tab.values() if v["pass_worst"])
    print(f"Q3 level {level} react {react} limit {limit} draws {draws}: weakest pass {npass}/{len(tab)}")
    for k, v in tab.items():
        print(f"  {k:18s} worst={v['worst']:.4f} med={v['median']:.4f} frac={v['pass_frac_draws']:.2f} passworst={v['pass_worst']}")
    if outpath:
        with open(outpath, "w") as f:
            json.dump({"level": level, "react": react, "limit": limit, "draws": draws, "table": tab}, f, indent=1)
    return tab

def passcount(level, draws, bases, react, limit, outpath, workers=2):
    l1, l2 = designs()
    dd = l2 if level == 2 else l1
    rights = (["ref_fast","ref_slow","inc_fast","inc_slow","pnov_fast","pnov_slow"]
              if level == 1 else [k for k in dd if any(s in k for s in ("T2","T4","trig"))])
    wrongs = {k: v for k, v in dd.items() if k not in rights}
    ri = REACTS.index(react)
    row = {}
    for base in bases:
        res = run_family(level, list(range(1, draws + 1)), base, wrongs, workers=workers)
        for nm in wrongs:
            vals = [min(x[nm][0][ri], x[nm][1][ri]) for x in res]
            row.setdefault(nm, {})
            row[nm][str(base)] = sum(1 for v in vals if v >= limit)
    print(f"passcount level {level} react {react} limit {limit} draws {draws}")
    for nm, x in row.items():
        print(f"  {nm:13s} " + " ".join(f"b{b}:{x[b]}/{draws}" for b in x))
    if outpath:
        with open(outpath, "w") as f: json.dump(row, f, indent=1)
    return row

def detail(level, names, draws, base, react, outpath, workers=2):
    l1, l2 = designs()
    dd = l2 if level == 2 else l1
    sel = {k: dd[k] for k in names.split(",") if k in dd}
    ri = REACTS.index(react)
    dS = make_draw(level, 1, base, 3)
    dL = make_draw(level, 1, base, 4)
    out = []
    for idx in range(1, draws + 1):
        dS = make_draw(level, idx, base, 3); dL = make_draw(level, idx, base, 4)
        for j, (name, kw) in enumerate(sel.items()):
            for pname, d in (("S", dS), ("L", dL)):
                ns = (d.seed ^ (0x9E3779B97F4A7C15 * (j + 1))) & 0xFFFFFFFFFFFFFFFF
                c = cfg(noise_seed=ns, **kw)
                r = Result(); lib().sim_run(ctypes.byref(d), ctypes.byref(c), ctypes.byref(r))
                out.append({"idx": idx, "design": name, "panel": pname, "react": react,
                            "harvest": r.harvest[ri], "win": r.worst_win[ri],
                            "t0": r.worst_t0[ri], "t1": r.worst_t1[ri],
                            "light": r.worst_light[ri], "possible_W": r.worst_possible_W[ri],
                            "duty_start": r.worst_duty_start[ri],
                            "duty_end": r.worst_duty_end[ri],
                            "duty_mean": r.worst_duty_mean[ri],
                            "track_J": r.worst_track_J[ri], "ideal_J": r.worst_ideal_J[ri]})
    out.sort(key=lambda x: x["harvest"])
    print(f"detail level {level} base {base} react {react} draws {draws}")
    for k in range(min(12, len(out))):
        x = out[k]
        print(f"  {x['design']:12s} {x['panel']} d{x['idx']:3d} h={x['harvest']:.4f} "
              f"win={x['win']} [{x['t0']:.2f},{x['t1']:.2f}) g={x['light']:.3f} "
              f"Pmax={x['possible_W']:.2f}W duty={x['duty_start']}->{x['duty_end']} mean {x['duty_mean']:.0f}")
    if outpath:
        with open(outpath, "w") as f: json.dump(out, f, indent=1)
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("build")
    sub.add_parser("check")
    sk = sub.add_parser("skystats"); sk.add_argument("--draws", type=int, default=1000); sk.add_argument("--level", type=int, default=2)
    fx = sub.add_parser("fixed"); fx.add_argument("--draws", type=int, default=20); fx.add_argument("--base", type=int, default=1)
    st = sub.add_parser("study")
    st.add_argument("--level", type=int, default=1)
    st.add_argument("--draws", type=int, default=1000)
    st.add_argument("--bases", default="1,50001")
    st.add_argument("--designs", default="")
    st.add_argument("--workers", type=int, default=2)
    st.add_argument("--out", default="")
    q = sub.add_parser("q3")
    q.add_argument("--level", type=int, default=1)
    q.add_argument("--react", type=float, default=1.0)
    q.add_argument("--limit", type=float, default=0.8)
    q.add_argument("--draws", type=int, default=100)
    q.add_argument("--workers", type=int, default=2)
    q.add_argument("--out", default="")
    pc = sub.add_parser("passcount")
    pc.add_argument("--level", type=int, default=1)
    pc.add_argument("--draws", type=int, default=200)
    pc.add_argument("--bases", default="1,50001")
    pc.add_argument("--react", type=float, default=3.0)
    pc.add_argument("--limit", type=float, default=0.83)
    pc.add_argument("--workers", type=int, default=2)
    pc.add_argument("--out", default="")
    dt = sub.add_parser("detail")
    dt.add_argument("--level", type=int, default=1)
    dt.add_argument("--designs", default="fixed,vocfrac,fastpo,bigstep,smallstep")
    dt.add_argument("--draws", type=int, default=20)
    dt.add_argument("--base", type=int, default=1)
    dt.add_argument("--react", type=float, default=1.0)
    dt.add_argument("--out", default="")
    dt.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    if a.cmd == "build":
        build(); print("built", LIB)
    elif a.cmd == "check":
        check()
    elif a.cmd == "skystats":
        skystats(a.draws, a.level)
    elif a.cmd == "fixed":
        fixed_scan(a.draws, a.base)
    elif a.cmd == "study":
        bases = [int(x) for x in a.bases.split(",") if x]
        study(a.level, a.draws, bases, a.designs, a.out, a.workers)
    elif a.cmd == "q3":
        q3(a.level, a.react, a.limit, a.draws, a.out, a.workers)
    elif a.cmd == "passcount":
        bases = [int(x) for x in a.bases.split(",") if x]
        passcount(a.level, a.draws, bases, a.react, a.limit, a.out, a.workers)
    elif a.cmd == "detail":
        detail(a.level, a.designs, a.draws, a.base, a.react, a.out, a.workers)
    else:
        ap.print_help()
