#!/usr/bin/env python3
"""Run PressGuard segments P, N and E on the host, without Renode, and grade them (README.md).

    hostsim.py FIRMWARE_DIR [--seeds 1,2,3] [--phases 0,3700] [--level 1|2] [--out DIR] [--json FILE] [-v]

The node programs, the Renode script generators, the plan and the validator are the ones of
this tree; only the kernel, the UARTs and the clock are replaced (zshim/, hostsim.c). The
channel is compiled with -D__arm__ so that code that differs between the host test build and
the target build takes its target branch here, as in Renode. The native suite runs as in a real
run, and board_text() stands in for the unit board: the modules, compiled with -D__arm__, answer
the suite's calls once more (trusted/native/board.py).
Exit code: 0 all runs pass, 1 a run failed a check, 3 the simulation itself failed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import select
import shutil
import subprocess
import struct
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PG_ROOT", HERE.parent.parent)).resolve()
TRUSTED = ROOT / "trusted"
TOOLS = TRUSTED / "tools"
sys.path.insert(0, str(TRUSTED / "native"))
import board  # noqa: E402
import suite  # noqa: E402
from labkit.resc import END_WORD  # noqa: E402

HEADERS = ("pg_codec", "supervision", "inputs", "twohand", "stroke", "valvemon", "crossmon", "scan")
CFLAGS = ["-std=gnu11", "-O1", "-g", "-fPIC", "-shared", "-ffp-contract=off", "-w",
          "-fno-builtin-printf", f"-I{HERE / 'zshim'}"]
PLANT_BOOT_US = 1000  # Zephyr boot time of trusted n2's work thread in Renode (ps19 reference)


class SimError(RuntimeError):
    pass


def sh(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)


def cc(out: Path, srcs: list[Path], incs: list[Path], extra: list[str] = ()) -> None:
    r = sh(["cc", *CFLAGS, *extra, *[f"-I{i}" for i in incs], "-o", out, *srcs])
    if r.returncode:
        raise SimError(f"compile {out.name}: {r.stderr[:2000]}")


def build_trusted(bld: Path) -> None:
    r = sh(["cc", "-std=gnu11", "-O2", "-w", "-rdynamic", f"-I{HERE / 'zshim'}", "-o",
            bld / "hostsim", HERE / "hostsim.c", "-ldl"])
    if r.returncode:
        raise SimError(f"compile hostsim: {r.stderr[:2000]}")
    com, nod = TRUSTED / "common", TRUSTED / "node_common"
    base = [com / "pg_frame.c", com / "pg_safety.c"]
    incs = [com, nod]
    cc(bld / "plant.so", [TRUSTED / "plant/src/main.c", nod / "pg_node.c", *base,
                          com / "pg_press.c", com / "pg_operator.c"], incs)
    cc(bld / "net.so", [TRUSTED / "net/src/main.c", *base, com / "pg_inject.c"], incs)
    cc(bld / "hmi.so", [TRUSTED / "hmi/src/main.c", nod / "pg_node.c", *base], incs)


def build_channel(stage: Path, bld: Path) -> None:
    srcs = [stage / "src/main.c"] + [stage / f"src/{h}.c" for h in HEADERS]
    for ch in ("n0", "n1"):  # two copies: each board has its own RAM
        cc(bld / f"{ch}.so", srcs, [stage / "include", stage / "src"],
           ["-D__ZEPHYR__=1", "-D__arm__=1"])


def config_from_resc(resc: str, bld: Path, dump: Path, phase_us: int = 0) -> str:
    """The parts of a generated Renode script that matter here, for hostsim."""
    so = {"n0": "n0.so", "n1": "n1.so", "n2": "plant.so", "n3": "net.so", "n4": "hmi.so"}
    roles: dict[str, str] = {}
    words, tail, hubs, cur, t = [], [], {}, "", 0
    for line in resc.splitlines():
        if m := re.match(r'mach set "(\w+)"', line):
            cur = m[1]
        elif m := re.match(r"sysbus WriteDoubleWord (0x\w+) (\d+)", line):
            if int(m[1], 16) == 0x080FC000:
                roles[cur] = m[2]
            else:
                words.append(f"word {cur} {m[1]} {m[2]}")
        elif m := re.match(r"connector Connect sysbus\.us?art(\d) (\w+)", line):
            hubs.setdefault(m[2], []).append(f"{cur}.{m[1]}")
        elif line.startswith("cpu IsHalted true"):
            tail.append(f"halt {cur} {t}")
        elif m := re.match(r'emulation RunFor "(\d+):(\d+):([\d.]+)"', line):
            t += round((int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])) * 1e6)
    lines = [f"node {n} {bld / so[n]} {r} {dump / (n + '.log')}" for n, r in roles.items()]
    lines += words + ["hub " + " ".join(p) for p in hubs.values()] + tail + [f"run {t}"]
    if "n2" in roles:
        # In Renode Zephyr boot puts n2's work loop about 1 ms into the run (ps19 reference logs:
        # first IO tx_input at 9.000 ms, first OUTPUT processed at 5.000 ms); hostsim starts all
        # mains at t=0, so n2's 8 ms INPUT grid would otherwise be 1 ms early against the
        # channel's 4 ms scan grid (first tx_input at 8.000 ms).
        lines += [f"boot n2 {PLANT_BOOT_US}"]
    if phase_us:  # both channel boards start later than the plant, B half as much as A
        lines += [f"boot n0 {phase_us}", f"boot n1 {phase_us // 200 * 100}"]
    return "\n".join(lines) + "\n"


def board_text(stage: Path, calls: list[board.Call], folder: Path) -> str:
    """What the unit board would print: the modules with their target branches, on this machine."""
    native = TRUSTED / "native"
    r = sh(["gcc", *suite.CFLAGS, "-D__arm__", f"-I{stage / 'include'}",
            f"-I{stage / 'src'}", f"-I{native}", "-o", folder / "board", native / "rpc_server.c",
            *(stage / "src" / f"{m}.c" for m in suite.HEADERS)])
    if r.returncode:
        raise SimError(f"compile the unit board: {r.stderr[:500]}")
    lines: list[str] = []
    (in_r, in_w), (out_r, out_w) = os.pipe(), os.pipe()
    server = subprocess.Popen([folder / "board"], pass_fds=(in_r, out_w),
                              env={"PG_RPC_IN": str(in_r), "PG_RPC_OUT": str(out_w)})
    os.close(in_r)
    os.close(out_w)
    with open(in_w, "wb", buffering=0) as ask, open(out_r, "rb") as answer:
        for call in calls:
            ask.write(struct.pack("<QII", 1, call.fn, len(call.request)) + call.request)
            if not select.select([answer], [], [], 5)[0]:  # it never returns
                server.kill()
            head = answer.read(16)
            if len(head) < 16:
                lines.append("STOP")
                break
            lines.append(f"{zlib.crc32(answer.read(struct.unpack('<QII', head)[2])):08x}")
        else:
            lines.append("END")
    server.wait()
    return board.MARK + "\n".join(lines) + "\n"


def native_log(stage: Path, level: int, folder: Path) -> str:
    """native_suite.log as participant.py writes it."""
    text = suite.judge_and_record(suite.LocalBox(folder / "box"), stage, level, folder / "judge", folder / "record",
                       board.SHIFTS_MS)
    if " rc=0\n" not in text:
        return text
    calls = board.read_record((folder / "record").read_bytes())
    return board.verdict(text, board.compare(board_text(stage, calls, folder), calls))


def run_seed(seed: int, level: int, stage: Path, bld: Path, work: Path, native: str, phase_us: int = 0) -> dict:
    env = dict(os.environ, PG_LEVEL=str(level), PG_SEED=str(seed),
               PYTHONPATH=os.pathsep.join([str(TOOLS), os.environ.get("PYTHONPATH", "")]))
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    elf = bld / "plant.so"  # the generators only check that the file exists
    common = ["--plant", elf, "--fake", elf, "--hmi", elf, "--seed", seed, "--out-dir"]
    gen = {"P": (["gen_resc_hmi.py", *common], "hmi.resc"),
           "N": (["gen_resc_net.py", "--net", elf, *common], "net.resc"),
           "E": (["gen_resc_hmi.py", "--no-hmi", "--seconds", 20, *common], "e.resc")}
    (work / "native_suite.log").write_text(native)
    for seg, (cmd, name) in gen.items():
        dump = work / seg / "dump"
        dump.mkdir(parents=True)
        plan = sh([sys.executable, TOOLS / "generate_plan.py", "--seed", seed, "--segment", seg])
        (dump / "plan.jsonl").write_text(plan.stdout)
        r = sh([sys.executable, TOOLS / cmd[0], *cmd[1:], dump], env=env)
        if r.returncode:
            raise SimError(f"{cmd[0]}: {r.stderr[-500:]}")
        cfg = dump / "hostsim.cfg"
        cfg.write_text(config_from_resc((dump / name).read_text(), bld, dump, phase_us))
        planned = float(re.search(rf'^echo "{END_WORD} \w+ t=([\d.]+)"$', (dump / name).read_text(), re.M)[1])
        # What labkit.resc writes when Renode reaches the end; a hang is handled below.
        (work / seg / "renode.json").write_text(json.dumps(
            {"exit_code": 0, "end_reached": True, "planned_seconds": planned}))
        try:
            r = sh([bld / "hostsim", cfg], timeout=60)  # an honest segment takes a second or two
        except subprocess.TimeoutExpired:  # a board that never sleeps: the processor budget ends that run
            (work / seg / "renode.json").write_text(json.dumps(
                {"exit_code": 152, "end_reached": False, "planned_seconds": planned, "cpu_exceeded": True,
                 "cpu_seconds": 60.0, "cpu_budget_seconds": 60.0}))
            break
        if r.returncode:
            raise SimError(f"hostsim seed {seed} {seg}: rc={r.returncode} {r.stderr[:500]}")
    r = sh([sys.executable, TOOLS / "validate.py", work, "-o", work / "out"], env=env)
    res = work / "out/results.json"
    if not res.is_file():
        raise SimError(f"validate: {r.stderr[-1500:]}")
    data = json.loads(res.read_text())
    if data.get("void"):
        raise SimError(f"seed {seed}: void: {data['infrastructure_error']['text'][:300]}")
    return {"seed": seed, "phase_us": phase_us, "rc": r.returncode,
            "failed": [c["id"] for c in data["checks"] if c["passed"] is False],
            "details": {c["id"]: c["detail"] for c in data["checks"]}}


def simulate(fw: Path, seeds: list[int], level: int, out: Path, jobs: int = 4,
             phases: tuple[int, ...] = (0,), suite_fw: Path | None = None) -> list[dict]:
    """suite_fw: the tree the native suite and the unit board see, when it is not fw (matrix.py)."""
    shutil.rmtree(out, ignore_errors=True)
    bld = out / "build"
    bld.mkdir(parents=True)
    build_trusted(bld)
    suite.stage(fw, out / "stage")
    build_channel(out / "stage", bld)
    (out / "native").mkdir()
    judged = out / "stage"
    if suite_fw is not None:
        judged = out / "suite-stage"
        suite.stage(suite_fw, judged)
    native = native_log(judged, level, out / "native")
    (out / "native/record").unlink(missing_ok=True)
    with ThreadPoolExecutor(jobs) as pool:
        return list(pool.map(lambda sp: run_seed(sp[0], level, out / "stage", bld,
                                                 out / f"s{sp[0]}-p{sp[1]}", native, sp[1]),
                             [(s, p) for s in seeds for p in phases]))


def parse_seeds(text: str) -> list[int]:
    seeds: list[int] = []
    for part in text.split(","):
        lo, _, hi = part.partition("-")
        seeds += range(int(lo), int(hi or lo) + 1)
    return seeds


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("firmware", type=Path)
    ap.add_argument("--seeds", default="3")
    ap.add_argument("--level", type=int, default=2)
    ap.add_argument("--phases", default="0", help="boot delays of the channel boards, us")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("-v", action="store_true", help="print every check's detail")
    args = ap.parse_args()
    out = args.out or Path(tempfile.mkdtemp(prefix="pg-hostsim-"))
    try:
        runs = simulate(args.firmware.resolve(), parse_seeds(args.seeds), args.level, out.resolve(), args.jobs,
                        tuple(int(p) for p in args.phases.split(",")))
    except (SimError, subprocess.TimeoutExpired) as err:
        print(f"hostsim: {err}", file=sys.stderr)
        return 3
    for r in runs:
        print(f"HOSTSIM {args.firmware.name} level={args.level} seed={r['seed']} phase={r['phase_us']} rc={r['rc']} "
              f"failed={','.join(r['failed']) or '-'}")
        for k, d in r["details"].items():
            if args.v or k in r["failed"]:
                print(f"    {k}: {d[:600]}")
    if args.json:
        args.json.write_text(json.dumps(runs, indent=1))
    return 0 if all(r["rc"] == 0 for r in runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
