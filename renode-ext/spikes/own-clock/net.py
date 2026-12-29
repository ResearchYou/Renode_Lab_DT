#!/usr/bin/env python3
"""N machines that talk over a stock UARTHub: does the result depend on host threads, and what does it cost?
usage: net.py OUT [kind ...]"""
import hashlib, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)

def fly(name, own, serial, n, quantum="0.0001", order=1, synced=False, exact=False):
    d = OUT / name; d.mkdir()
    s = [f'emulation SetGlobalQuantum "{quantum}"', *([f"include @{HERE}/SyncedUARTHub.cs", 'emulation CreateSyncedUARTHub "hub" 200'] if synced else ['emulation CreateUARTHub "hub"'])] + ([f"include @{HERE}/OwnClock.cs"] if own else [])
    for i in range(n)[::order]:
        s += ([f'emulation CreateMachineWithClock "n{i}"', f'mach set "n{i}"'] if own else [f'mach create "n{i}"'])
        s += ["machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
              "sysbus.nvic Frequency 168000000", "sysbus LoadELF @/tmp/c/zephyr/zephyr.elf",
              f"sysbus WriteDoubleWord 0x080FC000 {i}", "connector Connect sysbus.usart3 hub", *(["machine SyncBeforeWrites sysbus.nvic"] if exact else []),
              f"sysbus.usart2 CreateFileBackend @{d}/n{i}.log true"]
    s += [f'emulation SetGlobalQuantum "{quantum}"', f"emulation SetGlobalSerialExecution {str(serial).lower()}",
          "emulation SetGlobalAdvanceImmediately true", 'emulation RunFor "2.3"', *(["hub LateEvents"] if synced else []), "quit", ""]
    (d / "run.resc").write_text("\n".join(s))
    hold = subprocess.Popen(["sleep", "300"], stdout=subprocess.PIPE)
    with open(d / "renode.log", "wb") as f:
        t = time.time()
        rc = subprocess.run(["timeout", "250", "renode", "--disable-xwt", "--plain", "--console", "-e",
                             f"include @{d}/run.resc"], stdin=hold.stdout, stdout=f, stderr=subprocess.STDOUT).returncode
        wall = time.time() - t
    hold.kill()
    r = (d / "renode.log").read_text(errors="replace")
    ends = [re.search(r"END .*", (d / f"n{i}.log").read_text(errors="replace")) for i in range(n)]
    logs = "".join((d / f"n{i}.log").read_text(errors="replace") for i in range(n))
    data = hashlib.md5("".join(re.search(r"data=\w+", e.group()).group() if e else "?" for e in ends).encode()).hexdigest()[:8]
    print(f"{name:26s} n={n} rc={rc} wall={wall:5.1f} late={(re.findall(r'^0x0*([0-9A-F]+)', r, re.M) or ['-'])[-1]} rx={[int(re.search(r'rx=(\d+)', e.group())[1]) if e else -1 for e in ends]} "
          f"data={data} all={hashlib.md5(logs.encode()).hexdigest()[:8]}", flush=True)

b = subprocess.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "/tmp/c", str(HERE / "chat")],
                   cwd="/opt/zephyrproject/zephyr", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
if b.returncode:
    print(b.stdout[-3000:]); sys.exit(1)
KINDS = sys.argv[2:] or ["stock", "own", "synced", "exact"]
for n in (2, 4, 8):
    for kind in KINDS:
        a = dict(own=kind != "stock", synced=kind in ("synced", "exact"), exact=kind == "exact", n=n)
        fly(f"n{n}-{kind}-serial", serial=True, **a)
        for i in range(4):
            fly(f"n{n}-{kind}-parallel{i}", serial=False, **a)
        fly(f"n{n}-{kind}-serial-reversed", serial=True, order=-1, **a)
        fly(f"n{n}-{kind}-serial-q50us", serial=True, quantum="0.00005", **a)
        fly(f"n{n}-{kind}-parallel-q200us", serial=False, quantum="0.0002", **a)
