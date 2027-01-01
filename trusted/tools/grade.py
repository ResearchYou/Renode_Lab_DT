#!/usr/bin/env python3
"""One graded run, in the order of labkit's SANDBOX.md. Exit code 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/tools/grade.py

Build and host suite run as another user; then every process of that user is dead and the grader's
files are compared; then the seed is drawn; then Renode runs. The verdict comes from the log of
VaultFront.cs, the trusted keypad, bolt, battery and store.

Environment, set by the staff and never by the participant's files: PV_SEED replays a draw;
PV_RUN_ANYWAY=1 runs the emulation after a red host suite. That is for the mutant matrix only, never for a
participant's run, and results.json then says run_anyway: true.
"""

from __future__ import annotations

import os
import random
import secrets
import shutil
import sys
import traceback
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HARNESS / part) for part in ("tools", "model", "native")] + [os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402
from vault_plan import EMPTY, Plan  # noqa: E402

FIRMWARE = Path("/workspace/firmware")
LEVEL = int((HARNESS / "level/LEVEL").read_text()) if (HARNESS / "level/LEVEL").is_file() else 1
GIVEN = HARNESS / ("given" if LEVEL == 1 else "level/given")
SEED_TREE = Path("/workspace/firmware_seed")
OUT = Path("/workspace/output")
WORK = Path("/tmp/pinvault")
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
BOARD = "nrf52840dk/nrf52840"
# The share of the virtual time the lock's processor may be busy from the start to a pace mark (labkit 1.10.0).
# The reference is far below it; a loop that never sleeps is stopped at the first mark.
BUSY_LIMIT = 0.6
# Processor seconds of Renode, 3 times the dearest accepted design on this image (slow: 58.0 s at
# level 1, 123.6 s at level 2 in pv13-k19b), up to the next 10 s: 180 and 380 s.
# docs/MEASUREMENTS.md has what the reference needs.
CPU_BUDGET_S = {1: 180.0, 2: 380.0}
WALL_LIMIT_S = 700.0  # above both budgets; a row of a proof pod gets 900 s
NOT_IN_SUITE = {"main.c", "hub.c", "lock.c", *(["journal.c"] if LEVEL == 1 else [])}

SEE = {"answers": "Section 5, Visits", "bolt": "Section 5, Bolt", "lockout": "Section 5, Lock-out", "battery-pull": "Section 5, Battery",
       "constant-time": "Section 5, One time for every PIN", "native-tests": "Section 6",
       "slot-hiding": "Section 5, One time for every PIN", "journal-cuts": "Section 5, Journal", "wear": "Section 5, Wear",
       "tamper": "Section 5, Lid", "pin-change": "Section 5, PIN change"}
HINTS = {
    "answers": "The first line names the entry: which slot, right or wrong, and what came before it.",
    "bolt": "Look at the last OPEN before the time given, and at what the bolt did in the five seconds after it.",
    "lockout": "Count the wrong entries since the last right one, and measure from the entry that started the lock-out.",
    "battery-pull": "At the moment of the answer the power goes. What does the lock still know when it comes back?",
    "constant-time": "Which instructions run only when a digit is right, or only when one is wrong?",
    "slot-hiding": "What does your code do for an empty slot that it does not do for a used one, or leaves out?",
    "journal-cuts": "Look at the store writes just before the cut in the front's log. Where is the newest whole record at that moment, and what does the next boot find?",
    "tamper": "Look at the LID lines before the time given: how long was it open? Then ask what the lock still knows after a cut, and who may clear the mark.",
    "pin-change": "Which PIN does the store say at each moment of the change? And where is the PIN when the page that held it has been erased?",
    "wear": "How many records does a page hold, and how many had been written when it was erased?",
}
JOURNAL_CASES = (" In the journal's cases journal_open stands for the `wrong` it found, plus 1000000 with the mark of a tampering, and pin_now for a PIN. "
                 "cut-9-after-32: 32 records were written, then the power went in the 9th store operation (a word programmed or a page erased).")
PHASES = {
    "visits": ("nurses open the cabinet", ["answers", "bolt", "lockout"]),
    "analyser": ("thief with a logic analyser", ["answers", "constant-time"]),
    "lock-out": ("five wrong entries", ["lockout", "bolt"]),
    "battery": ("battery pulled at every answer", ["battery-pull"]),
    "four-cuts": ("four slips, each with a battery cut", ["battery-pull", "bolt"]),
    "turnover": ("battery pulled at a page turnover", ["journal-cuts"]),
    "tamper": ("the thief opens the lid", ["tamper"]),
    "tamper-turnover": ("lid opened again and again, battery pulled at a turnover", ["tamper"]),
    "change": ("nurses change their PINs", ["pin-change", "bolt"]),
    "pins-turnover": ("changed PINs, battery pulled at a turnover", ["pin-change"]),
    "append": ("battery pulled inside a record", ["journal-cuts"]),
}



def assemble(work: Path) -> Path:
    """The participant's tree with the given files put back in place."""
    source = FIRMWARE if (FIRMWARE / "CMakeLists.txt").is_file() else SEED_TREE
    app = work / "app"
    shutil.copytree(source, app, symlinks=True, ignore=shutil.ignore_patterns("build", ".git"))
    for path in sorted(GIVEN.rglob("*")):
        target = app / path.relative_to(GIVEN)
        if path.is_dir():
            if target.is_symlink() or (target.exists() and not target.is_dir()):
                target.unlink()
            target.mkdir(exist_ok=True)
        else:
            if target.is_symlink() or target.is_file():
                target.unlink()
            elif target.is_dir():
                shutil.rmtree(target)
            shutil.copyfile(path, target)
    return app


def add(results: Results, id_: str, ok: bool, detail: str, **more) -> None:
    group, weight, title = checks.TABLE[id_]
    results.check(id_, title, ok, group=group, weight=weight, detail=detail, **more)


def participant_steps(results: Results, app: Path, cases: list, run_anyway: bool) -> str:
    """Everything that executes participant code outside Renode. Returns the stage that was red, or ''."""
    mine = sorted(f"app/src/{p.name}" for p in (app / "src").glob("*.c") if p.name not in NOT_IN_SUITE)
    with Sandbox(hide=[HARNESS, WORK], protect=[HARNESS.parent / "scripts", OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
        (OUT / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        text = "the firmware built" if ok else next(
            (row.strip() for row in build.text.splitlines() if "error:" in row or "undefined reference" in row), build.why())
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", WORK / "lock.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, text = False, f"the build left no usable ELF: {error}"
        add(results, "build", ok, text)
        if not ok:
            return "build"
        made = build_producer(box, HARNESS / "native/driver.c", mine, given=[GIVEN / "include/vault.h", GIVEN / "include/vault_hub.h"],
                              include=["app/include", "app/src"], cflags=("-std=gnu11", "-O1", "-Wall", f"-DLEVEL={LEVEL}"))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        good = verdict.check(results, "native-tests", checks.TABLE["native-tests"][2], see=SEE["native-tests"],
                             hint="Each line names a case and what your function returned." + (JOURNAL_CASES if LEVEL == 2 else ""))
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n" for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def describe(results: Results, run: checks.Run) -> None:
    """Windows and plots of the report."""
    starts = [t / 1e6 for _, t in run.plan.phases] + [run.plan.end / 1e6]
    for (name, _), start, end in zip(run.plan.phases, starts, starts[1:]):
        what, ids = PHASES[name]
        results.window(what, start, end, checks=ids)
    waits = [s for s in run.seen if s.entry.cycle >= 0 and s.entry.wrong_at != EMPTY and s.answers and s.answers[0][2] >= 0]
    for name, kind in (("no digit right", -1), ("five digits right", 0)):
        points = [(s.t / 1e9, s.answers[0][2]) for s in waits if (s.entry.wrong_at >= 0) == (kind >= 0)]
        if points:
            results.series(f"time-{'five' if kind >= 0 else 'none'}", f"Instructions from the first digit read to the answer: {name}", points,
                           x_label="time (s)", y_label="instructions")
    for t, up in run.lids:
        if up:
            results.event(t / 1e9, "lid", "opened", "info")
    bolt = [(0.0, 0)] + [(t / 1e9, v) for t, v in run.bolt]
    results.series("bolt", "The bolt (1: driven open)", bolt, x_label="time (s)", step=True)
    for s in run.seen:
        if s.entry.cycle < 0:
            pin = ("right" if (s.entry.right if s.right is None else s.right) else "wrong") + (" old PIN of a change" if s.entry.new else " PIN")
            if s.gone:
                continue
            got = checks.NAMES.get(s.answer, "no answer" if s.answer is None else str(s.answer))
            results.event(s.t / 1e9, "keypad", f"slot {s.entry.slot}, {pin}: {got}" + ("" if s.answer == s.want else f", expected {checks.NAMES[s.want]}"),
                          "info" if s.answer == s.want else "error")


def emulate(results: Results, seed: int) -> int | None:
    """Renode, its ending and the checks. An exit code when the run ends early."""
    plan = Plan(seed, LEVEL)
    (WORK / "script.txt").write_text(plan.text(), encoding="ascii")
    script = gen_resc.write_run(WORK / "lock.elf", HARNESS / "model/VaultFront.cs", WORK / "script.txt", plan.end / 1e6, WORK)
    ran = run_renode(script, WORK / "renode.log", timeout_s=WALL_LIMIT_S, cpu_budget_s=CPU_BUDGET_S[LEVEL],
                     args=("--disable-xwt", "--console", "--plain"), hold_stdin=True, busy_limit=BUSY_LIMIT)
    for name in ("front.log", "uart.log", "renode.log"):
        if (WORK / name).is_file():
            shutil.copyfile(WORK / name, OUT / name)
    results.log("What your firmware printed (not graded)", OUT / "uart.log")
    results.log("Keypad, bolt, store and battery", OUT / "front.log")
    results.log("Renode", OUT / "renode.log", tail_lines=60)
    results.run_info(seed=seed, virtual_seconds=plan.end / 1e6, renode_exit=ran["exit_code"],
                     renode_wall_seconds=ran["wall_seconds"], renode_cpu_seconds=ran["cpu_seconds"],
                     renode_busy=ran.get("busy", {}), renode_busy_last=ran.get("busy_last", {}))
    print(f"renode: {ran}")
    # The front logs by its own clock whatever the firmware does: ENTRY, LID and FRESH (OnTick and
    # OnLid, driven by the script's timer) and the closing END line, whose time is the run's
    # reached time (START names the boot). RESULT, BOLT, NV, ERASE and CUT answer the firmware and
    # are left out so it cannot move that time. Only END lies within within_s of the plan: seed 11
    # END 233470000000 ns (233.47 s) vs plan.end/1e6 233.47 s at level 1, and END 574970000000 ns
    # (574.97 s) vs 574.97 s at level 2; both differences 0.0, so 0.01 s admits only the END line.
    # The planned time is the plan's, not the script's: the script runs 0.05 s longer for the front's
    # last tick, and against that end every run was 0.05 s short and void (flight pv09, 183 of 187 rows; the other 4 failed before the run).
    # One machine runs the participant's firmware: pass no participants= (completion.judge names the only
    # machine itself). The planned time is the plan's, not the script's (end_s + 0.05), also with pace marks;
    # only the END line lies within 0.01 s of it.
    ended = completion.judge(ran, [completion.TrustedLog(
        "vault front", WORK / "front.log", boot="START ", stamp=r"(?:ENTRY|LID|FRESH|END) (\d+)(?: |$)",
        within_s=0.01, unit_s=1e-9, reached=False)], planned_s=plan.end / 1e6)
    lines = (WORK / "front.log").read_text(encoding="ascii").splitlines() if ended.complete else []
    if any(line.startswith("FLOOD ") for line in lines):
        ended = completion.Completion("firmware", "the firmware wrote to the hub without end, more than 60000 times", planned_s=ended.planned_s)
    code = ended.stop(results, checks.table(LEVEL), OUT)
    if code is not None:
        return code
    run = checks.read(plan, lines)
    describe(results, run)
    for found in checks.judge(run):
        wrong = {} if found.ok else {"expected": found.expected, "actual": found.actual, "at": found.at, "hint": HINTS[found.id], "see": SEE[found.id]}
        add(results, found.id, found.ok, found.detail, evidence=found.evidence, **wrong)
        for m in found.margins:
            results.metric(f"{found.id}: {m.quantity}", round(m.worst, 4), unit=m.unit, group=checks.TABLE[found.id][0],
                           target=f"{'<=' if m.sense == 'max' else '>='} {m.limit:g}")
    leak_ns = checks.leak(run, 3)
    results.run_info(resets_by_firmware=run.resets, writes_after_cut=run.late,
                     leak_ns=None if leak_ns is None else round(max(map(abs, leak_ns.values())), 1))
    return None


def main() -> int:
    results = Results("pinvault", "PinVault: the lock on a drugs cabinet", variant=f"level-{LEVEL}")
    run_anyway = os.environ.get("PV_RUN_ANYWAY") == "1"
    results.run_info(matrix_only="PV_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else "")
    results.baseline(checks.BASELINE)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html"):
        (OUT / name).unlink(missing_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(mode=0o700)
    table = checks.table(LEVEL)
    try:
        cases = suite.cases(random.SystemRandom(), LEVEL)
        app = assemble(WORK)
        trusted = Manifest.take([HARNESS, HARNESS.parent / "scripts", *[p for p in ["/opt/labkit"] if Path(p).exists()]],
                                quick=[p for p in QUICK if Path(p).exists()])
        if run_anyway:
            results.run_info(run_anyway=True)
        red = participant_steps(results, app, cases, run_anyway)
        if not trusted.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        results.firmware(WORK / "lock.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("PV_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"PV_SEED={seed} (replays this run)")
        code = emulate(results, seed)
        return results.write(OUT) if code is None else code
    except Exception as error:  # noqa: BLE001 - what participant code does wrong is an Outcome, not an exception
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
