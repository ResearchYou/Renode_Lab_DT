#!/usr/bin/env python3
"""Predict the verdicts of a firmware without a cluster: the graded host suite, then every station
natively in virtual time (sim.c), judged by the real check_core.py. A graded run stops at a red
host suite; the network is computed here all the same.

    python3 tests/sim/run_sim.py [--level 2] [--firmware DIR] [--patch FILE] [--seed N ...]

``#if defined(__arm__)`` code is compiled as on the target for the network run and as on the
host for the host suite. Not covered: whether the ARM image builds, and Renode's timing. The
participant's code runs as you, without the sandbox of a graded run: for trees you trust."""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in ("trusted/tools", "trusted/tools/tests", "trusted/gen"):
    sys.path.insert(0, str(ROOT / _p))
for _p in ("/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit"),
           os.environ.get("LABKIT_DIR", "")):
    if _p and Path(_p, "labkit/hostjudge.py").is_file():
        sys.path.insert(0, _p)

import bench as bench_tool  # noqa: E402
import bench_traces as bt  # noqa: E402
import check_core as cc  # noqa: E402
import draw_run  # noqa: E402
import gen_resc  # noqa: E402
import hostsuite  # noqa: E402
import replay  # noqa: E402
import synth  # noqa: E402
from labkit import hostjudge  # noqa: E402

REFERENCE = ROOT / "reference/station"
REFERENCE_L2 = ROOT / "reference/station_l2"
CACHE = HERE / "build"
GENERATOR = ("trusted/gen/draw_run.py", "trusted/gen/quake_gen.py", "trusted/tools/gen_resc.py",
             "trusted/tools/replay.py")
AUDIT_DRIVER = HERE / "audit_driver.c"
_AUDIT_BUILT: dict[str, Path] = {}
CFLAGS = ["-std=gnu11", "-O2", "-w", "-ffp-contract=off", "-fPIE", "-pie", "-DQN_SIM_ARM"]
REG_READ = "*(volatile uint32_t *)(QN_ACCEL_BASE + offset)"


HUB_PASSES = 6
JOBS = 4  # stations at a time


class PatchError(Exception):
    pass


def event(seed: int, level: int = 1) -> Path:
    """The run of a seed, generated once for each version of the generator: a run that an earlier
    draw rule wrote is not this tree's."""
    version = hashlib.sha1(b"".join((ROOT / f).read_bytes() for f in GENERATOR)).hexdigest()[:10]
    out = CACHE / version / (f"seed-{seed}" if level == 1 else f"l2-seed-{seed}")
    if not (out / "truth.json").is_file():
        out.mkdir(parents=True, exist_ok=True)
        draw_run.write(draw_run.draw(seed, level=level), out)
    return out


def tree(firmware: Path, patch: Path | None, into: Path) -> Path:
    src = into / "fw"
    shutil.copytree(firmware, src, ignore=shutil.ignore_patterns("build", "test_quakenet"))
    if patch is not None:
        done = subprocess.run(["patch", "-p1", "--fuzz=0", "-s", "-d", str(src), "-i",
                               str(patch.resolve())], capture_output=True, text=True, check=False)
        if done.returncode:
            raise PatchError(f"{patch.name} does not apply: {done.stdout}{done.stderr}")
    return src


class NoSandbox:
    """What hostjudge.judge() uses of a labkit Sandbox, without one."""

    def __init__(self, work: Path) -> None:
        self.work = work
        self.procs: list[subprocess.Popen] = []

    def spawn(self, argv: list[str], *, limits: object, env: dict[str, str],
              **popen: object) -> subprocess.Popen:
        del limits
        self.procs.append(subprocess.Popen(argv, cwd=self.work, env={**os.environ, **env},
                                           **popen))
        return self.procs[-1]

    def kill(self) -> None:
        for proc in self.procs:
            proc.kill()


_BENCH_BLOBS: dict[tuple[int, int], Path] = {}


@functools.lru_cache(maxsize=4)
def bench_traces_for(seed: int, level: int) -> tuple:
    return tuple(bt.traces(seed, level))


def bench_check(exe: Path, seed: int, level: int, fw: Path | None = None) -> tuple[bool, str]:
    """The detector bench on the host model compiled from the tree's target sources."""
    try:
        traces_ = list(bench_traces_for(seed, level))
        key = (seed, level)
        blob = _BENCH_BLOBS.get(key)
        if blob is None or not blob.is_file():
            folder = Path(tempfile.mkdtemp(prefix="qn-bench-sim-"))
            blob = folder / "bench_traces.bin"
            blob.write_bytes(bt.encode(traces_, seed))
            _BENCH_BLOBS[key] = blob
        model = bench_tool.build_host_model(fw if fw is not None else Path(exe).parent)
        lines = bench_tool.run_host_model(model, blob)
        return bench_tool.judge(lines, traces_)
    except Exception as err:  # noqa: BLE001 - the bench of a broken tree fails, it is not void
        return False, f"the bench host model did not build or run: {err}"


def build_audit_model(fw: Path) -> Path:
    """Compile audit_driver.c with the tree's quakenet.c as the target station builds it
    (__arm__ branches taken, as QN_SIM_ARM; tests/sim and bench.py do the same)."""
    import hashlib
    fw = fw.resolve()
    qsrc = fw / "src" / "quakenet.c"
    inc = fw / "include"
    h = hashlib.sha256()
    for part in (qsrc, AUDIT_DRIVER, *sorted(inc.glob("*.h"))):
        h.update(part.read_bytes())
    key = h.hexdigest()[:16]
    if key in _AUDIT_BUILT and _AUDIT_BUILT[key].is_file():
        return _AUDIT_BUILT[key]
    folder = Path(tempfile.mkdtemp(prefix="qn-audit-"))
    transformed = folder / "quakenet.c"
    transformed.write_text(qsrc.read_text().replace("__arm__", "QN_SIM_ARM"))
    exe = folder / "audit_host"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-w", "-ffp-contract=off", "-DQN_SIM_ARM",
                    f"-I{inc}", "-o", str(exe), str(AUDIT_DRIVER), str(transformed), "-lm"],
                   check=True)
    _AUDIT_BUILT[key] = exe
    return exe


def _audit_blob(seed: int, level: int, traces_: list[bt.Trace]) -> Path:
    key = (seed, level)
    blob = _BENCH_BLOBS.get(key)
    if blob is None or not blob.is_file():
        folder = Path(tempfile.mkdtemp(prefix="qn-audit-sim-"))
        blob = folder / "bench_traces.bin"
        blob.write_bytes(bt.encode(traces_, seed))
        _BENCH_BLOBS[key] = blob
    return blob


def audit_check(fw: Path, seed: int, level: int) -> tuple[bool, str]:
    """station-audit on the host model: the station's detector after accel_skip(boot) on each
    trace, judged per trace against the specified detector with bench.PICK_TOL_SAMPLES."""
    try:
        traces_ = list(bench_traces_for(seed, level))
        model = build_audit_model(fw)
        blob = _audit_blob(seed, level, traces_)
        skips = ([gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[k]) for k in range(1, 7)]
                 + [gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[1]),
                    gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[2])])
        done = subprocess.run([str(model), str(blob), *map(str, skips)],
                              capture_output=True, text=True, check=True)
        got: dict[int, list[int]] = {}
        for line in done.stdout.splitlines():
            if not line.startswith("AUDIT "):
                continue
            head, _, tail = line.partition("picks=")
            idx = int(head.split("trace=")[1])
            got[idx] = [] if tail.strip() == "none" else [int(x) for x in tail.split(",")]
        wrong = []
        for t in traces_:
            have = got.get(t.index, [])
            want = list(t.picks)
            ok = (len(have) == len(want)
                  and all(abs(a - b) <= bench_tool.PICK_TOL_SAMPLES for a, b in zip(have, want)))
            if not ok:
                wrong.append(f"trace {t.index}: expected {want or 'none'}, got {have or 'none'}")
        if wrong:
            return False, "; ".join(wrong)
        return True, f"traces={len(traces_)} right={len(traces_)}"
    except Exception as err:  # noqa: BLE001 - a tree whose detector does not build fails the check
        return False, f"the audit host model did not build or run: {err}"


def host_suite(src: Path, draw: int = 1, level: int = 1) -> tuple[bool, str]:
    """The graded host suite (hostsuite.py) on this tree."""
    work = src.parent / "judge"
    work.mkdir(exist_ok=True)
    shutil.copytree(src, work / "app", dirs_exist_ok=True)
    native = Path(hostjudge.__file__).with_name("native")
    done = subprocess.run(["gcc", *hostsuite.CFLAGS, f"-DQN_LEVEL={level}", f"-I{native}",
                           *(f"-I{i}" for i in hostsuite.INCLUDE), "-o", "producer",
                           str(hostsuite.DRIVER), *hostsuite.SOURCES, *hostsuite.LIBS], cwd=work,
                          capture_output=True, text=True, check=False)
    if done.returncode:
        return False, "did not compile: " + done.stderr[-300:]
    verdict = hostjudge.judge(NoSandbox(work), hostsuite.cases(random.Random(draw), level))
    wrong = ", ".join(r.id for r in verdict.failed)
    return verdict.ok, f"{len(verdict.results)} cases, wrong: {wrong or 'none'}"


def make_suite(src: Path, level: int = 1) -> tuple[bool, str]:
    """The participant's own copy of the rules: cd firmware/tests && make."""
    tests = src.parent / "suite/tests"
    shutil.copytree(ROOT / "firmware/tests", tests,
                    ignore=shutil.ignore_patterns("test_quakenet"))
    if level == 2:  # the given makefile and test file the level 2 starter ships with
        for name in ("Makefile", "test_level2.c"):
            shutil.copy(ROOT / "levels/2/given" / name, tests)
    for part in ("src", "include"):
        shutil.copytree(src / part, tests.parent / part)
    if level == 2 and not (tests.parent / "include/quakenet2.h").is_file():
        shutil.copy(ROOT / "levels/2/given/quakenet2.h", tests.parent / "include/quakenet2.h")
    done = subprocess.run(["make", "-C", str(tests)], capture_output=True, text=True, check=False)
    count = re.findall(r"^\d+ checks, \d+ failed$", done.stdout, re.M)
    text = count[-1] if count else "did not compile or finish: " + done.stderr[-300:]
    return done.returncode == 0 and text.endswith(" checks, 0 failed"), text


def build(src: Path) -> Path:
    sim = src.parent / "target"
    shutil.copytree(src, sim)
    for f in [*sim.glob("src/*.c"), *sim.glob("include/*.h")]:
        text = f.read_text().replace("__arm__", "QN_SIM_ARM").replace(REG_READ, "sim_reg(offset)")
        f.write_text(text)
    exe = sim / "sim"
    subprocess.run(["cc", *CFLAGS, f"-I{ROOT / 'tests/native/zstub'}", f"-I{ROOT / 'trusted/common'}",
                    f"-I{sim / 'include'}",
                    f'-DSTATION_MAIN="{sim / "src/main.c"}"', "-o", str(exe), str(HERE / "sim.c"),
                    str(sim / "src/quakenet.c"), "-lm"], check=True)
    return exe


def network(exe: Path, seed: int, timeout_s: float = 60, level: int = 1,
            bench_fw: Path | None = None, audit: bool = False) -> dict:
    run_dir = event(seed, level)
    truth = cc.load_truth(run_dir / "truth.json")
    drift = gen_resc.drift_from_truth(run_dir / "truth.json")
    nacks = gen_resc.nacks_from_truth(run_dir / "truth.json")
    tx = exe.parent / f"run-{seed}"  # the evidence directory: samples, transmitters, truth
    shutil.copytree(run_dir, tx)

    def station(k: int) -> list[str]:
        boot = gen_resc.BOOT_OFFSET_MS[k]
        z = replay.station_z_ug(run_dir, k)[gen_resc.accel_skip(boot):]
        done = subprocess.run([str(exe), str(k), str(boot), str(drift[k]),
                               str(truth.f5_first_sf), str(truth.f5_skips), str(truth.seconds),
                               str(tx / f"n{k}.radio"), str(truth.f7_cut), str(truth.f7_nacks),
                               str(tx / f"n{k}.others"), str(nacks.get(k, 0))],
                              input="\n".join(map(str, z)), capture_output=True, text=True,
                              timeout=timeout_s, check=False)
        if done.returncode:
            raise RuntimeError(f"S{k} exit status {done.returncode}: {done.stderr[-300:]}")
        return done.stdout.splitlines()

    def on_the_hub() -> dict[int, list[str]]:
        """What each station hears of the others; F4's noise and F7's junk come from n7."""
        said = {k: (tx / f"n{k}.radio.heard").read_text().splitlines() for k in cc.STATIONS}
        return {k: sorted((line for o in cc.STATIONS if o != k for line in said[o]),
                          key=lambda line: float(line.split()[0])) for k in cc.STATIONS}

    # Every station once alone, then again with what the others sent, until that no longer changes.
    # Only a station that mistakes a frame for something else needs more than the second pass.
    heard: dict[int, list[str]] = {k: [] for k in cc.STATIONS}
    with ThreadPoolExecutor(max_workers=JOBS) as pool:
        for _ in range(HUB_PASSES):
            for k in cc.STATIONS:
                (tx / f"n{k}.others").write_text("".join(f"{line}\n" for line in heard[k]))
            rx = [line for part in pool.map(station, cc.STATIONS) for line in part]
            before, heard = heard, on_the_hub()
            if heard == before:
                break
    ours = [line for _t, line in synth.good_events(truth) if " tx " in line or "fault F5" in line
            or "fault F7 cut" in line]
    body = sorted(ours + rx, key=lambda s: int(re.match(r"N7 t=(\d+)", s).group(1)))
    log = exe.parent / f"n7-{seed}.log"
    log.write_text("\n".join([synth.boot(truth), *body]) + "\n")
    doc = cc.judge(log, tx / "truth.json", tx)
    if doc["void"]:
        raise RuntimeError(f"void: {doc['void']['text']}")
    out = {c["id"]: (c["passed"], c["detail"]) for c in doc["checks"]}
    out["detector-bench"] = bench_check(exe, seed, level, bench_fw)
    if audit:
        out["station-audit"] = audit_check(bench_fw if bench_fw is not None else Path(exe).parent,
                                           seed, level)
    return out


def predict(firmware: Path, patch: Path | None, seeds: list[int], level: int = 1,
            audit: bool = False) -> dict:
    """{"native-tests": (ok, detail), seed: {check: (ok, detail)}, ...}"""
    with tempfile.TemporaryDirectory(prefix="qn-sim-") as tmp:
        src = tree(firmware, patch, Path(tmp))
        out: dict = {"native-tests": host_suite(src, level=level)}
        exe = build(src)
        for seed in seeds:
            out[seed] = network(exe, seed, level=level, audit=audit)
        return out


def failed(result: dict, seed: int) -> list[str]:
    return ([] if result["native-tests"][0] else ["native-tests"]) + [
        i for i, (ok, _d) in result[seed].items() if not ok]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--firmware", type=Path, help="default: the level's reference")
    ap.add_argument("--patch", type=Path)
    ap.add_argument("--seed", type=int, action="append")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    seeds = args.seed or [1]
    firmware = args.firmware or (REFERENCE_L2 if args.level == 2 else REFERENCE)
    result = predict(firmware, args.patch, seeds, args.level)
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print("native-tests", *result["native-tests"])
    for seed in seeds:
        print(f"seed {seed}: fails {failed(result, seed) or 'nothing'}")
        for i, (ok, detail) in result[seed].items():
            print(f"  {i}: {'PASS' if ok else 'FAIL'} {detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
