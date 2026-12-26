#!/usr/bin/env python3
"""Run one seed in the host twin: the trusted clients and devices against a gateway tree, on virtual time.

    twin_run.py --seed 1 --level 1 --gateway accepted/poll_200 --out OUT
    twin_run.py --seeds 1-1000 --level 2 --gateway accepted/poll_200 --out OUT [--jobs 3]

OUT gets plan.json, pages/, scada.log, panel.log, fridge.log, rack.log, gw.log and frames.txt.  The
binary is built once per content of the sources, under OUT/../.twin-build/.  Exit code 0 only when
all four trusted logs end with their END line; 2 when the gateway does not build.  --seeds runs each
seed into OUT/s<seed>, deletes the logs of those that end (1000 level 2 runs would be about 1 GB)
and prints the count and the wall time; --keep keeps them.

A gateway tree is either a whole application (it has a CMakeLists.txt, as trusted/smoke/gw) or the
participant's files alone (src/mbap.c, rtu.c, gateway.c, rtu_rx.h), which are built with given/.
The given src/rs485.c is never compiled here: the twin implements rs485_ on its bus model.
docs/TWIN.md says what the twin models.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import plan_page  # noqa: E402
from trusted.model.cg_plan import draw  # noqa: E402

TWIN = ROOT / "trusted" / "twin"
SHIM = TWIN / "shim"
NODE = ROOT / "trusted" / "node"
GIVEN = ROOT / "given"
CLIENTS, DEVICES = ("scada", "panel"), ("fridge", "rack")
CC = os.environ.get("CC", "gcc")
FLAGS = ["-std=gnu11", "-O1", "-g", "-fno-pie", "-fno-stack-protector", "-U_FORTIFY_SOURCE",
         "-Werror=implicit-function-declaration", "-Werror=int-conversion", "-Werror=incompatible-pointer-types"]
# what a gateway may take from the C library; everything else comes from the shim or from the tree
LIBC = {"memcpy", "memmove", "memset", "memcmp", "memchr", "strlen", "strnlen", "strcmp", "strncmp",
        "strcpy", "strncpy", "strchr", "snprintf", "vsnprintf", "abs", "labs", "__errno_location",
        "__assert_fail"}


class BuildError(Exception):
    pass


def _run(args: list) -> str:
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True)
    if done.returncode:
        raise BuildError(f"{' '.join(str(a) for a in args[:1])} failed:\n{done.stderr}")
    return done.stdout


def _compile(source: Path, obj: Path, includes: list[Path], defines: tuple[str, ...] = ()) -> Path:
    _run([CC, *FLAGS, "-Wall", *[f"-I{i}" for i in includes], *[f"-D{d}" for d in defines], "-c", source,
          "-o", obj])
    return obj


def _symbols(option: str, objects: list[Path]) -> set[str]:
    out = _run(["nm", "-P", option, *objects])
    return {line.split()[0] for line in out.splitlines() if len(line.split()) > 1}


def _seal(objects: list[Path], entry: str, obj: Path) -> Path:
    """One object per machine whose only global name is its main: no machine sees another's."""
    _run(["ld", "-r", "-o", obj, *objects])
    _run(["objcopy", f"--keep-global-symbol={entry}", obj])
    return obj


def gateway_sources(tree: Path) -> tuple[list[Path], list[Path]]:
    """(C files, include directories) of a gateway tree."""
    own = sorted(p for p in (tree / "src").glob("*.c") if p.name != "rs485.c")
    if not own:
        raise BuildError(f"no src/*.c in {tree}")
    if (tree / "CMakeLists.txt").is_file() and (tree / "CMakeLists.txt").read_text() != (
            GIVEN / "CMakeLists.txt").read_text():
        return own, [tree / "src", NODE / "include"]     # an application of its own (the smoke gateway)
    own = [p for p in own if p.name != "main.c"]
    return [GIVEN / "src" / "main.c", *own], [GIVEN / "include", tree / "src"]


def build_into(tree: Path, work: Path) -> Path:
    shim_inc = [SHIM / "include", SHIM, TWIN]
    core = [_compile(SHIM / f"{n}.c", work / f"{n}.o", [*shim_inc, GIVEN / "include"], ())
            for n in ("kernel", "net", "bus")]
    core.append(_compile(TWIN / "twin.c", work / "twin.o", shim_inc))
    node_inc = [TWIN / "node", NODE / "include", NODE / "device" / "src", SHIM / "include"]
    logic = _compile(NODE / "device" / "src" / "dev_logic.c", work / "dev_logic.o", node_inc)
    nodes = []
    for name in CLIENTS:
        obj = _compile(NODE / "client" / "src" / "main.c", work / f"{name}_main.o", node_inc,
                       (f"main={name}_main",))
        nodes.append(_seal([obj], f"{name}_main", work / f"{name}.o"))
    for name in DEVICES:
        obj = _compile(NODE / "device" / "src" / "main.c", work / f"{name}_main.o", node_inc,
                       (f"main={name}_main",))
        nodes.append(_seal([obj, logic], f"{name}_main", work / f"{name}.o"))
    sources, includes = gateway_sources(tree)
    objects = [_compile(s, work / f"gw{i}_{s.stem}.o", [*includes, SHIM / "include"], ("main=gw_main",))
               for i, s in enumerate(sources)]
    _run(["ld", "-r", "-o", work / "gw_all.o", *objects])
    allowed = {s for s in _symbols("--defined-only", core[:3]) if not s.startswith("twin_")} | LIBC
    missing = sorted(_symbols("-u", [work / "gw_all.o"]) - allowed)
    if missing:
        raise BuildError("the gateway uses names the twin does not have (docs/TWIN.md): " + ", ".join(missing))
    gateway = _seal([work / "gw_all.o"], "gw_main", work / "gw.o")
    _run([CC, "-no-pie", "-o", work / "twin", *core, *nodes, gateway])
    return work / "twin"


def build_key(tree: Path) -> str:
    sources, includes = gateway_sources(tree)
    files = [*sources, *TWIN.rglob("*.[ch]"), *NODE.rglob("*.[ch]"), Path(__file__)]
    for directory in includes:
        files += directory.glob("*.h")
    digest = hashlib.sha256()
    for path in sorted(set(files)):
        digest.update(f"{path.name}\0".encode() + path.read_bytes() + b"\0")
    return digest.hexdigest()[:16]


def build(tree: Path, cache: Path) -> Path:
    """The twin binary of a gateway tree, built once per content."""
    tree = tree.resolve()
    target = cache.resolve() / build_key(tree)
    if (target / "twin").is_file():
        return target / "twin"
    cache.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="build-", dir=cache))
    try:
        build_into(tree, work)
        try:
            work.rename(target)
        except OSError:          # another run built the same tree meanwhile
            pass
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return target / "twin"


def run(binary: Path, seed: int, level: int, out: Path, wall_s: float = 120) -> list[str]:
    """One run; returns what went wrong (empty: all four trusted logs end with their END line)."""
    out.mkdir(parents=True, exist_ok=True)
    plan = draw(seed, level)
    (out / "plan.json").write_text(json.dumps(plan.to_dict()) + "\n", encoding="utf-8")
    (out / "pages").mkdir(exist_ok=True)
    for node, page in plan_page.pages(plan).items():
        (out / "pages" / f"{node}.bin").write_bytes(page)
    wrong = []
    try:
        done = subprocess.run([str(binary), str(out), str(out / "pages"), str(plan.end_ms)], capture_output=True,
                              text=True, timeout=wall_s)
        if done.returncode:
            wrong.append(f"twin exit {done.returncode}: {done.stderr.strip()[-300:]}")
    except subprocess.TimeoutExpired:
        wrong.append(f"no end after {wall_s} s of wall time (a loop without a call that waits?)")
    for node in (*CLIENTS, *DEVICES):
        log = out / f"{node}.log"
        lines = log.read_text(errors="replace").splitlines() if log.is_file() else []
        if not lines or not lines[-1].endswith(f" END {node}"):
            wrong.append(f"{node}.log has no END line")
    return wrong


def draws(binary: Path, seeds: range, level: int, out: Path, jobs: int = 3, keep: bool = False) -> dict[int, list[str]]:
    """The seeds that did not end, with what went wrong."""
    def one(seed: int):
        where = out / f"s{seed}"
        wrong = run(binary, seed, level, where)
        if not wrong and not keep:
            shutil.rmtree(where)
        return seed, wrong

    with ThreadPoolExecutor(jobs) as pool:
        return {seed: wrong for seed, wrong in pool.map(one, seeds) if wrong}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run one ColdGate seed in the host twin.")
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument("--seed", type=int)
    which.add_argument("--seeds", help="A-B")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--gateway", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    out = a.out.resolve()
    try:
        binary = build(a.gateway, (out if a.seeds else out.parent) / ".twin-build")
    except BuildError as error:
        print(f"BUILD_FAIL {error}", file=sys.stderr)
        return 2
    if a.seeds:
        first, _, last = a.seeds.partition("-")
        seeds = range(int(first), int(last or first) + 1)
        start = time.monotonic()
        failed = draws(binary, seeds, a.level, out, a.jobs, a.keep)
        for seed, wrong in failed.items():
            print(f"seed {seed}: {'; '.join(wrong)}", file=sys.stderr)
        print(f"level {a.level} seeds={len(seeds)} ended={len(seeds) - len(failed)} "
              f"wall={time.monotonic() - start:.1f} s jobs={a.jobs}")
        return 1 if failed else 0
    wrong = run(binary, a.seed, a.level, out)
    for line in wrong:
        print(f"twin_run: {line}", file=sys.stderr)
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
