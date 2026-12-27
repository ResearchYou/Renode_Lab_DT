#!/usr/bin/env python3
"""Run inside the pod: build the probe variants, write one .resc per spec, run it, print
one summary line per machine (analyze.py).

  run.py SPEC...     SPEC = label,build,quantum_us|def[,key=value...]
  keys: n (machines, 4) send (sender index, 0) busy serial (1) adv (1) madv mips blk
        late (quantum and settings after the machines) seed idle secs (10)
        ppm=a:b:c:d (SysTick error per machine, as GridSync sets nvic Frequency) wall (150 s)
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import analyze
import sa02_analyze

HERE = Path(__file__).resolve().parent
OUT = Path("/workspace/output")
BUILDS = {  # name: (board, extra cmake arguments)
    **{f"st{hz}": ("stm32f4_disco", ["-DCONFIG_TICKLESS_KERNEL=n",
                                     f"-DCONFIG_SYS_CLOCK_TICKS_PER_SEC={hz}"])
       for hz in (100, 1000, 2000, 10000)},
    "stdef": ("stm32f4_disco", []),
    **{name: ("stm32f4_disco", ["-DCONFIG_UART_INTERRUPT_DRIVEN=y", "-DEXTRA_CFLAGS=-DIN_PIN=12",
                                *extra])
       for name, extra in (("bst", ["-DCONFIG_TICKLESS_KERNEL=n",
                                    "-DCONFIG_SYS_CLOCK_TICKS_PER_SEC=2000"]), ("btl", []))},
    "nrfdef": ("nrf52840dk/nrf52840", []),
}


def boards():
    """Copies of the two Renode platforms; STM32 TIM2 and TIM5 count from 84 MHz as Zephyr assumes."""
    root = Path(shutil.which("renode")).resolve().parent / "platforms"
    cpu = (root / "cpus/stm32f4.repl").read_text()
    for name in ("timer2", "timer5"):
        cpu, n = re.subn(rf"(?ms)^({name}:.*?frequency: )(\d+)", r"\g<1>84000000", cpu, count=1)
        print(f"REPL {name} frequency patched={n}")
    Path("/tmp/probe_stm32f4.repl").write_text(cpu)
    board = (root / "boards/stm32f4_discovery-kit.repl").read_text()
    board = board.replace("platforms/cpus/stm32f4.repl", "/tmp/probe_stm32f4.repl").replace(
        '"/tmp/probe_stm32f4.repl"', '"/tmp/probe_stm32f4.repl"')
    board = board.replace('"./', f'"{root}/boards/')
    Path("/tmp/probe_stm32_board.repl").write_text(board)
    return {"stm32f4_disco": "/tmp/probe_stm32_board.repl",
            "nrf52840dk/nrf52840": "platforms/cpus/nrf52840.repl"}


def build(name):
    board, extra = BUILDS[name]
    elf = Path(f"/tmp/b/{name}/zephyr/zephyr.elf")
    if not elf.exists():
        overlay = HERE / "fw" / ("nrf.overlay" if board.startswith("nrf") else "stm32.overlay")
        cmd = ["west", "build", "-p", "always", "-b", board, "-d", f"/tmp/b/{name}", str(HERE / "fw"),
               "--", f"-DEXTRA_DTC_OVERLAY_FILE={overlay}", *extra]
        res = subprocess.run(cmd, capture_output=True, text=True)
        (OUT / f"build_{name}.log").write_text(res.stdout + res.stderr)
        if res.returncode:
            print(f"BUILD_FAIL {name}\n{(res.stdout + res.stderr)[-3000:]}")
            return None
        conf = Path(f"/tmp/b/{name}/zephyr/.config").read_text()
        keys = re.findall(r"^CONFIG_(?:TICKLESS_KERNEL|SYS_CLOCK_TICKS_PER_SEC)\b.*$|^# CONFIG_TICKLESS_KERNEL .*$",
                          conf, re.M)
        print(f"BUILD_OK {name} {keys}")
    return elf


def resc(d, board, repl, elf, quantum, o):
    nrf = board.startswith("nrf")
    n = int(o.get("n", 4))
    settings = []
    if int(o.get("serial", 1)):
        settings.append("emulation SetGlobalSerialExecution true")
    if quantum != "def":
        settings.append(f'emulation SetGlobalQuantum "00:00:00.{int(quantum):06d}"')
    if "seed" in o:
        settings.append(f"emulation SetSeed {o['seed']}")
    lines = [f"include @{HERE / 'TickProbe.cs'}", "logLevel 3"]
    late = int(o.get("late", 0))
    if not late:
        lines += settings
    in_port, out_port = ("gpio0", "gpio1") if nrf else ("gpioPortC", "gpioPortB")
    for i in range(n + int(o.get("idle", 0))):
        lines += [f'mach create "m{i}"', f"machine LoadPlatformDescription @{repl}"]
        if i >= n:
            lines.append("sysbus.cpu IsHalted true")
            continue
        if not nrf:
            ppm = int(o["ppm"].split(":")[i]) if "ppm" in o else 0
            lines.append(f"sysbus.nvic Frequency {168_000_000 + 168 * ppm}")
        role = (1 if i == int(o.get("send", 0)) else 0) | (2 if int(o.get("busy", 0)) else 0)
        outs = "; ".join(f"{p} -> probe@{p}" for p in range(8))
        lines += [
            f'machine LoadPlatformDescriptionFromString "probe: Miscellaneous.TickProbe @ sysbus 0x70000000 {{ drive -> {in_port}@{o.get("inpin", 0)} }}"',
            f'machine LoadPlatformDescriptionFromString "{out_port}: {{ {outs} }}"',
            f"sysbus LoadELF @{elf}",
            f"sysbus WriteDoubleWord 0x{0x2003F000 if nrf else 0x2001F000:08X} {role}",
            f'sysbus.{"uart0" if nrf else "usart2"} CreateFileBackend @{d}/console{i}.log true',
            f'sysbus.probe LogPath "{d}/pins{i}.log"',
        ]
        if int(o.get("madv", 0)):
            lines.append("machine SetAdvanceImmediately true")
        if "mips" in o:
            lines.append(f"sysbus.cpu PerformanceInMips {o['mips']}")
        if "blk" in o:
            lines.append(f"sysbus.cpu MaximumBlockSize {o['blk']}")
    if not nrf:
        lines.append('emulation CreateUARTHub "bus"')
        for i in range(n):
            lines += [f'mach set "m{i}"', "connector Connect sysbus.usart3 bus"]
    if late:
        lines += settings
    if int(o.get("adv", 1)):
        lines.append("emulation SetGlobalAdvanceImmediately true")
    lines.append(f'python "from Antmicro.Renode.Core import EmulationManager; '
                 f"open('{d}/quantum.txt','w').write(str(EmulationManager.Instance.CurrentEmulation.MasterTimeSource.Quantum))\"")
    lines += [f'emulation RunFor "00:00:{int(o.get("secs", 10)):02d}"', "quit"]
    (d / "run.resc").write_text("\n".join(lines) + "\n")


def main(specs):
    OUT.mkdir(parents=True, exist_ok=True)
    repls = boards()
    began = time.time()
    budget = float(os.environ.get("PROBE_BUDGET_S", "1200"))
    for spec in specs:
        if time.time() - began > budget:
            print(f"SKIPPED {spec} (budget)")
            continue
        label, name, quantum, *kv = spec.split(",")
        o = dict(x.split("=", 1) for x in kv)
        elf = build(name)
        if elf is None:
            continue
        board = BUILDS[name][0]
        d = OUT / label
        d.mkdir(exist_ok=True)
        resc(d, board, repls[board], elf, quantum, o)
        start = time.time()
        with open(d / "renode.log", "w") as log:
            rc = subprocess.run(["timeout", o.get("wall", "150"), "renode", "--disable-xwt", "--console", "--plain",
                                 "-e", f"include @{d}/run.resc"], stdout=log,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
        q = d / "quantum.txt"
        print(f"RUN {label} build={name} q={quantum} {' '.join(kv)} rc={rc} wall={time.time() - start:.1f} "
              f"effective_quantum={q.read_text() if q.exists() else '?'}")
        errors = [x for x in (d / "renode.log").read_text().splitlines()
                  if re.search(r"error|exception|could not|does not provide|no such", x, re.I)]
        for x in errors[:6]:
            print(f"  RENODE_LOG {label}: {x[:220]}")
        analyze.report(label, d)
        if "ppm" in o:
            sa02_analyze.report(label, d, [int(x) for x in o["ppm"].split(":")])
        sys.stdout.flush()
    print("END_POD")


if __name__ == "__main__":
    main(sys.argv[1:])
