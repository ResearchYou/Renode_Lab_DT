#!/usr/bin/env python3
"""Two or three equal machines, stock clock against own clock.  usage: run.py OUT [name-prefix ...]"""
import hashlib, os, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
RUN_S = 3
ONLY = tuple(sys.argv[2:])

def fly(name, own, quantum="0.0001", serial=True, order=("a", "b"), virtual=RUN_S, exact=False):
    if ONLY and not name.startswith(ONLY):
        return
    d = OUT / name; d.mkdir()
    s = [f'emulation SetGlobalQuantum "{quantum}"'] + ([f"include @{HERE}/OwnClock.cs"] if own else [])
    for n in order:
        s += ([f'emulation CreateMachineWithClock "{n}"', f'mach set "{n}"'] if own else [f'mach create "{n}"'])
        s += ["machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
              "sysbus.nvic Frequency 168000000", "sysbus LoadELF @/tmp/b/zephyr/zephyr.elf",
              *(["machine SyncBeforeWrites sysbus.nvic", "machine SyncBeforeWrites sysbus.timer6"] if exact else []),
              f"sysbus.usart2 CreateFileBackend @{d}/{n}.log true"]
    s += [f'emulation SetGlobalQuantum "{quantum}"', f"emulation SetGlobalSerialExecution {str(serial).lower()}",
          "emulation SetGlobalAdvanceImmediately true", f'emulation RunFor "{virtual}"', "quit", ""]
    (d / "run.resc").write_text("\n".join(s))
    hold = subprocess.Popen(["sleep", "300"], stdout=subprocess.PIPE)
    t = time.time()
    with open(d / "renode.log", "wb") as f:
        rc = subprocess.run(["timeout", "200", "renode", "--disable-xwt", "--plain", "--console", "-e",
                             f"include @{d}/run.resc"], stdin=hold.stdout, stdout=f, stderr=subprocess.STDOUT).returncode
    hold.kill()
    wall = time.time() - t
    for n in order:
        u = (d / f"{n}.log").read_text(errors="replace")
        g = lambda p: (re.findall(p, u) or ["-"])[-1]
        print(f"{name:26s} {n} rc={rc} wall={wall:5.1f} step_ns={g(r'STEP.*min_ns=(.*)'):28s} reads={g(r'reads=([0-9]+)'):6s} "
              f"busy600us={g(r'took_us=([0-9]+)'):5s} oneshot_ns={g(r'synced min_ns=(.*)'):22s} blind_ns={g(r'blind min_ns=(.*)'):20s} polled_uif={g(r'UIF=([0-9])')} last_up_ms={g(r'UP ([0-9]+)'):6s} "
              f"md5={hashlib.md5(u.encode()).hexdigest()[:8]}", flush=True)

b = subprocess.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "/tmp/b", str(HERE / "node")],
                   cwd="/opt/zephyrproject/zephyr", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
if b.returncode:
    print(b.stdout[-3000:]); sys.exit(1)
for own in (False, True):
    k = "own" if own else "stock"
    for q in ("0.00001", "0.0001", "0.001", "0.002"):
        fly(f"{k}-q{q}", own, q)
    fly(f"{k}-one", own, order=("a",))
    fly(f"{k}-reversed", own, order=("b", "a"))
    fly(f"{k}-reversed-q0.002", own, "0.002", order=("b", "a"))
    for i in range(4):
        fly(f"{k}-parallel{i}", own, serial=False)
for q in ("0.00001", "0.00005", "0.0001", "0.001", "0.002"):
    fly(f"exact-q{q}", True, q, exact=True)
