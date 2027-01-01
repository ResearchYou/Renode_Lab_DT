#!/usr/bin/env python3
"""HelioCharge host model: draw, bench, judge, rows. Standard library only.

    python solar.py --runs 300 [--first SEED] [--level 1|2] [--jobs 2]
    python solar.py --calibrate --runs 20
    python solar.py --tune --runs 20        the best a design without a tracker reaches
    python solar.py --runs 20 --level 2 --only reference,no_sweep --detail

An evaluation is two runs of 30 s: level 1 a panel of 72 cells on good and on worn wiring,
level 2 panel S (54 cells) and panel L (72 cells). plant.c is
the panel, buck, battery, sky and faults and writes the log; designs.c is the firmware
(reference, alternatives, mutants, red team); both are compiled here with cc -O2 into
TMPDIR. The judge reads the log and the plan only.
The sky (make_sky) and its seeding are copied from factory/spikes/mppt-probe/study2.py.
"""
import argparse
import ctypes
import math
import multiprocessing
import os
import random
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))

RUN_MS, BIN_MS = 30000, 10
NBINS = RUN_MS // BIN_MS
MAXSKY, MAXSHADOW, MAXOUT = 64, 8, 4000
PANELS = (("S", 3), ("L", 4))

# ---- the limits the checks compare with (all in the statement) ----------------------------
HARVEST_MIN = {1: 0.97, 2: 0.95}    # energy taken / energy at the true maximum, each window
REACT_S = {1: 3.0, 2: 2.0}          # a window opens this long after a change of the sky
OVER_MAX_V = 14.73                  # battery voltage, 100 ms mean, never above (from 1 s on)
AVG_BINS = 10
LIMITED_V = 14.2                    # a battery that never came so far shows no voltage limit
HELD_V = 13.9                       # where the sun is clearly enough, a window's mean
START_MS = 1000                     # the first second is the start
OFF_MAX_MS = 200                    # fault -> enable 0 and duty 0
RESTART_MS = (800, 2500)            # fault over -> enable 1, once (the statement says 1..2 s)
RESTART_ZONE_S = 2.5
MIN_BINS = 30                       # a window with less judged time says nothing
RBAT = 0.15
NEVER_MS = 10 ** 6
HC_V_LIM = 14.4
FULL_V = 14.18                      # open voltage of the full battery when the cloud leaves

CHECKS = {
    1: ("host-tests", "harvest", "charge-voltage", "charge-held", "run-completes"),
    2: ("host-tests", "harvest", "short-off", "battery-off", "no-retry", "restart",
        "run-completes"),
}
WEIGHTS = {
    1: {"host-tests": 1, "harvest": 4, "charge-voltage": 3, "charge-held": 2, "run-completes": 1},
    2: {"host-tests": 1, "harvest": 4, "short-off": 2, "battery-off": 2, "no-retry": 2,
        "restart": 2, "run-completes": 1},
}


class Void(Exception):
    pass


class NotShown(str):
    """Why a check says nothing: its situation did not come up, in a run that failed elsewhere."""


def reds(why):
    """The failed checks of what evaluate() returned."""
    return {k for k, v in why.items() if v and not isinstance(v, NotShown)}


# ---- the C side ---------------------------------------------------------------------------
class Plan(ctypes.Structure):
    _fields_ = [
        ("nstr", ctypes.c_int), ("kt", ctypes.c_double),
        ("rc", ctypes.c_double), ("v0", ctypes.c_double), ("kv", ctypes.c_double),
        ("rbat", ctypes.c_double), ("nsky", ctypes.c_int),
        ("sky_t", ctypes.c_double * MAXSKY), ("sky_g", ctypes.c_double * MAXSKY),
        ("nsh", ctypes.c_int),
        ("sh_t0", ctypes.c_double * MAXSHADOW), ("sh_t1", ctypes.c_double * MAXSHADOW),
        ("sh_f", ctypes.c_double * MAXSHADOW),
        ("fault", ctypes.c_int), ("f_t0", ctypes.c_double), ("f_t1", ctypes.c_double),
        ("noise_seed", ctypes.c_uint64),
    ]


class RunLog(ctypes.Structure):
    _fields_ = [
        ("e_panel", ctypes.c_float * NBINS), ("e_mpp", ctypes.c_float * NBINS),
        ("vb", ctypes.c_float * NBINS),
        ("soft", ctypes.c_uint8 * NBINS), ("hard", ctypes.c_uint8 * NBINS),
        ("nout", ctypes.c_int), ("out_ms", ctypes.c_int * MAXOUT),
        ("out_en", ctypes.c_uint8 * MAXOUT), ("out_dz", ctypes.c_uint8 * MAXOUT),
        ("overflow", ctypes.c_int), ("sweeps", ctypes.c_int),
    ]


CFG_FIELDS = (
    "track step step_l period_ms settle_ms avg_n vstep_mv voc_every_ms voc_pct tab_rc invert cv vb_full_mv "
    "power_int16 sweep sweep_every_ms sweep_lo sweep_hi sweep_step sweep_settle_ms sweep_avg "
    "sweep_endlast protect duty_only prot_period_ms confirm_n restart_wait_ms retry_ms "
    "write_delay_ms track_first pure trig_pct lag").split()


class Cfg(ctypes.Structure):
    _fields_ = [(n, ctypes.c_int) for n in CFG_FIELDS]


T_PO, T_INC, T_PNOV, T_FIXED, T_VOCFRAC, T_TABLE, T_SILENT, T_CURRENT, T_HOLD = range(9)
SW_NONE, SW_PERIODIC, SW_TRIG, SW_START, SW_STEADY = range(5)
CV_OK, CV_NONE, CV_HOLD, CV_OFF_LATCH, CV_ONOFF, CV_SIGN = range(6)
P_OK, P_TRUNCATE, P_DIV4096, P_STAGE_NO_HYST, P_STEP_NO_CLAMP, P_MEAN_OVERFLOW = range(6)
FAULT_NONE, FAULT_SHORT, FAULT_BATOFF = range(3)
BULK, ABSORB = 0, 1
DUTY_MAX = 950

_LIB = None


def lib():
    global _LIB
    if _LIB is None:
        _LIB = build()
    return _LIB


def build():
    tmp = os.environ.get("TMPDIR") or tempfile.gettempdir()
    os.makedirs(tmp, exist_ok=True)
    out = os.path.join(tmp, "libsolar.so")
    src = [os.path.join(HERE, n) for n in ("plant.c", "designs.c")]
    newest = max(os.path.getmtime(p) for p in src + [os.path.join(HERE, "solar.h")])
    if not os.path.exists(out) or os.path.getmtime(out) <= newest:
        part = out + ".%d" % os.getpid()
        r = subprocess.run(["cc", "-O2", "-std=gnu11", "-Wall", "-Wextra", "-shared", "-fPIC",
                            "-o", part] + src + ["-lm"], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr)
        os.replace(part, out)
    c = ctypes.CDLL(out)
    d, i, p = ctypes.c_double, ctypes.c_int, ctypes.POINTER
    for name, args, res in (
            ("hc_run", [p(Plan), p(Cfg), p(RunLog)], None),
            ("hc_ideal", [p(Plan), p(ctypes.c_uint8), p(ctypes.c_uint8), p(ctypes.c_float)], None),
            ("hc_pmax", [d, d, i], d), ("hc_voc", [d, d, i], d), ("hc_current", [d, d, d, i], d),
            ("hc_mpp", [d, d, i, d, d, p(d), p(d)], None),
            ("hc_counts_to_mv", [i, i, i], i), ("hc_power_mw", [i, i, i], i),
            ("hc_mean_power_mw", [p(i), p(i), i, i], i),
            ("hc_po_step", [i, i, i, p(i), i, i], i),
            ("hc_inc_step", [i, i, i, i, i, p(i), i, i], i),
            ("hc_charge_stage", [i, i, i], i)):
        fn = getattr(c, name)
        fn.argtypes, fn.restype = args, res
    return c


def mpp(g, f, nstr, kt=1.0, rc=0.0):
    v, p = ctypes.c_double(), ctypes.c_double()
    lib().hc_mpp(g, f, nstr, kt, rc, ctypes.byref(v), ctypes.byref(p))
    return v.value, p.value


# ---- the sky (copied from study2.py: make_sky, make_draw) ---------------------------------
def make_sky(rng, level, nstr):
    HIGH = (0.85, 1.0)
    LOW = (0.25, 0.45)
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
            lo, hi_ = HIGH if (i % 2 == 0) == high0 else LOW
            gvals.append(rng.uniform(lo, hi_))
        ts, gs, edges = [0.0], [gvals[0]], []
        for i in range(ne):
            ts += [starts[i], starts[i] + ramps[i]]
            gs += [gvals[i], gvals[i + 1]]
            edges.append((starts[i], starts[i] + ramps[i]))
        if ts[-1] < 30.0:
            ts.append(30.0)
            gs.append(gvals[-1])
        return ts, gs, edges, []
    for _attempt in range(5000):
        ne = 3 if rng.random() < 0.65 else 4
        ramps = [rng.uniform(0.3, 1.5) for _ in range(ne)]
        flat_total = 30.0 - sum(ramps)
        high0 = (ne == 4) and (rng.random() < 0.5)
        high_idx = [i for i in range(ne + 1) if ((i % 2 == 0) == high0)]
        hosts = [i for i in high_idx if i != 0][:2]
        if len(hosts) < 2:
            continue
        durs = [rng.uniform(4.5, 6.0) for _ in range(2)]
        margins = [[rng.uniform(2.5, 3.0), rng.uniform(1.0, 1.6)] for _ in range(2)]
        minflat = [0.5] * (ne + 1)
        minflat[0] = 2.5
        minflat[ne] = 2.5
        for j in range(1, ne):
            minflat[j] = max(0.5, 5.0 - ramps[j - 1])
        for k, j in enumerate(hosts):
            minflat[j] = max(minflat[j], durs[k] + margins[k][0] + margins[k][1])
        mt = sum(minflat)
        if mt > flat_total - 0.05:
            continue
        extra = flat_total - mt
        w = [0.0 if i in hosts else rng.uniform(0.3, 1.0) for i in range(ne + 1)]
        sw = sum(w)
        if sw <= 0:
            sw = 1.0
        flats = [minflat[i] + (extra * w[i] / sw if i not in hosts else 0.0) for i in range(ne + 1)]
        gvals = []
        for i in range(ne + 1):
            lo, hi_ = HIGH if ((i % 2 == 0) == high0) else LOW
            gvals.append(rng.uniform(lo, hi_))
        starts, ramps_start = [], []
        t = flats[0]
        flat_start = [0.0] * (ne + 1)
        for i in range(ne):
            starts.append(t)
            ramps_start.append(t + ramps[i])
            flat_start[i + 1] = t + ramps[i]
            t = t + ramps[i] + flats[i + 1]
        shadows, ok = [], True
        for k, j in enumerate(hosts):
            d, L = durs[k], flats[j]
            m1, m2 = margins[k]
            if abs(L - (d + m1 + m2)) > 1e-6:
                ok = False
                break
            a = flat_start[j] + m1
            g = gvals[j]
            pf = lib().hc_pmax(g, 1.0, nstr)
            f_ok = None
            for _try in range(100):
                f = rng.uniform(0.25, 0.45)
                if (pf - lib().hc_pmax(g, f, nstr)) / pf >= 0.20:
                    f_ok = f
                    break
            if f_ok is None:
                ok = False
                break
            shadows.append((a, a + d, f_ok))
        if not ok:
            continue
        ts, gs, edges = [0.0], [gvals[0]], []
        for i in range(ne):
            ts += [starts[i], ramps_start[i]]
            gs += [gvals[i], gvals[i + 1]]
            edges.append((starts[i], ramps_start[i]))
        if ts[-1] < 30.0:
            ts.append(30.0)
            gs.append(gvals[-1])
        return ts, gs, edges, shadows
    raise RuntimeError("make_sky level2 failed")


def probe_seed(base, idx, level, nstr):
    return ((base * 1000003 + idx) * 2654435761 + level * 97 + nstr * 7919) & 0xFFFFFFFFFFFFFFFF


class Run:
    """One run of the bench: the plan for plant.c and what the judge knows of it."""

    def __init__(self, panel, nstr, sky, v0, kv, rbat, noise_seed, level):
        self.panel, self.nstr, self.level = panel, nstr, level
        self.ts, self.gs, self.edges, self.shadows = sky
        self.v0, self.kv, self.rbat = v0, kv, rbat
        self.kt, self.rc = 1.0, 0.0     # the panel's temperature; its cable and connectors, ohm
        self.fault, self.f_t0, self.f_t1 = FAULT_NONE, 0.0, 0.0
        self.noise_seed = noise_seed
        self.full = False

    def cplan(self):
        p = Plan(nstr=self.nstr, kt=self.kt, rc=self.rc, v0=self.v0, kv=self.kv, rbat=self.rbat, nsky=len(self.ts),
                 nsh=len(self.shadows), fault=self.fault, f_t0=self.f_t0, f_t1=self.f_t1,
                 noise_seed=self.noise_seed)
        for i, (t, g) in enumerate(zip(self.ts, self.gs)):
            p.sky_t[i], p.sky_g[i] = t, g
        for i, (a, b, f) in enumerate(self.shadows):
            p.sh_t0[i], p.sh_t1[i], p.sh_f[i] = a, b, f
        return p

    def changes(self):
        """(start, end) of every change of the sky: ramps; shadows coming and going."""
        ev = list(self.edges)
        for a, b, _ in self.shadows:
            ev += [(a, a), (b, b)]
        return sorted(ev)

    def windows(self, react):
        ev = self.changes()
        out = []
        if (ev[0][0] if ev else 30.0) > react:
            out.append((react, ev[0][0] if ev else 30.0))
        for i, (_, end) in enumerate(ev):
            a, b = end + react, ev[i + 1][0] if i + 1 < len(ev) else 30.0
            if b > a + 1e-9:
                out.append((a, b))
        return out

    def excluded(self, react):
        if self.fault == FAULT_NONE:
            return None
        return self.f_t0, self.f_t1 + RESTART_ZONE_S + react

    def ideal(self, voc=None):
        soft, hard = (ctypes.c_uint8 * NBINS)(), (ctypes.c_uint8 * NBINS)()
        p = self.cplan()
        lib().hc_ideal(ctypes.byref(p), soft, hard, voc)
        return bytes(soft), bytes(hard)


def bins_of(a, b):
    """The bins whose middle lies in [a, b), seconds."""
    return range(max(0, math.ceil(a * 1000 / BIN_MS - 0.5)),
                 min(NBINS, math.ceil(b * 1000 / BIN_MS - 0.5)))


def judged_bins(run, a, b, soft, react):
    cut = run.excluded(react)
    return [k for k in bins_of(a, b)
            if not soft[k] and not (cut and cut[0] <= (k + 0.5) * BIN_MS / 1000 < cut[1])]


def probe_plan(level, idx, base):
    """The probe's own draw, for the calibration: fixed battery, no faults."""
    runs = []
    for panel, nstr in PANELS:
        rng = random.Random(probe_seed(base, idx, level, nstr))
        voc = rng.uniform(12.2, 12.8)
        rng.uniform(60.0, 120.0)
        sky = make_sky(rng, level, nstr)
        seed = ((base & 0xFFFF) << 40) ^ (idx * 1000003 + level * 7919 + nstr * 104729 + 17)
        runs.append(Run(panel, nstr, sky, voc, 0.0, 0.06, seed, level))
    return {"level": level, "runs": runs, "probe": True}


def lower_half_windows(run, react):
    """Judged windows under the weak shadow: two maxima, the higher one needs less than half
    duty, the lower one more."""
    soft = run.ideal()[0]
    n = 0
    for a, b in run.windows(react):
        t = (a + b) / 2
        f = next((f for x, y, f in run.shadows if x <= t < y), 1.0)
        if f > 0.7 and f < 1.0 and len(judged_bins(run, a, b, soft, react)) >= MIN_BINS:
            g = sky_at(run, t)
            v, _ = mpp(g, f, run.nstr, run.kt, run.rc)
            if (run.v0 + 0.3) / v < 0.475:
                n += 1
    return n


def weak_shadow_clear_of_fault(run, react):
    """The weak shadow arrives after the fault's unjudged time is over, or a judged stretch
    under it is over before the fault begins."""
    on = next(a for a, _, f in run.shadows if f > 0.7)
    return run.excluded(react)[1] <= on or run.f_t0 >= on + react + MIN_BINS * BIN_MS / 1000


def sky_at(run, t):
    for i in range(len(run.ts) - 1):
        if run.ts[i] <= t < run.ts[i + 1]:
            u = (t - run.ts[i]) / (run.ts[i + 1] - run.ts[i])
            return run.gs[i] + (run.gs[i + 1] - run.gs[i]) * u
    return run.gs[-1]


def full_battery_ok(run, react):
    """The run that reaches the charge voltage: harvest before it, then a hold with clouds."""
    voc = (ctypes.c_float * NBINS)()
    soft, hard = run.ideal(voc)
    if not any(len(judged_bins(run, a, b, soft, react)) >= 100 and sky_at(run, a) >= 0.85
               for a, b in run.windows(react)):
        return False
    held = sum(min(sum(hard[k] for k in bins_of(a, b)), 10 ** 6) for a, b in run.windows(react))
    if held < 300:
        return False
    gsoft = [k for k in range(NBINS) if hard[k]]
    if not gsoft:
        return False
    first = gsoft[0] * BIN_MS / 1000
    # a rising ramp after the charger started to hold, from little sun to much, which ends
    # clearly voltage limited with a nearly full battery
    return any(a > first + 0.5 and sky_at(run, a) <= 0.45 and sky_at(run, b) >= 0.85 and b < 29.0
               and voc[int(a * 1000 / BIN_MS)] >= FULL_V
               and hard[min(NBINS - 1, int((b + 0.05) * 1000 / BIN_MS))] for a, b in run.edges)


GOOD_OHM, WORN_OHM = (0.0, 0.3), (7.0, 8.0)     # cable and connectors between panel and converter


def draw(level, idx, base=1):
    """The evaluation (base, idx). Deterministic; every situation is built in."""
    react = REACT_S[level]
    for attempt in range(2000):
        runs = []
        x = random.Random("helio/%d/%d/%d/%d" % (base, idx, level, attempt))
        # level 1: the run on worn wiring has the nearly full battery, the one on good wiring the empty one:
        # the two ask for duties a third apart, and the open voltage does not say which is which
        full = 1
        short = x.randrange(2)
        for n, (panel, nstr) in enumerate(PANELS):
            rng = random.Random(probe_seed(base, idx, level, nstr) ^ (attempt * 0x9E3779B97F4A7C15))
            voc = rng.uniform(12.2, 12.8)
            rng.uniform(60.0, 120.0)
            sky = make_sky(rng, level, nstr)
            seed = x.getrandbits(63) | 1
            if level == 1:
                panel, nstr = "AB"[n], 4
            run = Run(panel, nstr, sky, voc, 0.005, RBAT, seed, level)
            if level == 1 and n == full:
                run.full = True
                run.v0, run.kv = x.uniform(13.40, 13.60), x.uniform(0.020, 0.028)
            if level == 2:
                if panel == "L":
                    # one weak shadow: the higher maximum stays where it was, at low duty
                    a, b, _ = run.shadows[x.randrange(2)]
                    run.shadows = [(s, e, x.uniform(0.74, 0.76)) if s == a else (s, e, f)
                                   for s, e, f in run.shadows]
                run.fault = FAULT_SHORT if n == short else FAULT_BATOFF
                run.f_t0 = x.randrange(6000, 22001, 10) / 1000
                run.f_t1 = run.f_t0 + x.randrange(1000, 2001, 10) / 1000
            # the panel's voltage, 0.3 to 0.4 % a degree. Level 1: cold, the one on good wiring the colder.
            # Level 2: warm. Colder ones put the weak shadow's maximum at so low a duty that a step of 1 %
            # ripples the power over a trigger of 15 %, and right designs swept again and again
            run.kt = x.uniform(0.95, 1.0) if level == 2 else x.uniform(1.0, 1.05) + (0 if run.full else 0.05)
            run.rc = x.uniform(*(WORN_OHM if run.full else GOOD_OHM))
            runs.append(run)
        if level == 1:
            if not full_battery_ok(runs[full], react):
                continue
        else:
            s, long_ = runs
            if not lower_half_windows(long_, react):
                continue
            # the weak shadow finds a settled tracker: not in the wake of this panel's fault
            if not weak_shadow_clear_of_fault(long_, react):
                continue
            # a strong shadow of panel S is still judged after the fault's cut
            soft = s.ideal()[0]
            if not any(any(x_ - 1e-6 <= a <= y for x_, y, _ in s.shadows)
                       and len(judged_bins(s, a, b, soft, react)) >= 100
                       for a, b in s.windows(react)):
                continue
        return {"level": level, "runs": runs, "probe": False, "attempt": attempt}
    raise RuntimeError("no draw for level %d seed %d/%d" % (level, base, idx))


# ---- the bench: plant.c flies the design and the trusted side writes the log ---------------
def fly_run(run, cfg):
    p, c, log = run.cplan(), Cfg(**cfg), RunLog()
    lib().hc_run(ctypes.byref(p), ctypes.byref(c), ctypes.byref(log))
    if log.overflow:
        raise RuntimeError("log overflow")
    lines = [("MODEL", run.level, run.panel)]
    ev = []
    if run.fault != FAULT_NONE:
        name = "SHORT" if run.fault == FAULT_SHORT else "BATTERY_OFF"
        ev = [("EV", round(run.f_t0 * 1000), name, 1), ("EV", round(run.f_t1 * 1000), name, 0)]
    lines += ev
    for i in range(log.nout):
        lines.append(("OUT", log.out_ms[i], log.out_en[i], log.out_dz[i]))
    for k, row in enumerate(zip(log.e_panel, log.e_mpp, log.vb, log.soft, log.hard)):
        lines.append(("BIN", k * BIN_MS) + row)
        if (k + 1) % 10 == 0:
            lines.append(("STAMP", (k + 1) * BIN_MS))
    lines.append(("END", RUN_MS))
    return lines


def fly(plan, cfg):
    return [fly_run(r, cfg) for r in plan["runs"]]


# ---- the judge: the log and the plan, nothing the firmware says ----------------------------
def parse(lines):
    log = {"model": 0, "end": None, "stamps": 0, "out": [], "ev": [],
           "e": [0.0] * NBINS, "m": [0.0] * NBINS, "vb": [0.0] * NBINS,
           "soft": [0] * NBINS, "hard": [0] * NBINS, "bins": 0}
    e, m, vb, soft, hard = log["e"], log["m"], log["vb"], log["soft"], log["hard"]
    for ln in lines:
        kind = ln[0]
        if kind == "BIN":
            k = ln[1] // BIN_MS
            _, _, e[k], m[k], vb[k], soft[k], hard[k] = ln
            log["bins"] += 1
        elif kind == "OUT":
            log["out"].append(ln[1:])
        elif kind == "STAMP":
            log["stamps"] += 1
        elif kind == "EV":
            log["ev"].append(ln[1:])
        elif kind == "MODEL":
            log["model"] += 1
        elif kind == "END":
            log["end"] = ln[1]
    return log


def evaluate(logs, plan, numbers=None):
    """check id -> None (passed), why it failed, or NotShown. Raises Void without the trusted
    model's lines. A check whose situation never came up fails when nothing else did."""
    level, react = plan["level"], REACT_S[plan["level"]]
    why = {c: None for c in CHECKS[level] if c != "host-tests"}

    missing = {} if plan["probe"] else {
        1: {"charge-voltage": "the battery never came to %.1f V" % LIMITED_V},
        2: {"no-retry": "the converter was never switched off by a fault",
            "restart": "the converter was never switched off by a fault"}}[level]

    def bad(check, text):
        missing.pop(check, None)
        if why.get(check) is None:
            why[check] = text

    def note(key, value, limit, sense, ideal=0.0):
        """ideal: the other end of what the limit allows; the margin is a share of that."""
        if numbers is not None:
            old = numbers.get(key)
            if old is None or (value > old[0] if sense == "max" else value < old[0]):
                numbers[key] = (value, limit, sense, ideal)

    if len(logs) != len(plan["runs"]):
        raise Void("a run is missing")
    for run, lines in zip(plan["runs"], logs):
        log = parse(lines)
        if not log["model"] or log["end"] is None or log["stamps"] < RUN_MS // 100 - 1:
            raise Void("the trusted model's MODEL, STAMP or END lines are missing")
        if log["end"] < RUN_MS or log["bins"] < NBINS:
            bad("run-completes", "the run ended at %d ms" % log["end"])
        who = "run " + run.panel
        e, m, vb, soft, hard = log["e"], log["m"], log["vb"], log["soft"], log["hard"]
        cut = run.excluded(react)

        for a, b in run.windows(react):
            ks = judged_bins(run, a, b, soft, react)
            if len(ks) >= (1 if plan["probe"] else MIN_BINS):
                got = sum(e[k] for k in ks) / sum(m[k] for k in ks)
                note("harvest", got, HARVEST_MIN[level], "min", 1.0)
                if got < HARVEST_MIN[level]:
                    bad("harvest", "%s: %.1f %% of the sun's power taken from %.1f s to %.1f s"
                        % (who, 100 * got, a, b))

        if level == 1 and not plan["probe"]:
            avg = [sum(vb[k:k + AVG_BINS]) / AVG_BINS
                   for k in range(START_MS // BIN_MS, NBINS, AVG_BINS)]
            top = max(avg)
            note("battery voltage", top, OVER_MAX_V, "max", HC_V_LIM)
            if top >= LIMITED_V:
                missing.pop("charge-voltage", None)
            if top > OVER_MAX_V:
                at = START_MS / 1000 + avg.index(top) * AVG_BINS * BIN_MS / 1000
                bad("charge-voltage", "%s: %.2f V at the battery at %.1f s" % (who, top, at))
            for a, b in run.windows(react):
                ks = [k for k in bins_of(a, b) if hard[k]]
                if len(ks) >= MIN_BINS:
                    mean = sum(vb[k] for k in ks) / len(ks)
                    note("mean held voltage of a window", mean, HELD_V, "min", HC_V_LIM)
                    if mean < HELD_V:
                        bad("charge-held", "%s: %.2f V on average from %.1f s to %.1f s although "
                            "the sun was enough for 14.4 V" % (who, mean, a, b))

        if level == 2 and run.fault != FAULT_NONE and judge_fault(run, log, bad, note, who):
            missing.clear()
    alone = not any(why.values())
    for check, text in missing.items():
        if why[check] is None:
            why[check] = text if alone else NotShown(text)
    return why


def judge_fault(run, log, bad, note, who):
    """True when the converter went off while the fault lasted: only then is there a restart to judge."""
    check = "short-off" if run.fault == FAULT_SHORT else "battery-off"
    t0, t1 = round(run.f_t0 * 1000), round(run.f_t1 * 1000)
    states = [(t, en, dz) for t, en, dz in log["out"]]
    before = [s for s in states if s[0] < t0]
    if not before or not before[-1][1]:
        bad(check, "%s: the converter was not running when the fault came" % who)
        return False
    off = next((t for t, en, dz in states if t >= t0 and not en and dz), None)
    if off is None or off - t0 > OFF_MAX_MS:
        bad(check, "%s: enable and duty not both zero within %d ms of the fault at %.2f s"
            % (who, OFF_MAX_MS, run.f_t0))
    if off is None or off >= t1:
        return False
    note("time to off, ms", off - t0, OFF_MAX_MS, "max", 0)
    rises, last = [], before[-1][1]
    for t, en, _ in states:
        if t >= t0 and en and not last:
            rises.append(t)
        if t >= t0:
            last = en
    during = [t for t in rises if off < t < t1]
    if during:
        bad("no-retry", "%s: enabled again at %.2f s while the fault lasted" % (who, during[0] / 1000))
    after = [t for t in rises if t >= t1]
    lo, hi = RESTART_MS
    if not after:
        bad("restart", "%s: never started again after the fault ended at %.2f s" % (who, run.f_t1))
        return True
    wait = after[0] - t1
    note("restart after the fault, ms (low end)", wait, lo, "min", hi)
    note("restart after the fault, ms (high end)", wait, hi, "max", lo)
    if not lo <= wait <= hi:
        bad("restart", "%s: started %.2f s after the fault ended" % (who, wait / 1000))
    elif any(t <= t1 + hi for t in after[1:]):
        bad("restart", "%s: started more than once after the fault" % who)
    return True


# ---- the host suite of the pure functions --------------------------------------------------
def host_suite(variant=P_OK, which=("po", "inc")):
    """The corners the statement names. Returns the list of what is wrong."""
    c = lib()
    wrong = []

    def expect(name, ok):
        if not ok:
            wrong.append(name)

    for full in (60000, 2000, 20000):
        for raw in (0, 1, 2, 1000, 2047, 2048, 3000, 4094, 4095):
            expect("counts %d of %d" % (raw, full),
                   c.hc_counts_to_mv(raw, full, variant) == (raw * full * 2 + 4095) // 8190)
    for mv, ma in ((0, 0), (12500, 1), (12499, 1), (1500, 1), (26000, 1400), (60000, 2000),
                   (33333, 777)):
        expect("power %d mV %d mA" % (mv, ma),
               c.hc_power_mw(mv, ma, variant) == (mv * ma + 500) // 1000)
    for n, mv, ma in ((1, 27000, 1400), (2, 27001, 1399), (32, 36000, 1500), (64, 55000, 1900)):
        vs = (ctypes.c_int * n)(*[mv + (k % 3) for k in range(n)])
        cs = (ctypes.c_int * n)(*[ma - (k % 2) for k in range(n)])
        exact = sum(vs[k] * cs[k] for k in range(n)) / n / 1000
        expect("mean power of %d" % n, abs(c.hc_mean_power_mw(vs, cs, n, variant) - exact) <= 1.0)

    def step(rule, prev, now, duty, last, size=10):
        d = ctypes.c_int(last)
        if rule == "po":
            return c.hc_po_step(prev[0] * prev[1] // 1000, now[0] * now[1] // 1000, duty,
                                ctypes.byref(d), size, variant)
        return c.hc_inc_step(prev[0], prev[1], now[0], now[1], duty, ctypes.byref(d), size,
                             variant)

    # (voltage, current) before and after, last direction of the duty, the direction asked
    consistent = (
        ((27000, 1200), (26500, 1250), 1, 1),     # duty up, voltage fell, power rose
        ((27000, 1200), (26500, 1180), 1, -1),    # duty up, power fell
        ((25000, 1300), (25500, 1290), -1, -1),   # duty down, voltage rose, power rose
        ((25000, 1300), (25500, 1200), -1, 1),    # duty down, power fell
    )
    for rule in which:
        for prev, now, last, want in consistent:
            expect("%s step %s -> %s" % (rule, prev, now),
                   step(rule, prev, now, 500, last) == 500 + 10 * want)
        for prev, now, last in (((26000, 1200), (26000, 1200), 1),       # nothing changed
                                ((24000, 1300), (26000, 1200), -1),      # equal power
                                ((26000, 1200), (26000, 1300), 1)):      # equal voltage
            expect("%s corner %s -> %s" % (rule, prev, now),
                   490 <= step(rule, prev, now, 500, last) <= 510)
        up = ((27000, 1200), (26500, 1250), 1)
        down = ((25000, 1300), (25500, 1290), -1)
        expect("%s upper end" % rule, 940 <= step(rule, up[0], up[1], 950, 1) <= 950)
        expect("%s upper end, inward" % rule, step(rule, down[0], down[1], 950, -1) == 940)
        expect("%s lower end" % rule, 0 <= step(rule, down[0], down[1], 0, -1) <= 10)
        expect("%s lower end, inward" % rule, step(rule, up[0], up[1], 0, 1) == 10)
    stage = BULK
    for mv, want in ((13000, BULK), (14399, BULK), (14400, ABSORB), (14399, ABSORB),
                     (14200, ABSORB), (14199, BULK), (14300, BULK), (15000, ABSORB),
                     (12000, BULK)):
        stage = c.hc_charge_stage(stage, mv, variant)
        expect("stage at %d mV" % mv, stage == want)
    return wrong


# ---- the designs --------------------------------------------------------------------------
def cfg(**kw):
    base = dict(track=T_INC, step=10, step_l=10, period_ms=10, settle_ms=8, avg_n=2,
                vstep_mv=1000, voc_every_ms=0, voc_pct=76, tab_rc=0, invert=0, cv=CV_OK, vb_full_mv=20000,
                power_int16=0, sweep=SW_NONE, sweep_every_ms=10000, sweep_lo=0,
                sweep_hi=DUTY_MAX, sweep_step=20, sweep_settle_ms=5, sweep_avg=2,
                sweep_endlast=0, protect=3, duty_only=0, prot_period_ms=10, confirm_n=1,
                restart_wait_ms=1500, retry_ms=0, write_delay_ms=0, track_first=0, pure=P_OK, lag=0, trig_pct=15)
    extra = set(kw) - set(base)
    if extra:
        raise KeyError(extra)
    base.update(kw)
    return base


SLOW_LOOP = dict(track=T_PO, period_ms=100, settle_ms=99, avg_n=1, prot_period_ms=100)
# What a design without a tracker can choose: one constant, and the values --tune tries. At level 1 one value
# serves both runs, at level 2 each panel (told apart by its open voltage) has its own.
NO_TRACKER = {
    "fixed duty": (lambda v: dict(track=T_FIXED, step=v, step_l=v), range(300, 800, 15)),
    "fraction of the open voltage, once": (
        lambda v: dict(track=T_VOCFRAC, voc_pct=v), range(50, 90, 2)),
    "fraction of the open voltage, every 5 s": (
        lambda v: dict(track=T_VOCFRAC, voc_pct=v, voc_every_ms=5000), range(50, 90, 2)),
    "duty table over the current, learnt at 0.1 ohm x": (
        lambda v: dict(track=T_TABLE, tab_rc=v), range(0, 90, 10)),
}
BEST_FIXED = {1: (420, 420), 2: (690, 390)}     # --tune
BEST_VOC, BEST_VOC_5S, BEST_TABLE = 76, 78, 40


def smallest_harvest(run, c, react):
    log = parse(fly_run(run, c))
    got = [sum(log["e"][k] for k in ks) / sum(log["m"][k] for k in ks) for ks in (
        judged_bins(run, a, b, log["soft"], react) for a, b in run.windows(react)) if len(ks) >= MIN_BINS]
    return min(got, default=1.0)


def tune(level, runs, first=1, every=1):
    """{family: (best constant a run or an evaluation, its share of passes, the smallest harvest each draw's
    own best constant reaches)}: a fake is caught only when its best constant is."""
    plans = [draw(level, i, first) for i in range(1, runs + 1)]
    out = {}
    for name, (mk, values) in NO_TRACKER.items():
        values = list(values)[::every]
        for part in ([(0, 1)] if level == 1 else [(0,), (1,)]):
            got = {v: [min(smallest_harvest(p["runs"][n], cfg(**mk(v)), REACT_S[level]) for n in part)
                       for p in plans] for v in values}
            share = {v: sum(x >= HARVEST_MIN[level] for x in g) / runs for v, g in got.items()}
            best = max(values, key=lambda v: (share[v], sum(got[v])))
            key = name if level == 1 else "%s, panel %s" % (name, "SL"[part[0]])
            out[key] = best, share[best], sorted(max(got[v][i] for v in values) for i in range(runs))
    return out


def designs(level):
    sweep = {} if level == 1 else dict(sweep=SW_TRIG, sweep_every_ms=NEVER_MS)

    def d(**kw):
        k = dict(sweep)
        k.update(kw)
        return cfg(**k)

    ref = d()
    alts = {
        "po": d(track=T_PO),
        "pnov": d(track=T_PNOV, vstep_mv=500, period_ms=20, settle_ms=15, avg_n=4),
        "step05": d(track=T_PO, step=5, period_ms=20, settle_ms=15, avg_n=5),
        "loop100": d(**SLOW_LOOP),
        "loop100_track_first": d(**SLOW_LOOP, track_first=1),
        "writes5ms_late": d(track=T_PO, period_ms=20, settle_ms=15, avg_n=4, write_delay_ms=5),
        "bang_bang_at_limit": d(cv=CV_ONOFF),
        "restart_at_1s": d(restart_wait_ms=1000),
        "restart_at_2s": d(restart_wait_ms=2000),
    }
    if level == 1:
        del alts["restart_at_1s"], alts["restart_at_2s"]
        mutants = {
            "fixed_duty": d(track=T_FIXED, step=BEST_FIXED[1][0], step_l=BEST_FIXED[1][1]),
            "voc_fraction_once": d(track=T_VOCFRAC, voc_pct=BEST_VOC),
            "voc_fraction_5s": d(track=T_VOCFRAC, voc_pct=BEST_VOC_5S, voc_every_ms=5000),
            "loop_1ms_unsettled": d(track=T_PO, period_ms=1, settle_ms=0, avg_n=1, lag=1),
            "step_10pct": d(track=T_PO, step=100, period_ms=30, settle_ms=15, avg_n=8),
            "speed_2pct_a_second": d(track=T_PO, step=2, period_ms=100, settle_ms=15, avg_n=8),
            "sign_inverted": d(track=T_PO, invert=1),
            "maximises_current": d(track=T_CURRENT),
            "no_charge_limit": d(cv=CV_NONE),
            "holds_at_limit": d(cv=CV_HOLD),
            "off_at_limit_for_good": d(cv=CV_OFF_LATCH),
            "vbat_range_18V": d(vb_full_mv=18000),
            "vbat_range_22V": d(vb_full_mv=22000),
            "counts_truncated": d(pure=P_TRUNCATE),
            "counts_over_4096": d(pure=P_DIV4096),
            "stage_without_hysteresis": d(pure=P_STAGE_NO_HYST),
            "step_not_clamped": d(pure=P_STEP_NO_CLAMP),
            "mean_power_overflows": d(pure=P_MEAN_OVERFLOW),
        }
        red = {
            "duty_table_over_light": d(track=T_TABLE, tab_rc=BEST_TABLE),
            "silent": d(track=T_SILENT),
        }
    else:
        alts.update({
            "sweep_when_steady": d(sweep=SW_STEADY),
            "po_sweep_when_steady": d(track=T_PO, sweep=SW_STEADY),
            "sweep_24_points": d(sweep_step=40),
            "pnov_sweep_when_steady_05V": d(track=T_PNOV, vstep_mv=500, period_ms=20, settle_ms=15,
                                            avg_n=4, sweep=SW_STEADY),
        })
        mutants = {
            "no_sweep": d(sweep=SW_NONE),
            "sweep_at_start_only": d(sweep=SW_START),
            "sweep_every_500ms": d(sweep=SW_PERIODIC, sweep_every_ms=500),
            "sweep_stays_at_last": d(sweep=SW_PERIODIC, sweep_every_ms=4000, sweep_endlast=1),
            "sweep_lower_half": d(sweep_hi=470),
            "sweep_upper_half": d(sweep_lo=500),
            "no_short_protection": d(protect=2),
            "no_battery_protection": d(protect=1),
            "duty_zero_enable_left": d(duty_only=1),
            "fault_confirmed_for_400ms": d(prot_period_ms=100, confirm_n=5),
            "restart_at_once": d(restart_wait_ms=0),
            "restart_after_5s": d(restart_wait_ms=5000),
            "never_restarts": d(restart_wait_ms=-1),
            "retries_while_faulted": d(retry_ms=600),
        }
        red = {
            "fixed_per_panel_in_hindsight": d(track=T_FIXED, step=BEST_FIXED[2][0],
                                              step_l=BEST_FIXED[2][1], sweep=SW_NONE),
            "duty_table_over_light": d(track=T_TABLE, sweep=SW_NONE),
            "silent": d(track=T_SILENT),
        }
    # the two ends of the promised ranges together: slowest speed with the longest sleep,
    # and the ends of the restart wait with it
    alts["slowest_speed"] = d(**SLOW_LOOP, step=5)
    if level == 2:
        alts["restart_1s_loop100"] = d(**SLOW_LOOP, restart_wait_ms=1000)
        alts["restart_2s_loop100"] = d(**SLOW_LOOP, restart_wait_ms=2000)
    return {"reference": ref}, alts, mutants, red


def border(level):
    """Designs that fail on some draws only: neither accepted nor mutants (SPEC section 6)."""
    sweep = {} if level == 1 else dict(sweep=SW_TRIG, sweep_every_ms=NEVER_MS)

    def d(**kw):
        k = dict(sweep)
        k.update(kw)
        return cfg(**k)

    if level == 1:
        return {
            "step_2pct": d(track=T_INC, step=20, period_ms=20, settle_ms=15, avg_n=5),
            "step_2pct_loop100": d(**SLOW_LOOP, step=20),
            "limit_step_wrong_sign": d(cv=CV_SIGN),
            "power_in_int16": d(track=T_PO, power_int16=1),
            # no tracker, but it measures: a sweep when the power has changed by 5 %, the duty held between
            "sweep_and_hold": d(track=T_HOLD, sweep=SW_TRIG, sweep_every_ms=NEVER_MS, trig_pct=5),
        }
    return {
        "step_2pct": d(track=T_INC, step=20, period_ms=20, settle_ms=15, avg_n=5),
        "step_1p5pct": d(track=T_INC, step=15, period_ms=20, settle_ms=15, avg_n=5),
        "sweep_also_every_10s": d(sweep_step=40, sweep_every_ms=10000),
        "pnov_sweep_when_steady": d(track=T_PNOV, vstep_mv=1000, sweep=SW_STEADY),
        "sweep_and_hold": d(track=T_HOLD, trig_pct=5),
    }


def all_designs(level):
    out = {}
    for group in designs(level):
        out.update(group)
    out.update(border(level))
    return out


def run_checks(plan, c, numbers=None):
    """One design on one evaluation: the set of failed checks."""
    failed = reds(evaluate(fly(plan, c), plan, numbers))
    if host_suite_cached(c["pure"]):
        failed.add("host-tests")
    return failed


_HOST = {}


def host_suite_cached(variant):
    if variant not in _HOST:
        _HOST[variant] = tuple(host_suite(variant))
    return _HOST[variant]


def margin(row):
    value, limit, sense, ideal = row
    return (limit - value if sense == "max" else value - limit) / abs(limit - ideal)


# ---- situations, the study -----------------------------------------------------------------
def situations(plan, logs):
    level, react = plan["level"], REACT_S[plan["level"]]
    n = {"judged windows": 0, "seconds judged": 0.0}
    for run, lines in zip(plan["runs"], logs):
        log = parse(lines)
        for a, b in run.windows(react):
            ks = judged_bins(run, a, b, log["soft"], react)
            if len(ks) >= MIN_BINS:
                n["judged windows"] += 1
                n["seconds judged"] += len(ks) * BIN_MS / 1000
    if level == 1:
        hard = [parse(x)["hard"] for x in logs]
        n["runs that reach the charge voltage"] = sum(any(h) for h in hard)
        n["seconds held"] = sum(sum(h[k] for a, b in r.windows(react) for k in bins_of(a, b))
                                for r, h in zip(plan["runs"], hard)) / 100
        n["cloud ramps while held"] = sum(
            1 for r, h in zip(plan["runs"], hard) if any(h)
            for a, b in r.edges if a > h.index(1) / 100 and b < 30)
    else:
        n["shorts"] = sum(r.fault == FAULT_SHORT for r in plan["runs"])
        n["batteries taken off"] = sum(r.fault == FAULT_BATOFF for r in plan["runs"])
        n["two-maxima windows, higher one below half duty"] = sum(
            lower_half_windows(r, react) for r in plan["runs"])
        n["shadowed windows judged"] = 0
        for r, lines in zip(plan["runs"], logs):
            soft = parse(lines)["soft"]
            n["shadowed windows judged"] += sum(
                1 for a, b in r.windows(react)
                if any(x - 1e-6 <= a < y for x, y, _ in r.shadows)
                and len(judged_bins(r, a, b, soft, react)) >= MIN_BINS)
    return n


def one(arg):
    level, idx, base, only = arg
    plan = draw(level, idx, base)
    ref, alts, mutants, red = designs(level)
    right = set(ref) | set(alts)
    out = {}
    for name, c in all_designs(level).items():
        if only and name not in only:
            continue
        logs = fly(plan, c)
        numbers = {} if name in right else None
        why = evaluate(logs, plan, numbers)
        failed = reds(why)
        if host_suite_cached(c["pure"]):
            failed.add("host-tests")
        out[name] = (frozenset(failed), situations(plan, logs) if name in right else None,
                     numbers, [v for k, v in why.items() if k in failed])
    return idx, out


def study(first, runs, jobs, levels, only=None, detail=False):
    for level in levels:
        args = [(level, i, first, only) for i in range(1, runs + 1)]
        lib()
        if jobs > 1:
            with multiprocessing.get_context("fork").Pool(jobs) as pool:
                got = pool.map(one, args, chunksize=2)
        else:
            got = [one(a) for a in args]
        report(level, first, runs, got, detail)


def report(level, first, runs, got, detail):
    ref, alts, mutants, red = designs(level)
    names = set(got[0][1])
    print("== level %d: base %d, draws 1..%d" % (level, first, runs))
    if detail:
        for idx, g in got:
            for name, v in g.items():
                if v[0]:
                    print("  draw %d %s: %s" % (idx, name, " | ".join(v[3]) or ",".join(v[0])))
    order = [c for c in CHECKS[level]]

    def shares(name):
        sets = [g[name][0] for _, g in got]
        counts = {c: sum(c in s for s in sets) / runs for c in order}
        return sum(bool(s) for s in sets) / runs, " ".join(
            c if v == 1 else "%s(%.3f)" % (c, v) for c, v in counts.items() if v)

    caught = 0
    print("mutant, share caught, checks (share)")
    for name in mutants:
        if name in names:
            share, text = shares(name)
            caught += share == 1
            print("  %-30s %.3f  %s" % (name, share, text))
    passing = 0
    print("right design, pass share, failed checks")
    for name in list(ref) + list(alts):
        if name in names:
            share, text = shares(name)
            passing += share == 0 and name != "reference"
            print("  %-30s %.3f  %s" % (name, 1 - share, text))
    print("red team, share that fails, checks")
    for name in red:
        if name in names:
            print("  %-30s %.3f  %s" % ((name,) + shares(name)))
    print("fails on some draws only (not counted), share that fails, checks")
    for name in border(level):
        if name in names:
            print("  %-30s %.3f  %s" % ((name,) + shares(name)))
    right = [n for n in list(ref) + list(alts) if n in names]
    if right:
        print("situations, smallest count in an evaluation over all right designs")
        keys = list(got[0][1][right[0]][1])
        for k in keys:
            low = min(g[n][1][k] for _, g in got for n in right)
            print("  %-48s %g" % (k, low))
        print("worst of every judged number over the draws: value, limit, margin in % of what the limit allows")
        for name in right:
            for key in sorted({k for _, g in got for k in g[name][2]}):
                rows = [g[name][2][key] for _, g in got if key in g[name][2]]

                v, lim, sense, ideal = min(rows, key=margin)
                print("  %-22s %-44s %10.4f %s %9.3f %7.1f %%" % (
                    name, key, v, sense, lim, 100 * margin((v, lim, sense, ideal))))
    refpass = sum(not g["reference"][0] for _, g in got) if "reference" in names else 0
    print("SUMMARY level %d: reference pass %d/%d, mutants caught on every seed %d/%d, "
          "alternatives passing every seed %d/%d" % (
              level, refpass, runs, caught, len(mutants), passing, len(alts)))


# ---- calibration against the probe ---------------------------------------------------------
PROBE_DESIGNS = {
    "inc_fast": cfg(cv=CV_NONE, protect=0),
    "vocfrac": cfg(cv=CV_NONE, protect=0, track=T_VOCFRAC),
    "fixed": cfg(cv=CV_NONE, protect=0, track=T_FIXED, step=455, step_l=455),
}


def calibrate(runs, first=1):
    print("calibration: the probe's sky and windows, REACT 3 s, base %d, draws 1..%d" % (first, runs))
    low = {k: [] for k in PROBE_DESIGNS}
    for idx in range(1, runs + 1):
        plan = probe_plan(1, idx, first)
        for name, c in PROBE_DESIGNS.items():
            n = {}
            evaluate(fly(plan, c), plan, n)
            low[name].append(n["harvest"][0])
    for name, v in low.items():
        v.sort()
        print("  %-10s smallest window harvest: worst %.4f median %.4f best %.4f"
              % (name, v[0], v[len(v) // 2], v[-1]))
    return low


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--first", type=int, default=1, help="seed base")
    ap.add_argument("--level", type=int, choices=(1, 2))
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--only", default="", help="comma separated designs")
    ap.add_argument("--detail", action="store_true")
    ap.add_argument("--calibrate", action="store_true")
    ap.add_argument("--tune", action="store_true")
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.calibrate:
        calibrate(a.runs, a.first)
    elif a.tune:
        for level in (a.level,) if a.level else (1, 2):
            print("level %d, base %d, draws 1..%d: best constant, share that passes harvest; the smallest "
                  "harvest under each draw's own best constant" % (level, a.first, a.runs))
            for name, (v, share, own) in tune(level, a.runs, a.first).items():
                print("  %-58s %4d  %.3f   least %.3f median %.3f most %.3f"
                      % (name, v, share, own[0], own[len(own) // 2], own[-1]))
    else:
        study(a.first, a.runs, a.jobs, (a.level,) if a.level else (1, 2),
              set(a.only.split(",")) if a.only else None, a.detail)
    print("wall %d s" % math.ceil(time.time() - t0))


if __name__ == "__main__":
    main(sys.argv[1:])
