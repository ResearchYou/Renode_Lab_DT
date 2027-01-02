#!/usr/bin/env python3
"""One evaluation in the grading container: build, host suite, two flights (three at level 2), results.

    cd / && python3 -P /workspace/trusted/tools/evaluate.py

Participant code is built and run natively only as another user, in a labkit Sandbox that is
closed (everything of that user killed) before anything of the grader's is written or a seed is
drawn. The application around the three modules is the grader's own copy. The order is that of
the kit's SANDBOX.md.

    QUAD_SEED=n        fly this pair of seeds instead of a fresh one
    QUAD_LEVEL=1|2|3   level of the image (baseline and variant in the results)
    QUAD_FLY_ANYWAY=1  fly although the host suite failed (mutation matrix)
"""

from __future__ import annotations

import json
import os
import random
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRUSTED = HERE.parent
sys.path[:0] = [str(HERE), str(TRUSTED / "native"), "/opt/labkit"]

# Everything of the grader's is imported before participant code runs.
import gen_resc  # noqa: E402
import seed_pair  # noqa: E402
import suite  # noqa: E402
import validate  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

WORKSPACE = TRUSTED.parent
OUT = Path(os.environ.get("QUAD_OUT", WORKSPACE / "output"))
FIRMWARE = Path(os.environ.get("QUAD_FIRMWARE", WORKSPACE / "firmware"))
MODULES = ("fusion", "control", "health")
HIDDEN = [TRUSTED]  # what the participant user must not be able to read; tested before its code runs
SOURCE_LIMIT = 1 << 20
SECONDS = 60
WEST = ("west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "build", "app", "--")
RENODE = "renode"
# Firmware that uses up the processor budget fails when it is less than a quarter of the way, when it was awake for
# more than half of the time, or when it got stuck late in a loop that never sleeps, one of resets for example
# (labkit 1.15.0); otherwise the run is void. A step that never returns does not use it up: the plant goes on to 60 s
# in about 36 s of processor time, and loop-timing and the flight checks fail. The flight is cut into ten slices
# (gen_resc.py) whose busy shares are recorded, not limited: a limit would end the flight of a slow step early and hide
# every check but run-completes, where now its author reads the latency and the flight. The budget is three times the
# dearest accepted design, 36.8 s, up to the next 10 s (docs/MEASUREMENTS.md). The wall clock limit is for a stuck
# platform: void.
RENODE_CPU_S = 120
RENODE_WALL_S = 1500


def given_firmware() -> Path:
    """The application the modules are built into: the image's copy, or the repository's."""
    inside = TRUSTED / "firmware"
    return inside if inside.is_dir() else TRUSTED.parent / "firmware"


def stage_sources(firmware: Path, stage: Path) -> str:
    """The given application with the participant's three modules. Returns what is wrong, or ''."""
    given = given_firmware()
    shutil.copytree(given / "include", stage / "include")
    (stage / "src").mkdir()
    for name in ("CMakeLists.txt", "prj.conf", "src/hub.c", "src/motors.c"):
        shutil.copyfile(given / name, stage / name)
    for module in MODULES:
        name = f"src/{module}.c"
        path = firmware / name
        # Root copies here: a link would hand the compiler, and the build log, any file.
        if path.resolve() != firmware.resolve() / name or not path.is_file():
            return f"{name}: error: the file is missing or is a link"
        if path.stat().st_size > SOURCE_LIMIT:
            return f"{name}: error: the file is larger than 1 MiB"
        shutil.copyfile(path, stage / name)
    return ""


def prepare(firmware: Path, work: Path, *, suite_seed: int | None = None) -> bool:
    """Build and run the host suite as the participant user. Leaves in ``work``: build.log,
    build.rc, build_seconds.txt, suite.json and zephyr.elf. True when the ELF is there."""
    seed = random.SystemRandom().randrange(1, 2**31) if suite_seed is None else suite_seed
    stage = work / "stage"
    stage.mkdir()
    problem = stage_sources(firmware, stage)
    if problem:
        (work / "build.log").write_text(problem + "\n")
        (work / "build.rc").write_text("1\n")
        return False
    with Sandbox(hide=HIDDEN, protect=[OUT], limits=Limits(wall_s=600.0)) as box:
        box.put(stage, "app")
        build = box.run([*WEST, f"-DUSER_CACHE_DIR={box.work}/home/zcache"])
        (work / "build.log").write_bytes(build.output)
        (work / "build_seconds.txt").write_text(f"{build.seconds:.1f}\n")
        ok = build.ok
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", work / "zephyr.elf", magic=b"\x7fELF")
            except FetchError as err:
                ok = False
                with open(work / "build.log", "a") as log:
                    log.write(f"\nerror: the build left no ELF: {err}\n")
        (work / "build.rc").write_text(f"{0 if ok else build.exit_code or 1}\n")
        if not ok:
            return False
        cases, checks = suite.build(seed)
        made = build_producer(box, TRUSTED / "native" / "driver.c", [f"app/src/{m}.c" for m in MODULES],
                              given=sorted((given_firmware() / "include").glob("*.h")), libs=["-lm"])
        answers = judge(box, cases) if made.ok else not_built(cases, made)
    (work / "suite.json").write_text(json.dumps({"seed": seed, "checks": suite.measure(checks, answers)}, indent=1))
    return True


def suite_ok(work: Path) -> bool:
    return all(row["ok"] for row in json.loads((work / "suite.json").read_text())["checks"])


def fly(elf: Path, seed: int, out: Path, baro_jump: bool = False) -> None:
    """One flight on the emulated target; its logs go to ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "seed.txt").write_text(f"{seed}\n")
    resc = gen_resc.write(seed, SECONDS, elf, out, baro_jump=baro_jump)
    ended = run_renode(resc, out / "renode.txt", timeout_s=RENODE_WALL_S, cpu_budget_s=RENODE_CPU_S, renode=RENODE)
    (out / "renode.json").write_text(json.dumps(ended, indent=1) + "\n")


def clean(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "build.log"):
        (out / name).unlink(missing_ok=True)
    if (out / "logs").is_dir() and not (out / "logs").is_symlink():
        shutil.rmtree(out / "logs")


def run(firmware: Path, out: Path, work: Path) -> int:
    quick = [p for p in ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk") if Path(p).exists()]
    watched = [p for p in (TRUSTED, WORKSPACE / "scripts", Path("/opt/labkit")) if p.exists()]
    before = Manifest.take(watched, quick=quick)
    built = prepare(firmware, work)
    if (work / "build.log").is_file():
        shutil.copyfile(work / "build.log", out / "build.log")
    changed = before.changes()
    if changed:
        (work / "changed.txt").write_text("\n".join(changed) + "\n")
    go = built and not changed and (suite_ok(work) or os.environ.get("QUAD_FLY_ANYWAY", "0") == "1")
    if go:
        # Drawn only now: nothing of the participant's is alive to see it.
        given = os.environ.get("QUAD_SEED", "").strip()
        seed = int(given) if given else random.SystemRandom().randrange(1, 2_000_000_000)
        level = int(os.environ.get("QUAD_LEVEL", "1").strip() or "1")
        if level == 2:
            seeds = (seed, seed_pair.second_seed(seed), seed_pair.third_seed(seed))
            print(f"QUAD_SEED={seed} repeats these three flights (seeds {seeds[0]}, {seeds[1]} and {seeds[2]})",
                  flush=True)
        else:
            seeds = (seed, seed_pair.second_seed(seed))
            print(f"QUAD_SEED={seed} repeats these two flights (seeds {seeds[0]} and {seeds[1]})", flush=True)
        (work / "seed.txt").write_text(f"{seed}\n")
        for index, flight_seed in enumerate(seeds, 1):
            print(f"flight {index} of {len(seeds)}, seed {flight_seed}", flush=True)
            flight = work / f"flight{index}"
            fly(work / "zephyr.elf", flight_seed, flight, baro_jump=(level == 2 and index == 3))
            for name in ("plant.csv", "events.log", "uart.txt"):
                if (flight / name).is_file():
                    target = out / "logs" / f"flight{index}"
                    target.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(flight / name, target / name)
    return validate.write_results(work, out)


def main() -> int:
    clean(OUT)
    work = Path(tempfile.mkdtemp(prefix="underdeck-", dir="/run" if os.access("/run", os.W_OK) else None))
    try:
        return run(FIRMWARE, OUT, work)
    except Exception as err:  # noqa: BLE001 - whatever fails here is the grader's, not the participant's
        traceback.print_exc()
        return validate.write_void(OUT, f"the grader stopped: {type(err).__name__}: {err}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
