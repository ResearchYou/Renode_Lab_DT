#!/usr/bin/env python3
"""Inside the pod: write plan.h and a .resc per variant, build, run, print one row per window.

  run.py [VARIANT...]   default: all of VARIANTS
Cases: a output pulses, input idle; b input pulses, output low; c input pulses, output high;
h input held high, output pulses. Driver: s = monitor OnGPIO, f = a Renode Button's Press/Release.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path("/workspace/output")
T0_MS, WIN_MS, PULSES = 200, 100, 10

# pair: (name, what, in (port, pin), out (port, pin))
ST_PAIRS = [
    ("P0", "same number, own vector", ("C", 0), ("B", 0)),
    ("P1", "same number, own vector", ("C", 2), ("B", 2)),
    ("P2", "control: other number", ("C", 2), ("B", 3)),
    ("P3", "same port", ("C", 2), ("C", 3)),
    ("P4", "group 5..9, other number", ("C", 6), ("B", 7)),
    ("P5", "group 10..15, other number", ("C", 11), ("B", 12)),
    ("P6", "group 5..9, same number", ("C", 8), ("B", 8)),
    ("P7", "group 10..15, same number", ("C", 13), ("B", 13)),
]
NRF_PAIRS = [
    ("N1", "same number, port0 in", ("0", 2), ("1", 2)),
    ("N2", "control: other number", ("0", 2), ("1", 3)),
    ("N3", "same port", ("0", 2), ("0", 3)),
    ("N4", "same number, port1 in", ("1", 4), ("0", 4)),
    ("N5", "same number, pin 11", ("0", 11), ("1", 11)),
]
ST_PORTS = "ABC"
# name: (board, pairs, console, extra overlay, repl variant)
VARIANTS = {
    "f4": ("stm32f4_disco", ST_PAIRS, "usart2", None, "stock"),
    "f4cut": ("stm32f4_disco", ST_PAIRS, "usart2", None, "cut"),
    "f4syscfg": ("stm32f4_disco", ST_PAIRS, "usart2", None, "syscfg"),
    "f7": ("stm32f746g_disco", ST_PAIRS, "usart1", None, "stock"),
    "nrf": ("nrf52840dk/nrf52840", NRF_PAIRS, "uart0", None, "stock"),
    "nrfsense": ("nrf52840dk/nrf52840", NRF_PAIRS, "uart0", "sense.overlay", "stock"),
}


def windows(pairs):
    rows = []
    for pair in pairs:
        for both in (0, 1):
            for drv, cases in (("s", "abch"), ("f", "bch")):
                rows += [(pair, case, both, drv) for case in cases]
    return rows


def plan_h(board, rows):
    nrf = board.startswith("nrf")
    names = ["gpio0", "gpio1"] if nrf else [f"gpio{p.lower()}" for p in ST_PORTS]
    idx = (lambda p: int(p)) if nrf else ST_PORTS.index
    body = "".join(f"\t{{{idx(i[0])}, {i[1]}, {idx(o[0])}, {o[1]}, {both}, '{case}'}},\n"
                   for (_, _, i, o), case, both, _ in rows)
    ports = ", ".join(f"DEVICE_DT_GET(DT_NODELABEL({n}))" for n in names)
    return (f"#define PORTS {ports}\n#define T0_MS {T0_MS}\n#define WIN_MS {WIN_MS}\n"
            f"#define PULSES {PULSES}\n"
            "struct win { uint8_t ip, in, op, on, both; char kase; };\n"
            f"static const struct win plan[] = {{\n{body}}};\n")


def events(rows):
    """(virtual ms, row index, level) for every input change."""
    ev = []
    for k, (_, case, _, _) in enumerate(rows):
        t = T0_MS + k * WIN_MS
        if case in "bc":
            for i in range(PULSES):
                ev += [(t + 12 + 8 * i, k, 1), (t + 16 + 8 * i, k, 0)]
        elif case == "h":
            ev += [(t + 6, k, 1), (t + 96, k, 0)]
    return ev


def resc(name, board, repl, elf, console, rows):
    nrf = board.startswith("nrf")
    port = (lambda p: f"gpio{p}") if nrf else (lambda p: f"gpioPort{p}")
    lines = ["logLevel 3", "emulation SetGlobalSerialExecution true", 'mach create "m"',
             f"machine LoadPlatformDescription @{repl}"]
    for p, n in sorted({i for (_, _, i, _), _, _, d in rows if d == "f"}):
        lines.append(f'machine LoadPlatformDescriptionFromString "probe{p}{n}: '
                     f'Miscellaneous.Button @ {port(p)} {n} {{ -> {port(p)}@{n} }}"')
    if board == "stm32f4_disco":  # also the edited copies
        # the platform's SysTick runs from 72 MHz, Zephyr assumes 168 MHz (the scenarios set this)
        lines.append("sysbus.nvic Frequency 168000000")
    lines += [f"sysbus LoadELF @{elf}",
              f"sysbus.{console} CreateFileBackend @{OUT}/{name}.console true"]
    now = 0
    for ms, k, level in events(rows):
        if ms > now:
            d = ms - now
            lines.append(f'emulation RunFor "00:00:{d // 1000:02d}.{d % 1000:03d}000"')
            now = ms
        (p, n), drv = rows[k][0][2], rows[k][3]
        if drv == "s":
            lines.append(f"sysbus.{port(p)} OnGPIO {n} {'true' if level else 'false'}")
        else:
            lines.append(f"sysbus.{port(p)}.probe{p}{n} {'Press' if level else 'Release'}")
    d = T0_MS + len(rows) * WIN_MS + 100 - now
    lines += [f'emulation RunFor "00:00:{d // 1000:02d}.{d % 1000:03d}000"', "quit"]
    return "\n".join(lines) + "\n"


def platform(board, variant):
    root = Path(shutil.which("renode")).resolve().parent / "platforms"
    if board.startswith("nrf"):
        return "platforms/cpus/nrf52840.repl"
    cpu_name = "stm32f746" if "746" in board else "stm32f4"
    top = "boards/stm32f7_discovery-bb.repl" if "746" in board else "boards/stm32f4_discovery-kit.repl"
    if variant == "stock":
        return f"platforms/{top}" if (root / top).exists() else f"platforms/cpus/{cpu_name}.repl"
    if variant == "syscfg":
        return syscfg_copy(root)
    # "cut": a copy of the CPU file in which port B is not wired to EXTI at all
    cpu = (root / "cpus/stm32f4.repl").read_text()
    cpu, n = re.subn(r"(?ms)^(gpioPortB:.*?)^\s*\[0-15\] -> exti@\[0-15\]\n", r"\1", cpu, count=1)
    print(f"REPL cut port B from exti: patched={n}")
    path = Path("/tmp/cut_stm32f4.repl")
    path.write_text(cpu)
    return str(path)


def syscfg_copy(root):
    """The STM32F4 CPU file with the ports wired through STM32_SYSCFG, as stm32f746.repl has them."""
    cpu = (root / "cpus/stm32f4.repl").read_text()
    ports = 0

    def through(m):
        nonlocal ports
        ports += 1
        return f"{m[1]}[0-15] -> syscfg#{'ABCDEFGHIJK'.index(m[2])}@[0-15]"

    cpu = re.sub(r"(?ms)^(gpioPort([A-K]):(?:(?!^\S).)*?)\[0-15\] -> exti@\[0-15\]", through, cpu)
    at = [ln for ln in cpu.splitlines() if "0x40013800" in ln]
    print(f"REPL syscfg: ports rewired={ports}, lines already naming 0x40013800={at}")
    cpu += "\nsyscfg: Miscellaneous.STM32_SYSCFG @ sysbus 0x40013800\n    [0-15] -> exti@[0-15]\n"
    path = Path("/tmp/syscfg_stm32f4.repl")
    path.write_text(cpu)
    return str(path)


def run(name):
    board, pairs, console, overlay, variant = VARIANTS[name]
    rows = windows(pairs)
    gen = Path(f"/tmp/gen/{name}")
    gen.mkdir(parents=True, exist_ok=True)
    (gen / "plan.h").write_text(plan_h(board, rows))
    extra = [f"-DEXTRA_DTC_OVERLAY_FILE={HERE / 'fw' / overlay}"] if overlay else []
    res = subprocess.run(["west", "build", "-p", "always", "-b", board, "-d", f"/tmp/b/{name}",
                          str(HERE / "fw"), "--", f"-DPLAN_DIR={gen}", *extra],
                         capture_output=True, text=True)
    (OUT / f"{name}.build.log").write_text(res.stdout + res.stderr)
    if res.returncode:
        print(f"BUILD_FAIL {name}\n{(res.stdout + res.stderr)[-3000:]}")
        return
    script = OUT / f"{name}.resc"
    script.write_text(resc(name, board, platform(board, variant),
                           f"/tmp/b/{name}/zephyr/zephyr.elf", console, rows))
    res = subprocess.run(["renode", "--disable-xwt", "--console", "--plain", "-e",
                          f"include @{script}"], capture_output=True, text=True, timeout=900,
                         stdin=subprocess.DEVNULL)
    (OUT / f"{name}.renode.log").write_text(res.stdout + res.stderr)
    got = {}
    text = (OUT / f"{name}.console").read_text(errors="replace")
    for m in re.finditer(r"W (\d+) irq=(\d+) high=(\d+) err=(-?\d+)", text):
        got[int(m[1])] = (int(m[2]), int(m[3]), int(m[4]))
    print(f"== {name} {board} windows={len(rows)} reported={len(got)} end={'END' in text}")
    print("variant pair  in    out   trig drv case | driven_edges irq high err")
    for k, ((pid, what, i, o), case, both, drv) in enumerate(rows):
        driven = 0 if case in "ah" else PULSES * (2 if both else 1)
        irq, high, err = got.get(k, ("-", "-", "-"))
        print(f"{name} {pid} P{i[0]}{i[1]} P{o[0]}{o[1]} {'both' if both else 'rise'} {drv} {case}"
              f" | {driven} {irq} {high} {err}  # {what}")
    errs = [ln for ln in (res.stdout + res.stderr).splitlines() if "[ERROR]" in ln or "rror" in ln]
    print("\n".join(errs[:8]))


def cause():
    root = Path(shutil.which("renode")).resolve().parent
    for f in ("cpus/stm32f4.repl", "cpus/stm32f746.repl", "cpus/nrf52840.repl",
              "boards/stm32f4_discovery-kit.repl", "boards/stm32f7_discovery-bb.repl"):
        path = root / "platforms" / f
        if not path.exists():
            print(f"-- {f}: not in the image")
            continue
        block = ""
        for no, line in enumerate(path.read_text().splitlines(), 1):
            if line and not line[0].isspace():
                block = line
            if block.startswith("timer"):
                continue
            if re.search(r"systickFrequency|exti|EXTI|syscfg|gpiote|[Cc]ombin|-> *gpio|Button", line):
                print(f"-- {f}:{no}: [{block.split(':')[0]}] {line.strip()}")
    print("-- sources:", subprocess.run(
        ["sh", "-c", f"find {root} -iname '*EXTI*' -o -iname '*GPIOTE*' -o -iname '*GPIOPort*' | head"],
        capture_output=True, text=True).stdout.split())


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    cause()
    for variant_name in sys.argv[1:] or VARIANTS:
        run(variant_name)
