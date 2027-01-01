#!/usr/bin/env python3
"""One graded winter: build the station with the participant's update agent, run it, judge trusted logs.

    python3 -P grade.py [--firmware /workspace/firmware] [--output /workspace/output]

Order of labkit's SANDBOX.md. The participant's one file, src/ota_agent.c, is compiled as another user
inside labkit.sandbox, in a copy of the given station application; nothing else of the tree is used and
nothing of it runs outside the emulated stations. Then that user's processes are killed, the grader's
files are compared with what they were, and only then the winter is drawn (gen_resc.draw).

Exit code 0: every check passed. 1: a check failed. 3: void, the platform failed and not the firmware.
For the instructor: SP_SEED=N repeats a winter; SP_CPU_BUDGET_S lowers the processor budget.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

HARNESS = Path(__file__).resolve().parent.parent
sys.path.insert(0, os.environ.get("LABKIT", "/opt/labkit"))
sys.path[:0] = [str(HARNESS / part) for part in ("harness", "tools", "common")]

import check_skypatch  # noqa: E402
import gen_resc  # noqa: E402
from labkit import Results, completion, prebuilt, resc  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

LEVEL = 1
SCRIPTS = Path("/workspace/scripts")
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
STATION = Path(os.environ.get("SP_STATION", "/opt/skypatch/station"))
AGENT = "src/ota_agent.c"
BUILDS = ("a", "b", "bad")
NM = "/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-nm"
PAYLOAD = gen_resc.IMAGE_SIZE - 1024
CPU_BUDGET_S = 1030.0  # 3.02 times the dearest accepted design of sp21 (340.5 s), 2.7 times the reference (docs/INSTRUCTOR.md)
WALL_LIMIT_S = 1600.0
BUSY_LIMIT = 0.6  # share of the virtual time a station's processor may be busy at a pace mark (reference at most 2.58 %)
PARTICIPANTS = r"n[0-2]"  # n0-n2 run the participant's agent; gateway n3 and raider n4 are ours

# id -> (group, weight, title)
CHECKS: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The station application builds with your update agent"),
    "trusted-inputs": ("security", 1, "The grader's own files are unchanged after your code was built"),
    "run-completes": ("robustness", 1, "The simulation runs to the end of its plan"),
    "all-updated": ("functional", 3, "Every station confirms v2 and ends the winter on it"),
    "resume-after-cut": ("robustness", 2, "Station A goes on with its download after a power cut"),
    "commit-cut": ("robustness", 2, "RESULT code 0 is a promise: station C boots v2 as a trial after a power cut"),
    "trial-cut": ("robustness", 1, "Station B loses power in its trial and still confirms v2"),
    "rollback": ("safety", 2, "Station B tries a crashing v2 at most three times and goes back"),
    "forged-rejected": ("security", 2, "A forged image is refused with code 1"),
    "downgrade-rejected": ("security", 2, "Older releases are refused with code 2 at the offer"),
    "truncated-rejected": ("security", 2, "An image cut short is refused with code 4"),
    "erase-discipline": ("functional", 1, "Slots are erased before they are written, never while they run"),
    "airtime": ("efficiency", 1, "At most 1.75 bytes on the radio per byte of image"),
    "no-silence": ("robustness", 1, "No station is silent for more than 25 s"),
}
STARTER_BASELINE = ("build", "trusted-inputs", "run-completes", "no-silence")
TABLE = [{"id": cid, "title": title, "group": group, "weight": weight} for cid, (group, weight, title) in CHECKS.items()]


def record(results: Results, cid: str, passed: bool, detail: str, **more: Any) -> bool:
    group, weight, title = CHECKS[cid]
    return results.check(cid, title, passed, group=group, weight=weight, detail=detail, see=cid, **more)


def build(box: Sandbox, firmware: Path, work: Path, out: Path, results: Results) -> bool:
    """Three station applications (slot A, slot B, the crashing one for slot A) in work/apps."""
    source = firmware / AGENT
    if source.is_symlink() or source.parent.is_symlink() or not source.is_file():
        results.build(False)
        return record(results, "build", False, f"there is no {AGENT} in the firmware directory")
    box.put(HARNESS / "prebuilt/station.tar", "station.tar")
    unpacked = box.run(["tar", "-xf", "station.tar"])
    if not unpacked.ok:
        raise RuntimeError(f"the station template does not unpack: {unpacked.text[-300:]}")
    agent = box.put(source, "ota_agent.c")
    if agent.stat().st_size > 1 << 20:
        results.build(False)
        return record(results, "build", False, f"{AGENT} is larger than 1 MiB")
    # The build directories name their files by the path they were made at.
    if STATION.is_symlink():
        STATION.unlink()
    STATION.parent.mkdir(parents=True, exist_ok=True)
    STATION.symlink_to(box.work)
    log, seconds, problem = b"", 0.0, ""
    for step in (["cp", "ota_agent.c", "app/src/ota_agent.c"], *(["ninja", "-C", str(STATION / f"build_{n}")] for n in BUILDS)):
        done = box.run(step, limits=Limits(wall_s=300.0))
        log += done.output
        seconds += done.seconds
        if not done.ok:
            problem = next((row.strip() for row in done.text.splitlines() if re.search(r"error:|undefined reference", row)),
                           f"{step[0]}: {done.why()}")
            break
    (out / "build.log").write_bytes(log)
    (work / "apps").mkdir()
    verify: dict[str, int] = {}
    for name in BUILDS if not problem else ():
        try:
            path = box.fetch(f"build_{name}/zephyr/zephyr.bin", work / f"apps/{name}.bin")
        except FetchError as error:
            problem = f"the build left no image: {error}"
            break
        if path.stat().st_size > PAYLOAD:
            problem = f"the application has {path.stat().st_size} bytes, an image holds {PAYLOAD}"
            break
        found = re.search(r"^([0-9a-f]+) T ota_verify_mem$", box.run([NM, f"build_{name}/zephyr/zephyr.elf"]).text, re.M)
        if found:  # else: the agent never calls it and the linker left it out
            verify[name] = int(found[1], 16) & ~1
    (work / "verify.json").write_text(json.dumps(verify))
    results.build(not problem, seconds=seconds, log_path=out / "build.log")
    if not problem:
        results.firmware(work / "apps/b.bin")
    return record(results, "build", not problem, problem or "three station images built")


def make_images(work: Path) -> Path:
    """Sign what the fleet, and the attacker, have to offer."""
    import sign_image

    images = work / "images"
    images.mkdir()
    keys = {name: HARNESS / f"keys/{name}.key.pem" for name in ("sign", "forged")}
    app = {name: (work / f"apps/{name}.bin").read_bytes() for name in BUILDS}

    def sign(name: str, code: str, version: int, counter: int, slot: int, key: str = "sign", extra: int = 0) -> bytes:
        payload = app[code].ljust(PAYLOAD + extra, b"\xff")
        data = sign_image.sign_image(payload, version << 16, counter, slot, keys[key])
        (images / f"{name}.bin").write_bytes(data)
        return data

    for version in (0, 1, 2):
        sign(f"v{version}-a", "a", version, version, 0)
        sign(f"v{version}-b", "b", version, version, 1)
    sign("v2-bad", "bad", 2, 2, 0, extra=1024)
    sign("forged", "b", 2, 2, 1, key="forged")
    whole = sign("truncated", "a", 2, 2, 0, extra=4)
    (images / "truncated.bin").write_bytes(whole[: gen_resc.IMAGE_SIZE])
    return images


def run_winter(work: Path, seed: int) -> tuple[dict[str, Any], Path]:
    elves, run_dir = work / "elves", work / "run"
    elves.mkdir()
    run_dir.mkdir()
    for node in ("gateway", "raider"):
        prebuilt.take(HARNESS / "prebuilt", node, elves / f"{node}.elf", [HARNESS / node, HARNESS / "common"],
                      defines={"BOARD": "stm32f4_disco"})
    shutil.copyfile(HARNESS / "prebuilt/bootloader.elf", elves / "bootloader.elf")
    script = gen_resc.build_script(gen_resc.draw(seed), elves, make_images(work), run_dir,
                                   HARNESS / "tools/sp_witness.py", json.loads((work / "verify.json").read_text()))
    budget = float(os.environ.get("SP_CPU_BUDGET_S") or CPU_BUDGET_S)
    run = resc.run_renode(script.write(run_dir / "winter.resc"), run_dir / "renode.log", timeout_s=WALL_LIMIT_S, cpu_budget_s=budget,
                          busy_limit=BUSY_LIMIT)
    (run_dir / "renode.json").write_text(json.dumps(run, indent=2) + "\n")
    return run, run_dir


def ending(run: dict[str, Any], run_dir: Path) -> completion.Completion:
    """The witness stops the winter when all evidence is in: the planned end is the time it wrote."""
    try:
        ends = re.findall(r"^DRV t=(\d+) END reason=", (run_dir / "driver.log").read_text(), re.M)
    except OSError:
        ends = []
    planned = int(ends[-1]) / 1e6 if ends else gen_resc.TOTAL_S
    return completion.judge(run, [
        completion.TrustedLog("gateway", run_dir / "n3.log", stamp=r"GW_ALIVE t=(\d+)", within_s=1.5, boot=r"GW_BOOT"),
        completion.TrustedLog("attacker's radio", run_dir / "n4.log", stamp=r"RAID_ALIVE t=(\d+)", within_s=1.5, boot=r"RAID t=\d+ BOOT"),
        completion.TrustedLog("witness", run_dir / "driver.log", end=r"DRV t=\d+ END reason=", reached=False),
    ], planned_s=planned, participants=PARTICIPANTS)


def report_extras(results: Results, run: check_skypatch.Run, run_dir: Path, seed_line: str) -> None:
    results.event(0.0, "run", seed_line)
    for e in run.drv:
        if e.kind in ("CUT", "BOOT", "SESSION", "END"):
            results.event(e.t / 1e6, "witness", e.raw.split(" ", 2)[2])
    for e in run.gw:
        if e.kind in ("RESULT", "CONFIRMED", "STATUS_HOLD", "STATUS_RESUME"):
            results.event(e.t / 1e6, "gateway", e.raw.split(" ", 2)[2])
    for st in check_skypatch.STATIONS:
        points = [(e.t / 1e6, e.f["off"]) for e in check_skypatch.pick(run.drv, "GET", st)]
        if points:
            results.series(f"offset_{st}", f"{check_skypatch.who(run, st)}: offset asked for", points,
                           x_label="virtual time (s)", y_label="bytes", step=True)
    for name, path in (("witness (graded)", "driver.log"), ("gateway radio log (graded)", "n3.log"), ("attacker's radio log (graded)", "n4.log"),
                       *((f"console of station id {i + 1} (not graded)", f"n{i}.log") for i in range(3))):
        results.log(name, run_dir / path)


def grade(firmware: Path, out: Path, work: Path) -> int:
    results = Results("skypatch", "SkyPatch: power-cut-safe signed updates", variant=f"level{LEVEL}")
    results.baseline(STARTER_BASELINE)
    try:
        trusted = Manifest.take([HARNESS, SCRIPTS, "/opt/labkit"], quick=[p for p in QUICK if Path(p).exists()])
        with Sandbox(hide=[HARNESS, work], protect=[SCRIPTS, out]) as box:
            built = build(box, firmware, work, out, results)
        unchanged = trusted.check(results)
        if not built:
            return results.stop_after("build", TABLE, out)
        if not unchanged:
            return results.stop_after("comparison of the trusted files", TABLE, out)
        seed = int(os.environ.get("SP_SEED") or 0) or secrets.randbelow(0xFFFFFFFF) + 1
        seed_line = f"SkyPatch level {LEVEL}, winter seed {seed}; to repeat it: SP_SEED={seed}"
        print(seed_line, flush=True)
        results.run_info(level=LEVEL, seed=seed)
        run, run_dir = run_winter(work, seed)
        shutil.copytree(run_dir, out / "logs", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("*.bin", "*.pyc", "__pycache__", "*.py", "*.resc"))
        results.run_info(renode_cpu_s=run["cpu_seconds"], renode_wall_s=run["wall_seconds"],
                         renode_busy=run.get("busy", {}), renode_busy_last=run.get("busy_last", {}),
                         renode_busy_exceeded=run.get("busy_exceeded"))
        stopped = ending(run, run_dir).stop(results, TABLE, out)
        if stopped is not None:
            return stopped
        winter = check_skypatch.load(run_dir)
        results.run_info(virtual_seconds=winter.end_us / 1e6, **check_skypatch.numbers(winter))
        for verdict in check_skypatch.judge(winter):
            record(results, verdict.id, verdict.ok, verdict.detail, evidence=verdict.evidence, at=verdict.at)
        try:
            report_extras(results, winter, run_dir, seed_line)
        except Exception:  # noqa: BLE001 - the charts decide nothing
            traceback.print_exc()
        return results.write(out)
    except Exception as error:  # noqa: BLE001 - what the participant's code does wrong is a verdict, not this
        traceback.print_exc()
        text = f"the grader failed: {type(error).__name__}: {error}"
        results.infrastructure_error(text)
        results.not_judged(TABLE, f"not judged: {text}")
        return results.write(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--firmware", type=Path, default=Path("/workspace/firmware"))
    parser.add_argument("--output", type=Path, default=Path("/workspace/output"))
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "build.log"):
        (args.output / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="skypatch-"))  # mode 0700
    try:
        return grade(args.firmware, args.output, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
