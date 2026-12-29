#!/usr/bin/env python3
"""Fly the same firmware on stock Renode CAN and on TimedCAN.  usage: run.py OUT [experiment ...]
EXACT=1 adds the timer hook of ../own-clock (second defect); KINDS="timed" leaves the stock bus out."""
import hashlib, json, os, struct, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
LAB = Path("/tmp/lab"); LAB.mkdir(exist_ok=True)

def platform(kind):
    cpu = Path("/opt/renode/platforms/cpus/stm32f4.repl").read_text()
    if kind == "timed":
        assert "CAN.STMCAN" in cpu
        cpu = cpu.replace("CAN.STMCAN", "CAN.TimedSTMCAN")
    (LAB / f"{kind}-cpu.repl").write_text(cpu)
    (LAB / f"{kind}.repl").write_text(f'using "{LAB}/{kind}-cpu.repl"\n')
    return f"@{LAB}/{kind}.repl"

# node -> (bitrate, [(id, dlc, fill, period_us, count[, phase_us])])
SET = {0: (125000, [(0x100, 8, 0x55, 10000, 20), (0x400, 8, 0x55, 20000, 10)]),
       1: (125000, [(0x200, 4, 0x55, 5000, 40), (0x500, 8, 0x00, 40000, 5)]),
       2: (125000, [(0x300, 8, 0xFF, 20000, 10), (0x600, 2, 0x55, 10000, 20)]),
       3: (125000, [])}
EXP = {  # name: (nodes, run_ms, extra monitor lines after connecting)
    "arb": ({0: (125000, [(0x300, 8, 0x11, 10000, 3)]), 1: (125000, [(0x200, 8, 0x11, 10000, 3)]),
             2: (125000, [(0x100, 8, 0x11, 10000, 3)]), 3: (125000, [])}, 80, []),
    "set": (SET, 260, []),
    "starve": ({0: (125000, [(0x080, 8, 0x11, 0, 60)]), 1: (125000, [(0x400, 8, 0x11, 5000, 12)]),
                2: (125000, [])}, 150, []),
    "rate": ({0: (125000, [(0x100, 8, 0x11, 10000, 20)]), 1: (125000, []), 2: (250000, [])}, 260, []),
    "attack": ({0: (125000, [(0x100, 8, 0xFF, 10000, 40, 400)]), 1: (125000, []),
                2: (125000, [(0x100, 8, 0x00, 10000, 40, 400)]),
                3: (125000, [(0x080, 8, 0x00, 10000, 40)])}, 450, []),
    "alone": ({0: (125000, [(0x100, 8, 0x11, 10000, 20)])}, 260, []),
    "inject": ({0: (125000, [(0x100, 8, 0x11, 10000, 20)]), 1: (125000, [])}, 260, ["bus InjectError 0x100 3"]),
}

(OUT / "experiments.json").write_text(json.dumps(EXP))

def fly(kind, exp, tag="", quantum="0.0001", reverse=False, serial=True):
    nodes, run_ms, extra = EXP[exp]
    d = OUT / f"{exp}-{kind}{tag}"; d.mkdir(exist_ok=True)
    s = [f'emulation SetGlobalQuantum "{quantum}"']
    own = kind == "timed" and not os.environ.get("SHARED_CLOCK")
    if own:
        s += [f"include @{HERE}/OwnClock.cs"]
    if kind == "timed":
        s += [f"include @{HERE}/TimedCAN.cs", 'emulation CreateTimedCANHub "bus"', f"bus TraceTo @{d}/bus.trace"]
    else:
        s += ['emulation CreateCANHub "bus"']
    for n in sorted(nodes, reverse=reverse):
        rate, msgs = nodes[n]
        words = [n, rate, run_ms, len(msgs)] + [w for m in msgs for w in (*m, 0)[:6]]
        s += [*([f'emulation CreateMachineWithClock "n{n}"', f'mach set "n{n}"'] if own else [f'mach create "n{n}"']), f"machine LoadPlatformDescription {platform(kind)}",
              "sysbus.nvic Frequency 168000000", "sysbus LoadELF @/tmp/b/zephyr/zephyr.elf",
              *[f"sysbus WriteDoubleWord {0x080FC000 + 4 * i:#x} {w:#x}" for i, w in enumerate(words)],
              *(["sysbus WriteDoubleWord 0x40006400 0x10000"] if kind == "stock" else []),
              f"sysbus.usart2 CreateFileBackend @{d}/n{n}.log true", "connector Connect sysbus.can1 bus",
              *(["machine SyncBeforeWrites sysbus.nvic"] if own and os.environ.get("EXACT") else [])]
    s += [f'emulation SetGlobalQuantum "{quantum}"', f"emulation SetGlobalSerialExecution {str(serial).lower()}",
          "emulation SetGlobalAdvanceImmediately true"]
    s += [x for x in extra if kind == "timed"]
    s += [f'emulation RunFor "{(run_ms + 40) / 1000}"']
    s += ["bus Frames", "bus ErrorFrames", "bus BusyTime", "bus LateEvents", "bus WorstDeliveryError"] if kind == "timed" else []
    (d / "run.resc").write_text("\n".join(s + ["quit", ""]))
    hold = subprocess.Popen(["sleep", "400"], stdout=subprocess.PIPE)
    t = time.time()
    with open(d / "renode.log", "wb") as f:
        rc = subprocess.run(["timeout", "240", "renode", "--disable-xwt", "--plain", "--console", "-e",
                             f"include @{d}/run.resc"], stdin=hold.stdout, stdout=f, stderr=subprocess.STDOUT).returncode
    hold.kill()
    def md5(p): return hashlib.md5(p.read_bytes()).hexdigest()[:12] if p.exists() else "-"
    print(f"== {d.name} rc={rc} wall={time.time()-t:.1f}s trace={md5(d/'bus.trace')} "
          + " ".join(f"n{n}={md5(d/f'n{n}.log')}" for n in sorted(nodes)), flush=True)

b = subprocess.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "/tmp/b", str(HERE / "node")],
                   cwd="/opt/zephyrproject/zephyr", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
if b.returncode:
    print(b.stdout[-3000:]); sys.exit(1)
for e in sys.argv[2:] or list(EXP):
    for kind in os.environ.get("KINDS", "stock timed").split():
        fly(kind, e)
if len(sys.argv) == 2:
    for q in ("0.00002", "0.0003"):
        for kind in ("stock", "timed"):
            fly(kind, "set", f"-q{q}", q)
    for kind in ("stock", "timed"):
        fly(kind, "set", "-rev", reverse=True)
        for i in range(4):
            fly(kind, "set", f"-par{i}", serial=False)
subprocess.run([sys.executable, str(HERE / "judge.py"), str(OUT)])
