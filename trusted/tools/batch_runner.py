#!/usr/bin/env python3
"""Cached-flight evidence batch runner for the UnderDeck scenario image.

Usage: batch_runner.py JOBS_FILE

JOBS lines (blank lines and # comments are skipped):
  E LABEL FW_SUBPATH SEED   two-flight evaluation (seed and next seed with other fault kind)
  F LABEL FW_SUBPATH SEED   single-flight validation (family/evidence)

FW_SUBPATH is relative to QD_SW (default /work/sw). Building, host suite and flying are those of
evaluate.py. Firmware is built once, every unique flight seed is flown once per firmware, also
when the host suite fails, and results/reports go to QD_OUT/LABEL (default
/workspace/output/batch/LABEL). Caches stay under QD_TMP (default /tmp/qd-batch); QD_WORKERS
flights run at a time (default 1).
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import itertools
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import evaluate  # noqa: E402
import seed_pair  # noqa: E402
import validate  # noqa: E402

SW = Path(os.environ.get("QD_SW", "/work/sw"))
OUT = Path(os.environ.get("QD_OUT", "/workspace/output/batch"))
TMP = Path(os.environ.get("QD_TMP", "/tmp/qd-batch"))
SUITE_SEED = 1  # the same inputs for every firmware of a batch
_COUNTER = itertools.count(1)


def parse_jobs(path):
    """Return [(mode, label, fw, seed)] from a jobs file; raise ValueError on bad lines."""
    jobs = []
    for raw in Path(path).read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 4 or parts[0] not in ("E", "F"):
            raise ValueError(f"bad job line: {line!r}")
        mode, label, fw, seed = parts
        jobs.append((mode, label, fw, int(seed)))
    return jobs


def needed_flights(jobs):
    """Unique (fw, seed) flights in job order; E jobs need both seeds of the pair."""
    out, seen = [], set()
    for mode, _label, fw, seed in jobs:
        seeds = [seed]
        if mode == "E":
            seeds.append(seed_pair.second_seed(seed))
        for s in seeds:
            if (fw, s) not in seen:
                seen.add((fw, s))
                out.append((fw, s))
    return out


def fw_key(sub):
    return hashlib.sha1(sub.encode()).hexdigest()[:12]


def prepare_firmware(sub):
    base = TMP / "fw" / fw_key(sub)
    if not (base / "ready").is_file():
        if base.exists():
            shutil.rmtree(base)
        base.mkdir(parents=True)
        evaluate.prepare(SW / sub, base, suite_seed=SUITE_SEED)
        (base / "ready").write_text("1\n")
    return base


def prepare_flight(sub, seed):
    """The flight's directory, or None when the firmware does not build."""
    base = prepare_firmware(sub)
    if not (base / "zephyr.elf").is_file():
        return None
    fdir = TMP / "flights" / fw_key(sub) / str(seed)
    if (fdir / "done").is_file():
        return fdir
    if fdir.exists():
        shutil.rmtree(fdir)
    evaluate.fly(base / "zephyr.elf", seed, fdir)
    (fdir / "done").write_text("1\n")
    print(f"FLIGHT fw={sub} seed={seed} wall={(fdir / 'wall_seconds.txt').read_text().strip()} s", flush=True)
    return fdir


def base_run_dir(base):
    TMP.mkdir(parents=True, exist_ok=True)
    d = TMP / "evaldirs" / f"e{os.getpid()}-{next(_COUNTER)}"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for name in ("build.rc", "build.log", "suite.json", "build_seconds.txt"):
        if (base / name).is_file():
            shutil.copy2(base / name, d / name)
    return d


def validate_eval(label, fw, s1):
    s2 = seed_pair.second_seed(s1)
    base = prepare_firmware(fw)
    d1 = prepare_flight(fw, s1)
    d2 = prepare_flight(fw, s2)
    root = base_run_dir(base)
    for name, flight in (("flight1", d1), ("flight2", d2)):
        if flight is not None:
            os.symlink(flight, root / name)
    (root / "seed.txt").write_text(f"{s1}\n")
    out = OUT / label
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    rc = validate.write_results(root, out)
    shutil.rmtree(root)
    print(f"EVAL {label} seeds={s1},{s2} rc={rc}", flush=True)
    return rc


def validate_flight(label, fw, seed):
    base = prepare_firmware(fw)
    f = prepare_flight(fw, seed)
    root = base_run_dir(base)
    for name in ("plant.csv", "events.log", "uart.txt", "seed.txt", "renode.rc",
                 "renode.txt"):
        if f is not None and (f / name).is_file():
            os.symlink(f / name, root / name)
    out = OUT / label
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    rc = validate.write_results(root, out)
    shutil.rmtree(root)
    print(f"FLIGHT_EVAL {label} seed={seed} rc={rc}", flush=True)
    return rc


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        raise SystemExit("usage: batch_runner.py JOBS_FILE")
    jobs = parse_jobs(argv[0])
    OUT.mkdir(parents=True, exist_ok=True)
    by_fw = {}
    for fw, seed in needed_flights(jobs):
        by_fw.setdefault(fw, []).append(seed)
    for fw in by_fw:
        prepare_firmware(fw)
    workers = max(1, int(os.environ.get("QD_WORKERS", "1")))
    pairs = [(fw, seed) for fw, seeds in by_fw.items() for seed in seeds]
    if workers > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            list(ex.map(lambda fw_seed: prepare_flight(*fw_seed), pairs))
    else:
        for fw, seed in pairs:
            prepare_flight(fw, seed)
    for mode, label, fw, seed in jobs:
        if mode == "E":
            validate_eval(label, fw, seed)
        else:
            validate_flight(label, fw, seed)
    print("BATCH_DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
