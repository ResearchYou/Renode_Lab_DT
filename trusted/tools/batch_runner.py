#!/usr/bin/env python3
"""Cached-flight evidence batch runner for the UnderDeck scenario image.

Usage: batch_runner.py JOBS_FILE

JOBS lines (blank lines and # comments are skipped):
  E LABEL FW_SUBPATH SEED   two-flight evaluation (seed and next seed with other fault kind)
  F LABEL FW_SUBPATH SEED   single-flight validation (family/evidence)

FW_SUBPATH is relative to QD_SW (default /work/sw). Firmware is built once, every
unique flight seed is flown once per firmware, and results/reports go to
QD_OUT/LABEL (default /workspace/output/batch/LABEL). Caches stay under QD_TMP
(default /tmp/qd-batch). Environment: QD_SW, QD_OUT, QD_TMP, QD_TRUSTED.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import itertools
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import seed_pair  # noqa: E402
import validate  # noqa: E402

SW = Path(os.environ.get("QD_SW", "/work/sw"))
TRUSTED = Path(os.environ.get("QD_TRUSTED", "/workspace/trusted"))
OUT = Path(os.environ.get("QD_OUT", "/workspace/output/batch"))
TMP = Path(os.environ.get("QD_TMP", "/tmp/qd-batch"))
TOOLS = TRUSTED / "tools"
_COUNTER = itertools.count(1)


def run(cmd, **kw):
    return subprocess.run(cmd, **kw)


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
    key = fw_key(sub)
    base = TMP / "fw" / key
    if (base / "ready").is_file():
        return base
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    stage = base / "stage"
    shutil.copytree(SW / sub, stage)
    inc = stage / "include"
    inc.mkdir(exist_ok=True)
    for h in (TRUSTED / "native" / "include").glob("*.h"):
        shutil.copy2(h, inc / h.name)
        if (stage / "src" / h.name).exists():
            shutil.copy2(h, stage / "src" / h.name)
    work = base / "work"
    work.mkdir()
    run(["bash", str(TRUSTED / "native" / "run_native.sh"), str(stage), str(work)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if (work / "native_suite.log").is_file():
        shutil.copy2(work / "native_suite.log", base / "native_suite.log")
    build = base / "build"
    blog = base / "build.log"
    with open(blog, "w") as fh:
        r = run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d",
                 str(build), str(stage)], stdout=fh, stderr=subprocess.STDOUT)
    (base / "build.rc").write_text(f"{r.returncode}\n")
    (base / "ready").write_text("1\n")
    return base


def _write_resc(seed, seconds, elf, work):
    plant_cs = TRUSTED / "renode" / "QuadPlant.cs"
    run_dir = work / "run"
    out_dir = work / "out"
    resc = work / "run.resc"
    lines = [
        f"include @{plant_cs}",
        'mach create "quad"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "hub: Miscellaneous.QuadPlant @ sysbus 0x50000000 { IRQ -> nvic@62 }"',
        f"sysbus.hub Seed {seed}",
        "sysbus.hub Line 62",
        f"sysbus.hub LogPath @{run_dir / 'plant.csv'}",
        f"sysbus.hub EventsPath @{run_dir / 'events.log'}",
        f"sysbus.hub RunSeconds {seconds}",
        f"sysbus LoadELF @{elf}",
        "sysbus.hub Start 1",
        f"sysbus.usart2 CreateFileBackend @{out_dir / 'uart.txt'} true",
        f'emulation RunFor "00:00:{seconds:02d}.000000"',
        "quit",
    ]
    resc.write_text("\n".join(lines) + "\n")
    return resc, run_dir, out_dir


def prepare_flight(sub, seed):
    base = prepare_firmware(sub)
    key = fw_key(sub)
    fdir = TMP / "flights" / key / str(seed)
    if (fdir / "plant.csv").is_file() and (fdir / "events.log").is_file():
        return fdir
    if fdir.exists():
        shutil.rmtree(fdir)
    fdir.mkdir(parents=True)
    elf = base / "build" / "zephyr" / "zephyr.elf"
    work = TMP / "work" / f"{os.getpid()}-{next(_COUNTER)}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    resc, run_dir, uart_dir = _write_resc(seed, 50, elf, work)
    run_dir.mkdir(parents=True, exist_ok=True)
    uart_dir.mkdir(parents=True, exist_ok=True)
    raw = fdir / "renode.txt"
    rc = 0
    with open(raw, "w") as fh:
        r = run(["timeout", "1200", "renode", "--disable-xwt", "--console", "-e",
                 f"include @{resc}"], stdin=subprocess.DEVNULL,
                stdout=fh, stderr=subprocess.STDOUT)
        rc = r.returncode
    (fdir / "renode.rc").write_text(f"{rc}\n")
    (fdir / "seed.txt").write_text(f"{seed}\n")
    for name, src in (("plant.csv", run_dir / "plant.csv"),
                      ("events.log", run_dir / "events.log"),
                      ("uart.txt", uart_dir / "uart.txt")):
        if src.is_file():
            shutil.copy2(src, fdir / name)
    shutil.rmtree(work, ignore_errors=True)
    print(f"FLIGHT fw={sub} seed={seed} rc={rc} plant={(fdir/'plant.csv').is_file()}",
          flush=True)
    return fdir


def base_run_dir(base):
    TMP.mkdir(parents=True, exist_ok=True)
    d = TMP / "evaldirs" / f"e{os.getpid()}-{next(_COUNTER)}"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for name in ("build.rc", "build.log", "native_suite.log", "build_seconds.txt"):
        if (base / name).is_file():
            shutil.copy2(base / name, d / name)
    return d


def validate_eval(label, fw, s1):
    s2 = seed_pair.second_seed(s1)
    base = prepare_firmware(fw)
    d1 = prepare_flight(fw, s1)
    d2 = prepare_flight(fw, s2)
    root = base_run_dir(base)
    os.symlink(d1, root / "flight1")
    os.symlink(d2, root / "flight2")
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
        if (f / name).is_file():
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
