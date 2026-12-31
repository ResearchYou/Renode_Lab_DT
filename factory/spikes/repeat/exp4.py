#!/usr/bin/env python3
"""rep1 experiment 4: two bare STM32F4 machines, one UART hub, 1 ms RunFor steps, no Python.

Builds fw once with west in the pod, writes identical run scripts (two machines n0/n1 connected on
usart3 to hub h; console on usart2), runs them N times (optionally 2 at a time with yes under a
1-CPU pod) and saves hashes of n0.log/n1.log.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

PKG = Path("/work/p")
OUT = Path("/workspace/output")
RENODE = "/opt/renode/renode"


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_fw() -> Path:
    build = PKG / "build4"
    env = dict(os.environ)
    env["PATH"] = "/opt/zephyr-venv/bin:/opt/renode:" + env.get("PATH", "")
    proc = subprocess.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", str(build), str(PKG / "fw")],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=300)
    (OUT / "build4.log").write_bytes(proc.stdout)
    if proc.returncode != 0:
        raise RuntimeError("west build failed: " + proc.stdout.decode(errors="replace")[-2000:])
    return build / "zephyr/zephyr.elf"


def script_text(rd: Path, elf: Path, steps: int, step_us: int) -> str:
    lines = []
    for name in ("n0", "n1"):
        lines += [f'mach create "{name}"',
                  "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
                  "sysbus.nvic Frequency 168000000",
                  f"sysbus LoadELF @{elf}",
                  f"sysbus.usart2 CreateFileBackend @{rd / (name + '.log')} true"]
    lines += ['emulation CreateUARTHub "h"', 'mach set "n0"', "connector Connect sysbus.usart3 h",
              'mach set "n1"', "connector Connect sysbus.usart3 h",
              "logLevel 3", 'emulation SetGlobalQuantum "00:00:00.000500"',
              "emulation SetGlobalSerialExecution true", "emulation SetGlobalAdvanceImmediately true"]
    for _ in range(steps):
        lines.append(f'emulation RunFor "00:00:{step_us / 1e6:09.6f}"')
    lines.append("quit")
    return "\n".join(lines) + "\n"


def run_renode(rd: Path, timeout_s: float) -> tuple[int, float, bool]:
    stdout = (rd / "renode_stdout.log").open("wb")
    env = {**os.environ, "MONO_GC_PARAMS": "soft-heap-limit=300m"}
    t0 = time.monotonic()
    proc = subprocess.Popen([RENODE, "--disable-xwt", "--console", "--plain", str(rd / "run.resc")],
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
    ap.add_argument("--runs", type=int, default=24)
    ap.add_argument("--concurrent", type=int, default=2)
    ap.add_argument("--load", type=int, default=1)
    ap.add_argument("--steps", type=int, default=5000)
    ap.add_argument("--step-us", type=int, default=1000)
    ap.add_argument("--timeout", type=float, default=300.0)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    elf = build_fw()
    runs_root = PKG / "runs4"
    if runs_root.exists():
        shutil.rmtree(runs_root)
    runs_root.mkdir(parents=True)
    for i in range(args.runs):
        rd = runs_root / f"run_{i:02d}"
        rd.mkdir()
        (rd / "run.resc").write_text(script_text(rd, elf, args.steps, args.step_us))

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
            for name in ("n0.log", "n1.log"):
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
    log_out = OUT / "logs4"
    if log_out.exists():
        shutil.rmtree(log_out)
    log_out.mkdir(parents=True)
    for i in range(args.runs):
        src = runs_root / f"run_{i:02d}"
        dst = log_out / f"run_{i:02d}"
        dst.mkdir()
        for name in ("n0.log", "n1.log"):
            if (src / name).exists():
                shutil.copy2(src / name, dst / name)
    summary = {"exp": "exp4", "steps": args.steps, "step_us": args.step_us, "runs": args.runs,
               "concurrent": args.concurrent, "load": bool(args.load), "results": results}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())