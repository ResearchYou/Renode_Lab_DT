#!/usr/bin/env python3
"""The same stations on a stock UARTHub and on the RS-485 pair.  usage: run.py OUT [experiment ...]"""
import hashlib, re, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
LAB = Path("/tmp/lab"); LAB.mkdir(exist_ok=True)
MASTER, SERVER, MB_CLIENT, MB_SERVER = range(4)
EXP = {  # node: role, address, DE habit, baud, polls
    "right": [(MASTER, 0, 0, 9600, 20), (SERVER, 1, 0, 9600, 0)],
    "early": [(MASTER, 0, 1, 9600, 20), (SERVER, 1, 0, 9600, 0)],
    "earlyserver": [(MASTER, 0, 0, 9600, 20), (SERVER, 1, 1, 9600, 0)],
    "halfserver": [(MASTER, 0, 0, 9600, 20), (SERVER, 1, 3, 9600, 0)],
    "long": [(MASTER, 0, 2, 9600, 20), (SERVER, 1, 0, 9600, 0)],
    "modbus": [(MB_CLIENT, 0, 0, 9600, 20), (MB_SERVER, 1, 0, 9600, 0)],
    "modbus-baud": [(MB_CLIENT, 0, 0, 9600, 20), (MB_SERVER, 1, 0, 19200, 0)],
}

def platform(kind):
    cpu = Path("/opt/renode/platforms/cpus/stm32f4.repl").read_text()
    if kind == "timed":
        a = cpu.index("usart3: UART.STM32_UART"); b = cpu.index("\n\n", a)
        cpu = cpu[:a] + "usart3: UART.TimedSTM32UART @ sysbus <0x40004800, +0x100>\n    -> nvic@39" + cpu[b:]
        a = cpu.index("gpioPortD: GPIOPort"); b = cpu.index("\n\n", a)
        cpu = cpu[:a] + cpu[a:b].replace("[0-15] -> exti@[0-15]", "[0-7, 9-15] -> exti@[0-7, 9-15]\n    8 -> exti@8 | usart3@0") + cpu[b:]
    (LAB / f"{kind}-cpu.repl").write_text(cpu)
    (LAB / f"{kind}.repl").write_text(f'using "{LAB}/{kind}-cpu.repl"\n')
    return f"@{LAB}/{kind}.repl"

def fly(kind, exp, tag="", quantum="0.0001", serial=True):
    d = OUT / f"{exp}-{kind}{tag}"; d.mkdir()
    s = [f'emulation SetGlobalQuantum "{quantum}"', f"include @{HERE}/OwnClock.cs"]
    s += ([f"include @{HERE}/TimedRS485.cs", 'emulation CreateRS485Bus "pair"', f"pair TraceTo @{d}/bus.trace",
           f"pair Latency {int(max(float(quantum), 1e-4) * 1e9)}"] if kind == "timed" else ['emulation CreateUARTHub "pair"'])
    for n, cfg in enumerate(EXP[exp]):
        s += [f'emulation CreateMachineWithClock "n{n}"', f'mach set "n{n}"', f"machine LoadPlatformDescription {platform(kind)}",
              "sysbus.nvic Frequency 168000000", "sysbus LoadELF @/tmp/b/zephyr/zephyr.elf",
              *[f"sysbus WriteDoubleWord {0x080FC000 + 4 * i:#x} {w}" for i, w in enumerate(cfg)],
              f"sysbus.usart2 CreateFileBackend @{d}/n{n}.log true", "connector Connect sysbus.usart3 pair"]
    s += [f'emulation SetGlobalQuantum "{quantum}"', f"emulation SetGlobalSerialExecution {str(serial).lower()}",
          "emulation SetGlobalAdvanceImmediately true", 'emulation RunFor "2.5"']
    s += ["pair LateEvents", "pair Contentions"] if kind == "timed" else []
    (d / "run.resc").write_text("\n".join(s + ["quit", ""]))
    hold = subprocess.Popen(["sleep", "300"], stdout=subprocess.PIPE)
    t = time.time()
    with open(d / "renode.log", "wb") as f:
        rc = subprocess.run(["timeout", "120", "renode", "--disable-xwt", "--plain", "--console", "-e", f"include @{d}/run.resc"],
                            stdin=hold.stdout, stdout=f, stderr=subprocess.STDOUT).returncode
    hold.kill()
    md5 = lambda p: hashlib.md5(p.read_bytes()).hexdigest()[:8] if p.exists() else "-"
    vals = re.findall(r"^0x[0-9A-F]{16}$", (d / "renode.log").read_text(errors="replace"), re.M)
    print(f"== {d.name} rc={rc} wall={time.time()-t:.1f} late/contentions={[int(v, 16) for v in vals]} trace={md5(d/'bus.trace')} "
          f"logs={md5(d/'n0.log')},{md5(d/'n1.log')}")
    for n in range(len(EXP[exp])):
        if not (d / f"n{n}.log").exists():
            print("   no log:", *[l[:200] for l in (d / "renode.log").read_text(errors="replace").splitlines() if "INFO" not in l][-12:], sep="\n   "); break
        for l in (d / f"n{n}.log").read_text(errors="replace").splitlines():
            if re.match("END|BROKEN|INIT", l) or "err" in l.lower():
                print(f"   n{n} {l}"); 
    sys.stdout.flush()

b = subprocess.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "/tmp/b", str(HERE / "node")],
                   cwd="/opt/zephyrproject/zephyr", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
if b.returncode:
    print(b.stdout[-4000:]); sys.exit(1)
for e in sys.argv[2:] or list(EXP):
    for kind in ("stock", "timed"):
        fly(kind, e)
if len(sys.argv) == 2:
    for e in ("right", "early", "modbus"):
        fly("timed", e, "-q20us", "0.00002")
        fly("timed", e, "-parallel", serial=False)
subprocess.run([sys.executable, str(HERE / "judge.py"), str(OUT)])
