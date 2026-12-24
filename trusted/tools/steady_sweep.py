#!/usr/bin/env python3
"""Steady-window error statistics for the reference and the simple fixture.

Compiles the reference C modules and the fixed-gain complementary-filter test
fixture (trusted/tools/tests/fixtures/simple_fusion.c + reference control/health)
with the host cc, runs the offline plant over seeds 1..N (default 2000), and
prints per-window mean, standard deviation, largest absolute value and the
fraction beyond 0.15, 0.18, 0.20 and 0.25 m for the six steady windows the
flight checks use.

    steady_sweep.py [--seeds 2000] [--jobs 8] [--out OUT.json]
"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import shutil
import subprocess
import sys
import tempfile
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import offline_sim as os_  # noqa: E402

WINDOWS = [("7-8", 7.0, 8.0, 1.5), ("13-14", 13.0, 14.0, 6.0),
           ("18-20", 18.0, 20.0, 6.0), ("22-24", 22.0, 24.0, 6.0),
           ("25-26", 25.0, 26.0, 6.0), ("31-32", 31.0, 32.0, 6.0)]
_LIBS = {}


def compile_libs(tmp):
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        raise SystemExit("cc is required to build the offline module libraries")
    inc = ROOT / "firmware" / "include"
    ref = ROOT / "reference" / "firmware" / "src"
    fixture = HERE / "tests" / "fixtures" / "simple_fusion.c"
    out = {}
    for name, sources in (
        ("ref", [ref / "fusion.c", ref / "control.c", ref / "health.c"]),
        ("simple", [fixture, ref / "control.c", ref / "health.c"]),
    ):
        lib = Path(tmp) / f"lib_{name}.so"
        subprocess.run([cc, "-std=c11", "-O2", "-shared", "-fPIC", "-I", str(inc),
                        *map(str, sources), "-o", str(lib), "-lm"], check=True)
        out[name] = lib
    return out


def one(args):
    libpath, seed = args
    key = str(libpath)
    if key not in _LIBS:
        _LIBS[key] = os_.Lib(libpath)
    p = os_.PlantSim(seed, lib=_LIBS[key], duration=32.0, schedule="qd08")
    sums = {k: 0.0 for k, *_ in WINDOWS}
    n = {k: 0 for k, *_ in WINDOWS}
    for tick in range(1, 32001):
        p.tick = tick
        p.time_us = tick * 1000
        p.apply_script(tick)
        p.step_physics()
        p.zh.append(p.z)
        p.update_sensors(tick)
        if tick % 2 == 0:
            p.run_firmware()
            t = tick / 1000.0
            for k, a, b, sp in WINDOWS:
                if a <= t < b:
                    sums[k] += p.z - sp
                    n[k] += 1
                    break
    return libpath, seed, {k: sums[k] / n[k] for k in sums}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=2000)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        libs = compile_libs(tmp)
        jobs = [(str(libs[name]), s) for name in ("ref", "simple")
                for s in range(1, args.seeds + 1)]
        res = {"ref": {}, "simple": {}}
        with Pool(args.jobs) as pool:
            for libpath, seed, means in pool.imap_unordered(one, jobs, chunksize=4):
                res["ref" if libpath.endswith("lib_ref.so") else "simple"][seed] = means
    if args.out:
        args.out.write_text(json.dumps(res))
    for name in ("ref", "simple"):
        rows = res[name]
        print("LIB", name)
        for k, *_ in WINDOWS:
            vals = [rows[s][k] for s in rows]
            mean = sum(vals) / len(vals)
            std = math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))
            mx = max(vals, key=abs)
            worst_seed = max(rows, key=lambda s: abs(rows[s][k]))
            frac = [sum(1 for v in vals if abs(v) > th) / len(vals)
                    for th in (0.15, 0.18, 0.20, 0.25)]
            print(k, f"mean={mean:+.4f} std={std:.4f} maxabs={abs(mx):.4f} "
                  f"seed={worst_seed} frac>0.15/0.18/0.20/0.25=" +
                  "/".join(f"{x:.5f}" for x in frac))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())