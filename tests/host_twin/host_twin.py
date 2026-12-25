#!/usr/bin/env python3
"""Run a PLC firmware tree on the host twin and print plc_report.py's verdict.

    host_twin.py TREE [--patch FILE] [--phase MS ...] [--faults full|core] [--as-host] [--keep DIR]
    host_twin.py --mutations [--phase MS ...]

The twin compiles the PLC sources and the trusted field node with gcc and runs them on a
simulated bus (twin.c): a run takes well under a second, so a mutant can be tried at many start
phases before anybody asks for a cluster run. The PLC sources are compiled with __arm__ defined,
as on the target; --as-host leaves it out. What it prints is a prediction, not a run.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
TRUSTED = ROOT / "trusted"
MUTATIONS = TRUSTED / "mutations"
MASKS = {"none": 0x00, "core": 0x02, "full": 0x17}
# start level in mm, storm start in ms, the first two readings after the second outage in 0.01 mg/L
DRAW = (1500, 18_100, 400, 400)
SECONDS = 30.0
CC = ["gcc", "-std=gnu11", "-O1", "-w", "-I", str(HERE / "shim")]

sys.path.insert(0, str(TRUSTED / "tools"))
import plc_report  # noqa: E402


def compile_shared(sources: list[Path], includes: list[Path], out: Path, defines: list[str]) -> None:
    command = [*CC, "-fPIC", "-shared", "-Dmain=machine_main", *defines]
    for include in includes:
        command += ["-I", str(include)]
    subprocess.run([*command, *map(str, sources), "-o", str(out), "-lm"], check=True)


class Bench:
    """The compiled trusted side; one per process, used for any number of firmware trees."""

    def __init__(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="aql-twin-"))
        subprocess.run([*CC, "-rdynamic", str(HERE / "twin.c"), "-o", str(self.dir / "twin"), "-ldl"], check=True)
        node = TRUSTED / "field_node" / "src"
        common = TRUSTED / "common"
        sources = sorted(node.glob("*.c")) + [common / f"{name}.c" for name in
                                              ("mb_crc", "mb_frame", "mb_slave", "plant_model")]
        compile_shared(sources, [node, common], self.dir / "node1.so", ["-ffp-contract=off"])
        for unit in range(2, 6):  # dlopen shares one file's statics: every node needs its own copy
            shutil.copy(self.dir / "node1.so", self.dir / f"node{unit}.so")

    def close(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def plc(self, tree: Path, patches: list[Path] | None = None, as_host: bool = False) -> Path:
        work = Path(tempfile.mkdtemp(prefix="plc-", dir=self.dir))
        shutil.copytree(tree, work / "fw")
        for patch in patches or []:
            subprocess.run(["git", "apply", str(patch.resolve())], cwd=work / "fw", check=True,
                           env={"PATH": "/usr/bin:/bin", "GIT_CEILING_DIRECTORIES": str(work.parent)})
        fw = work / "fw"
        defines = [] if as_host else ["-D__arm__=1", "-DCONFIG_ARM=1"]
        compile_shared(sorted((fw / "src").glob("*.c")), [fw / "include", fw / "src"], work / "plc.so", defines)
        return work / "plc.so"

    def run(self, plc: Path, out: Path, phase_ms: int = 0, faults: str = "full", seconds: float = SECONDS,
            draw: tuple[int, int, int, int] = DRAW) -> Path:
        out.mkdir(parents=True, exist_ok=True)
        nodes = [str(self.dir / f"node{unit}.so") for unit in range(1, 6)]
        subprocess.run([str(self.dir / "twin"), str(plc), *nodes, str(out), str(seconds),
                        hex(MASKS[faults]), str(phase_ms), str(draw[0] | draw[1] << 16), str(draw[2] | draw[3] << 16)], check=True, timeout=120)
        return out

    def verdict(self, plc: Path, phase_ms: int = 0, faults: str = "full", draw: tuple[int, int, int, int] = DRAW) -> list[str]:
        with tempfile.TemporaryDirectory(dir=self.dir) as out:
            return plc_report.report(self.run(plc, Path(out), phase_ms, faults, draw=draw))


def seeded(seed: int) -> dict[str, Any]:
    """What entrypoint.sh draws from AQL_SEED, as arguments of run() and verdict()."""
    return {"phase_ms": seed % 252, "draw": (1440 + seed // 252 % 121, 16_900 + seed // 30_492 % 1701, 10 + seed % 487,
                                      10 + seed // 487 % 487)}


def failed(lines: list[str]) -> set[str]:
    return {text.split()[1] for text in lines if text.startswith("FAIL")}


def base_tree(name: str) -> Path:
    return ROOT / ("firmware" if name.startswith("short_") else "reference/firmware")


def level2_tree(out: Path, *overlays: Path) -> Path:
    """The level 2 starter as docker/Dockerfile puts it together, with `overlays` copied over it."""
    shutil.copytree(ROOT / "firmware", out)
    for overlay in (ROOT / "levels/2/firmware", *overlays):
        shutil.copytree(overlay, out, dirs_exist_ok=True)
    return out


def sweep(bench: Bench, plc: Path, phases: list[int], faults: str = "full") -> dict[int, set[str]]:
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(phases, pool.map(lambda p: failed(bench.verdict(plc, p, faults)), phases)))


def summary(per_phase: dict[int, set[str]]) -> tuple[set[str], set[str]]:
    """(failed at every phase, failed at some phases only)."""
    always = set.intersection(*per_phase.values())
    return always, set.union(*per_phase.values()) - always


def show(ids: set[str]) -> str:
    return ",".join(sorted(ids)) or "-"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tree", type=Path, nargs="?", default=ROOT / "reference/firmware")
    parser.add_argument("--patch", type=Path, action="append", default=[])
    parser.add_argument("--phase", type=int, nargs="+", default=[0])
    parser.add_argument("--seed", type=int, help="one run with what entrypoint.sh draws from this AQL_SEED")
    parser.add_argument("--faults", choices=sorted(MASKS), default="full")
    parser.add_argument("--as-host", action="store_true")
    parser.add_argument("--keep", type=Path, help="leave the logs of the first phase here")
    parser.add_argument("--mutations", action="store_true", help="every patch of trusted/mutations")
    args = parser.parse_args()

    bench = Bench()
    try:
        if args.mutations:
            for patch in sorted(MUTATIONS.glob("*.patch")):
                if patch.stem.startswith(("native_", "build_", "bus_flood")):
                    continue  # stopped before there is a run, or a loop that never sleeps
                plc = bench.plc(base_tree(patch.stem), [patch], args.as_host)
                always, sometimes = summary(sweep(bench, plc, args.phase, args.faults))
                print(f"{patch.stem}: always={show(always)} sometimes={show(sometimes)}", flush=True)
            return 0
        plc = bench.plc(args.tree, args.patch, args.as_host)
        if args.seed is not None:
            lines = bench.verdict(plc, faults=args.faults, **seeded(args.seed))
            print("\n".join(lines))
            return 1 if failed(lines) else 0
        if args.keep:
            bench.run(plc, args.keep, args.phase[0], args.faults)
        if len(args.phase) == 1:
            lines = bench.verdict(plc, args.phase[0], args.faults)
            print("\n".join(lines))
            return 1 if failed(lines) else 0
        always, sometimes = summary(sweep(bench, plc, args.phase, args.faults))
        print(f"{len(args.phase)} phases: always={show(always)} sometimes={show(sometimes)}")
        return 1 if always | sometimes else 0
    finally:
        bench.close()


if __name__ == "__main__":
    raise SystemExit(main())
