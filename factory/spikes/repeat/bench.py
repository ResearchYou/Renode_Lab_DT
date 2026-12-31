#!/usr/bin/env python3
"""In-pod bench for w325 / rep1: generate a SkyPatch winter run directory with the image's own
grade.py/gen_resc.py, then run renode N times on copies of the script and hash the evidence logs.

  bench.py --exp exp1|exp2|exp3 --seed 61016 --total-us 40000000 --runs 8 --concurrent 2 --load 1

exp1: witness as generated (hook cuts, 100ms / 5ms witness steps), total_us=40s.
exp2: fixed RunFor step (--step-us), hook cuts disabled.
exp3: no hooks at all (no AddLineHook, watchpoints or CPU hooks); fixed step, cuts at fixed times
      inserted between RunFor commands in the script.
Output: /workspace/output/summary.json and /workspace/output/logs/run_XX/{driver.log,n*.log,flash.txt}.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HARNESS = Path("/workspace/harness")
RENODE = "/opt/renode/renode"
PKG = Path("/work/p")
OUT = Path("/workspace/output")
LOGS = ("driver.log", "n0.log", "n1.log", "n2.log", "n3.log", "n4.log", "flash.txt")


def build_template(seed: int, total_us: int, step_us: int, cuts: str, hooks: str, tag: str,
                   explicit_steps: bool = False, patch: dict | None = None) -> Path:
    sys.path[:0] = [str(HARNESS / p) for p in ("harness", "tools", "common")]
    sys.path.insert(0, "/opt/labkit")
    import grade
    import gen_resc
    from labkit import Results, prebuilt
    from labkit.sandbox import Sandbox

    fw = Path("/workspace/firmware")
    (fw / "src").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PKG / "ref/ota_agent.c", fw / "src/ota_agent.c")
    OUT.mkdir(parents=True, exist_ok=True)
    work = PKG / f"work_{tag}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    work.chmod(0o700)
    results = Results("skypatch", "rep1 bench", variant="level1")
    with Sandbox(hide=[grade.HARNESS, work], protect=[grade.SCRIPTS, OUT]) as box:
        ok = grade.build(box, fw, work, OUT, results)
    if not ok:
        raise RuntimeError("station build failed: " + (OUT / "build.log").read_text(errors="replace")[-2000:])
    images = grade.make_images(work)
    verify = json.loads((work / "verify.json").read_text())
    elves = work / "elves"
    elves.mkdir()
    for node in ("gateway", "raider"):
        prebuilt.take(HARNESS / "prebuilt", node, elves / f"{node}.elf", [HARNESS / node, HARNESS / "common"],
                      defines={"BOARD": "stm32f4_disco"})
    shutil.copyfile(HARNESS / "prebuilt/bootloader.elf", elves / "bootloader.elf")
    rundir = work / "run"
    rundir.mkdir()
    script = gen_resc.build_script(gen_resc.draw(seed), elves, images, rundir, HARNESS / "tools/sp_witness.py", verify)
    script.write(rundir / "winter.resc")

    # ---- variant patches (on the template copy only) ----
    cfg = (rundir / "sp_cfg.py").read_text()
    cfg = re.sub(r"^TOTAL_US = .*$", f"TOTAL_US = {total_us}", cfg, flags=re.M)
    if cuts == "off":
        cfg = re.sub(r"^CUT_A_PCT = .*$", "CUT_A_PCT = 1000", cfg, flags=re.M)
        cfg = re.sub(r"^CUT_B_US = .*$", "CUT_B_US = 1000000000000", cfg, flags=re.M)
        cfg = re.sub(r"^CUT_C_US = .*$", "CUT_C_US = 1000000000000", cfg, flags=re.M)
    (rundir / "sp_cfg.py").write_text(cfg)

    wit = (rundir / "sp_witness.py").read_text()
    patch = patch or {}

    def replace_func(src: str, name: str, new: str) -> str:
        pat = re.compile(rf"^def {name}\(.*?(?=^def |\Z)", re.M | re.S)
        out, count = pat.subn(new, src)
        if count != 1:
            raise RuntimeError(f"witness function {name} not found uniquely ({count})")
        return out

    if patch.get("no_journal"):
        wit = replace_func(wit, "journal", 'def journal(st):\n    return "active=0 pending=255 trial=0 attempts=0 counter=1 jid=0 jprogress=0"\n\n\n')
    if patch.get("no_blank"):
        wit = replace_func(wit, "blank", 'def blank(st, slot):\n    return 1\n\n\n')
    if patch.get("local_now"):
        wit = wit.replace('def now_us(machine):\n    return int(machine.ElapsedVirtualTime.TimeElapsed.TotalSeconds * 1e6 + 0.5)',
                          'def now_us(machine):\n    return int(state["now"])')
        if 'return int(state["now"])' not in wit:
            raise RuntimeError("now_us body not found")
    if patch.get("word_image_in"):
        wit = replace_func(wit, "image_in",
                           'def image_in(st, slot):\n'
                           '    bus = MACHINES[st]["sysbus"]\n'
                           '    size = 1024 + bus.ReadDoubleWord(SLOTS[slot] + 0x14)\n'
                           '    if size > 0x20000:\n'
                           '        return "unknown"\n'
                           '    data = Array.CreateInstance(Byte, int(size))\n'
                           '    for off in range(0, int(size), 4):\n'
                           '        word = bus.ReadDoubleWord(SLOTS[slot] + off)\n'
                           '        for k in range(4):\n'
                           '            pos = off + k\n'
                           '            if pos < int(size):\n'
                           '                data[pos] = (word >> (8 * k)) & 0xFF\n'
                           '    return C.IMAGES.get(digest(data), "unknown")\n\n\n')
        wit = wit.replace("import System\n", "import System\nfrom System import Array, Byte\n", 1)
        if "from System import Array, Byte" not in wit:
            raise RuntimeError("System import line not found")
    if step_us:
        old = "step = 5000 if fine else 100000"
        if old not in wit:
            raise RuntimeError("witness step line not found")
        wit = wit.replace(old, f"step = {step_us}")
    (rundir / "sp_witness.py").write_text(wit)

    resc = rundir / "winter.resc"
    lines = resc.read_text().splitlines()
    if explicit_steps:
        step = step_us or 100000
        out = []
        done = False
        for line in lines:
            if 'sp_witness.run()' in line:
                if done:
                    continue
                done = True
                n = total_us // step
                for i in range(1, n + 1):
                    t = i * step
                    out.append(f'emulation RunFor "00:00:{t / 1e6:09.6f}"')
                continue
            out.append(line)
        if not done:
            raise RuntimeError("sp_witness.run() line not found")
        lines = out
    if patch.get("single_run"):
        out = []
        done = False
        dur = f"00:00:{total_us / 1e6:09.6f}"
        for line in lines:
            if 'sp_witness.run()' in line:
                if done:
                    continue
                done = True
                out.append(f'emulation RunFor "{dur}"')
                continue
            out.append(line)
        if not done:
            raise RuntimeError("sp_witness.run() line not found")
        lines = out
        resc.write_text("\n".join(lines) + "\n")
        return rundir
    if hooks == "none":
        kept = []
        replaced = False
        for line in lines:
            if "AddLineHook" in line:
                continue
            if "sp_witness.setup(" in line:
                continue
            if "sp_witness.dump(" in line:
                continue
            if 'sp_witness.run()' in line:
                if replaced:
                    continue
                replaced = True
                # fixed-step RunFor with cuts at fixed script times (resets at 8 s and 15 s if in range)
                step = step_us or 5000
                rc = 0
                cuts_at = {8_000_000: "n0", 15_000_000: "n1"}
                for i in range(1, total_us // step + 1):
                    t = i * step
                    kept.append(f'emulation RunFor "00:00:{t / 1e6:09.6f}"')
                    if t in cuts_at:
                        kept.append(f'mach set "{cuts_at[t]}"')
                        kept.append("machine Reset")
                continue
            kept.append(line)
        if not replaced:
            raise RuntimeError("sp_witness.run() line not found")
        resc.write_text("\n".join(kept) + "\n")
    elif explicit_steps:
        resc.write_text("\n".join(lines) + "\n")
    return rundir


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


GC_LIMIT: str | None = None


def run_renode(run_dir: Path, timeout_s: float) -> tuple[int, float, bool]:
    resc = run_dir / "winter.resc"
    stdout = (run_dir / "renode_stdout.log").open("wb")
    env = {**os.environ, "LABKIT_END_FILE": str(run_dir / "proof")}
    if GC_LIMIT:
        env["MONO_GC_PARAMS"] = f"soft-heap-limit={GC_LIMIT}"
    t0 = time.monotonic()
    proc = subprocess.Popen([RENODE, "--disable-xwt", "--console", "--plain", str(resc)],
                            stdin=subprocess.PIPE, stdout=stdout, stderr=subprocess.STDOUT,
                            start_new_session=True, env=env)
    timed_out = False
    try:
        rc = proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        rc = 124
    finally:
        if proc.stdin:
            try:
                proc.stdin.close()
            except OSError:
                pass
        stdout.close()
    return rc, time.monotonic() - t0, timed_out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True)
    ap.add_argument("--seed", type=int, default=61016)
    ap.add_argument("--total-us", type=int, required=True)
    ap.add_argument("--step-us", type=int, default=0)
    ap.add_argument("--cuts", choices=("hook", "off"), default="hook")
    ap.add_argument("--hooks", choices=("all", "none"), default="all")
    ap.add_argument("--runs", type=int, required=True)
    ap.add_argument("--concurrent", type=int, default=1)
    ap.add_argument("--load", type=int, default=0)
    ap.add_argument("--timeout", type=float, default=600.0)
    ap.add_argument("--tag", default="")
    ap.add_argument("--gc-limit", default="")
    ap.add_argument("--explicit-steps", action="store_true")
    ap.add_argument("--no-journal", action="store_true")
    ap.add_argument("--no-blank", action="store_true")
    ap.add_argument("--local-now", action="store_true")
    ap.add_argument("--word-image-in", action="store_true")
    ap.add_argument("--single-run", action="store_true")
    args = ap.parse_args()
    global GC_LIMIT
    GC_LIMIT = args.gc_limit or None
    patch = {"no_journal": args.no_journal, "no_blank": args.no_blank, "local_now": args.local_now,
             "word_image_in": args.word_image_in, "single_run": args.single_run}
    tag = args.tag or f"{args.exp}_{args.seed}_{args.total_us}_{args.step_us}_{args.cuts}_{args.hooks}_{args.runs}_{args.concurrent}_{args.load}"
    OUT.mkdir(parents=True, exist_ok=True)
    t_build = time.monotonic()
    template = build_template(args.seed, args.total_us, args.step_us, args.cuts, args.hooks, tag, args.explicit_steps, patch)
    build_seconds = time.monotonic() - t_build
    print(f"built template in {build_seconds:.1f}s: {template}", flush=True)

    runs_root = PKG / f"runs_{tag}"
    if runs_root.exists():
        shutil.rmtree(runs_root)
    runs_root.mkdir(parents=True)
    templates_s = str(template)

    # prepare all run directories first
    for i in range(args.runs):
        rd = runs_root / f"run_{i:02d}"
        shutil.copytree(template, rd)
        resc = rd / "winter.resc"
        resc.write_text(resc.read_text().replace(templates_s, str(rd)))
        # keep elf/image references pointing at the template work dir (read-only shared)

    yes_proc = None
    if args.load:
        yes_proc = subprocess.Popen(["yes"], stdout=subprocess.DEVNULL, start_new_session=True)
    lock = threading.Lock()
    next_idx = [0]
    results: list[dict] = [None] * args.runs  # type: ignore

    def worker():
        while True:
            with lock:
                if next_idx[0] >= args.runs:
                    return
                i = next_idx[0]
                next_idx[0] += 1
            rd = runs_root / f"run_{i:02d}"
            rc, wall, timed_out = run_renode(rd, args.timeout)
            hashes = {}
            for name in LOGS:
                p = rd / name
                hashes[name] = sha(p) if p.exists() else None
            with lock:
                results[i] = {"index": i, "returncode": rc, "wall_seconds": round(wall, 2),
                              "timed_out": timed_out, "hashes": hashes}
            print(f"run {i} rc={rc} wall={wall:.1f}s timeout={timed_out}", flush=True)

    try:
        threads = [threading.Thread(target=worker) for _ in range(args.concurrent)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        if yes_proc is not None:
            try:
                os.killpg(yes_proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            yes_proc.wait()

    # copy evidence logs to /workspace/output/logs
    log_out = OUT / "logs"
    if log_out.exists():
        shutil.rmtree(log_out)
    log_out.mkdir(parents=True)
    for i in range(args.runs):
        src = runs_root / f"run_{i:02d}"
        dst = log_out / f"run_{i:02d}"
        dst.mkdir()
        for name in LOGS:
            if (src / name).exists():
                shutil.copy2(src / name, dst / name)
        if results[i] and results[i]["returncode"] != 0:
            shutil.copy2(src / "renode_stdout.log", dst / "renode_stdout.log")

    summary = {
        "exp": args.exp, "seed": args.seed, "total_us": args.total_us, "step_us": args.step_us,
        "cuts": args.cuts, "hooks": args.hooks, "runs": args.runs, "concurrent": args.concurrent,
        "load": bool(args.load), "build_seconds": round(build_seconds, 2), "completed": True,
        "results": results,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())