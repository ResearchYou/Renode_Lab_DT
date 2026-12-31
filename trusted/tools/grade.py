#!/usr/bin/env python3
"""One graded ColdGate run, in the order of labkit SANDBOX.md.  Exit code 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

The participant's four files are copied into a scratch tree, the given files replace their
copies, and the gateway is built as the participant user through labkit.sandbox.  The host
suite of the pure functions is judged outside that process with labkit.hostjudge.  Every
process of the participant is dead and the trusted files are compared before the seed is
drawn.  Then gen_resc.py writes the plan pages and the Renode script for CG_SEED, Renode runs
under labkit.resc.run_renode with its end marker, labkit.completion decides whether the run
came to its end, and cg_checks.judge reads the four trusted logs.  No check reads a line the
gateway printed.

Environment, set outside the participant's files: CG_SEED replays a draw.  CG_RUN_ANYWAY=1
runs the emulation after a red host suite (mutant packs only; results.run_info says so).
"""
from __future__ import annotations

import os
import random
import re
import secrets
import shutil
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRUSTED = HERE.parent
sys.path[:0] = [str(TRUSTED / "tools"), str(TRUSTED / "model"), str(TRUSTED / "native"),
                os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

WORKSPACE = Path("/workspace")
FIRMWARE = WORKSPACE / "firmware"
SEED_TREE = WORKSPACE / "firmware_seed"
OUT = WORKSPACE / "output"
WORK = Path("/tmp/coldgate")
HARNESS_ROOT = TRUSTED.parent  # /workspace/harness in the image
SCRIPTS = WORKSPACE / "scripts"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
BOARD = "stm32f746g_disco"
# The share of the virtual time the gateway's processor may be busy, from the start to a pace mark.
BUSY_LIMIT = 0.6
# Processor seconds of one run: three times the dearest accepted design on this image, rounded up
# to the next 10 s (level 1: 111.9 s -> 340 s; level 2: 206.4 s -> 620 s, both the reference).
# Both stay below the wall limits, 400 s and 720 s.
CPU_BUDGET_S = {1: 340.0, 2: 620.0}
WALL_LIMIT_S = {1: 400.0, 2: 720.0}
PARTICIPANTS = r"gw"
SCENARIO = "coldgate"
TITLE = "ColdGate: Modbus TCP to RTU gateway"
PARTICIPANT_FILES = ("gateway.c", "mbap.c", "rtu.c", "rtu_rx.h")
GATEWAY_MAC = "020000000002"


def assemble(level: int, work: Path) -> Path:
    """The given application tree with the participant's four files put in src/."""
    app = work / "app"
    shutil.copytree(TRUSTED / "given", app, symlinks=True, ignore=shutil.ignore_patterns("build", ".git"))
    src = app / "src"
    for name in PARTICIPANT_FILES:
        source = FIRMWARE / "src" / name
        if source.is_file():
            (src / name).unlink(missing_ok=True)
            shutil.copyfile(source, src / name)
    return app


def record_finding(results: Results, level: int, found: checks.Finding) -> None:
    group, *weights, title, _reqs = checks.TABLE[found.id]
    weight = weights[level - 1]
    failed = not found.ok
    results.check(
        found.id, title, found.ok, group=group, weight=weight, detail=found.detail,
        expected=found.expected if failed else "",
        actual=found.actual if failed else "",
        at=found.at if failed else None,
        hint=checks.HINTS.get(found.id, "") if failed else "",
        see="SPEC section 3 and 5" if failed else "",
    )


def record_findings(results: Results, findings: dict[str, checks.Finding], level: int) -> None:
    for ident in checks.RUN_CHECKS:
        if checks.TABLE[ident][level] and ident in findings:
            record_finding(results, level, findings[ident])


def record_void(results: Results, level: int, text: str, events: list[str]) -> int:
    results.infrastructure_error(text, events=events[:5])
    results.not_judged(checks.table(level), "not judged: the run could not be judged")
    return 3


def judge_output(out: Path, level: int, output_dir: Path | None = None) -> tuple[int, Results]:
    """Pure mapping of one output directory through cg_checks and the check table: what
    tests/ uses for a twin's output, without the sandbox or Renode."""
    out = Path(out)
    results = Results(SCENARIO, TITLE, variant=f"level-{level}")
    results.baseline(checks.baseline(level))
    results.run_info(matrix_only="")
    target = output_dir if output_dir is not None else out / "graded"
    target.mkdir(parents=True, exist_ok=True)
    problems, findings = checks.judge_output(out, level)
    if problems:
        results.infrastructure_error("; ".join(problems), events=problems[:5])
        results.not_judged(checks.table(level), "not judged: the run could not be judged")
        return results.write(target), results
    record_findings(results, findings, level)
    return results.write(target), results


def emulated_completion(run: dict, work: Path) -> completion.Completion:
    """Judge whether the run came to its end, with the void rules of SPEC section 5."""
    frames_path = work / "frames.txt"
    gw_times = []
    if frames_path.is_file():
        for line in frames_path.read_text(errors="replace").splitlines():
            parts = line.split()
            if len(parts) == 3 and len(parts[2]) >= 24 and parts[2][12:24] == GATEWAY_MAC:
                try:
                    gw_times.append(int(parts[0]))
                except ValueError:
                    pass

    def reached(name: str) -> bool:
        path = work / f"{name}.log"
        if not path.is_file():
            return False
        last = 0
        for line in path.read_text(errors="replace").splitlines():
            m = re.match(r"^(\d+) ", line)
            if m:
                last = max(last, int(m[1]))
        return any(t <= last for t in gw_times)

    trusted = [
        completion.TrustedLog("scada log", work / "scada.log", end=r"\d+ END scada", boot=r"\d+ BOOT ",
                              reached=reached("scada")),
        completion.TrustedLog("panel log", work / "panel.log", end=r"\d+ END panel", boot=r"\d+ BOOT ",
                              reached=reached("panel")),
        completion.TrustedLog("fridge log", work / "fridge.log", end=r"\d+ END fridge", boot=r"\d+ BOOT ",
                              reached=False),
        completion.TrustedLog("rack log", work / "rack.log", end=r"\d+ END rack", boot=r"\d+ BOOT ",
                              reached=False),
    ]
    return completion.judge(run, trusted, participants=PARTICIPANTS)


def emulate(results: Results, level: int, seed: int) -> int | None:
    """Renode, its ending, and the judge.  An exit code when the run ends early."""
    gw = WORK / "fw.elf"
    client = TRUSTED / "prebuilt" / "client.elf"
    device = TRUSTED / "prebuilt" / "device.elf"
    resc = gen_resc.generate(seed, level, WORK, gw_elf=gw, client_elf=client, device_elf=device)
    run = run_renode(resc, WORK / "renode.log", timeout_s=WALL_LIMIT_S[level],
                     cpu_budget_s=CPU_BUDGET_S[level], busy_limit=BUSY_LIMIT)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("scada.log", "panel.log", "fridge.log", "rack.log", "frames.txt", "gw.log",
                 "renode.log", "plan.json", "meter.txt"):
        path = WORK / name
        if path.is_file():
            shutil.copyfile(path, OUT / name)
    for name, label in (("scada.log", "SCADA TCP client log"), ("panel.log", "panel TCP client log"),
                        ("fridge.log", "fridge RTU device log"), ("rack.log", "rack RTU device log"),
                        ("renode.log", "Renode")):
        if (OUT / name).is_file():
            results.log(label, OUT / name, tail_lines=60 if name == "renode.log" else 200)
    results.run_info(seed=seed, level=level, renode_exit=run["exit_code"],
                     renode_wall_seconds=run["wall_seconds"], renode_cpu_seconds=run["cpu_seconds"],
                     renode_busy=run.get("busy", {}), renode_busy_last=run.get("busy_last", {}),
                     renode_busy_exceeded=run.get("busy_exceeded"),
                     renode_cpu_abort=run.get("cpu_abort"))
    print(f"renode: {run}")
    ending = emulated_completion(run, WORK)
    if ending.cause == "firmware":
        results.check("run-completes", checks.TABLE["run-completes"][3], False, group="robustness",
                      detail=ending.text, evidence=ending.evidence,
                      expected="Renode reaches the end of its plan and every trusted log has its END line",
                      actual=ending.text, at=ending.reached_s or [0.0], see="SPEC section 5",
                      hint="Look for a loop that polls a register or the clock, or floods the peer.")
        return results.stop_after("emulated run", checks.table(level), OUT)
    if ending.cause == "platform":
        results.infrastructure_error(ending.text, t=ending.reached_s, events=ending.evidence)
        results.check("run-completes", checks.TABLE["run-completes"][3], None, group="robustness",
                      detail=ending.text)
        results.not_judged(checks.table(level), "not judged: the emulated run did not finish")
        return results.write(OUT)
    problems, findings = checks.judge_output(WORK, level)
    if problems:
        results.infrastructure_error("; ".join(problems), events=problems[:5])
        results.not_judged(checks.table(level), "not judged: the run could not be judged")
        return results.write(OUT)
    results.check("run-completes", checks.TABLE["run-completes"][3], True, group="robustness",
                  detail=ending.text)
    record_findings(results, findings, level)
    return None


def participant_steps(results: Results, level: int, app: Path, cases: list, run_anyway: bool) -> str:
    """Build the gateway and run the host suite as the participant user.  Returns the red stage."""
    with Sandbox(hide=[HARNESS_ROOT, WORK], protect=[SCRIPTS, OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DEXTRA_DTC_OVERLAY_FILE={box.work}/app/app.overlay",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
        (OUT / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        detail = "the gateway built" if ok else next(
            (row.strip() for row in build.text.splitlines()
             if "error:" in row or "undefined reference" in row), build.why())
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", WORK / "fw.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, detail = False, f"the build left no usable ELF: {error}"
                results.build(False, seconds=build.seconds, log_path=OUT / "build.log")
        results.check("build", checks.TABLE["build"][3], ok, group="build", detail=detail)
        if not ok:
            return "build"
        made = build_producer(
            box, HARNESS_ROOT / "trusted" / "native" / "driver.c",
            ["app/src/mbap.c", "app/src/rtu.c"],
            include=["app/include", "app/src"],
            given=[HARNESS_ROOT / "trusted" / "given" / "include" / "mbap.h",
                   HARNESS_ROOT / "trusted" / "given" / "include" / "rtu.h"],
            cflags=("-std=gnu11", "-O1", "-Wall"))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        failed_cases = verdict.failed
        detail = f"{len(cases) - len(failed_cases)} of {len(cases)} cases right"
        if failed_cases:
            detail += "; " + "; ".join(f"{r.id}: {r.detail}" for r in failed_cases[:5])
        good = results.check(
            "native-tests", checks.TABLE["native-tests"][3], verdict.ok, group="build", detail=detail,
            evidence=[f"{r.id}: {r.detail}" for r in failed_cases][:12],
            expected="" if verdict.ok else f"all {len(cases)} cases right",
            actual="" if verdict.ok else detail, at=None if verdict.ok else [0.0],
            hint="Each line names a call and what your function returned; this is the same host "
                 "suite the grader runs.", see="SPEC section 7")
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def main() -> int:
    level = int((HARNESS_ROOT / "level" / "LEVEL").read_text())
    results = Results(SCENARIO, TITLE, variant=f"level-{level}")
    results.baseline(checks.baseline(level))
    run_anyway = os.environ.get("CG_RUN_ANYWAY") == "1"
    results.run_info(matrix_only="CG_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else "")
    if run_anyway:
        print("CG_RUN_ANYWAY=1: a red host suite does not end this run. For mutant matrices only.")
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html"):
        (OUT / name).unlink(missing_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(mode=0o700)
    table = checks.table(level)
    try:
        cases = suite.cases(random.Random(secrets.randbits(64)))
        app = assemble(level, WORK)
        trusted_paths = [p for p in (HARNESS_ROOT, SCRIPTS, "/opt/labkit") if Path(p).exists()]
        quick = [p for p in QUICK if Path(p).exists()]
        manifest = Manifest.take(trusted_paths, quick=quick)
        red = participant_steps(results, level, app, cases, run_anyway)
        if not manifest.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        if (WORK / "fw.elf").is_file():
            results.firmware(WORK / "fw.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("CG_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"CG_SEED={seed} (replays this run)")
        code = emulate(results, level, seed)
        return results.write(OUT) if code is None else code
    except SandboxError as error:
        traceback.print_exc()
        results.infrastructure_error(f"SandboxError: {error}")
        results.not_judged(table, "not judged: the platform could not give a guarantee")
        return results.write(OUT)
    except Exception as error:  # noqa: BLE001 - the grader's own instrument failed
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
