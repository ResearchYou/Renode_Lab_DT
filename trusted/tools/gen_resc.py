#!/usr/bin/env python3
"""Write the plan pages and the Renode script of one ColdGate run.

    gen_resc.py --seed 1 --level 1 --out OUT --gw-elf GW.elf [--client-elf C.elf] [--device-elf D.elf]
    python3 -P -m labkit.resc run OUT/run.resc OUT/renode.log --timeout 600 --out OUT/run.json

Five machines (gateway, two TCP clients, two RTU devices), one Ethernet switch, one UART hub,
quantum 100 us, serial execution.  OUT gets plan.json, pages/, run.resc, capture.py and, when the
script runs, scada.log, panel.log, fridge.log, rack.log, gw.log, frames.txt and meter.txt.
The trusted ELFs must keep their symbols (strip --strip-debug at most): Renode finds the vector
table by them, and a fully stripped image boots nothing and still ends with exit 0.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

try:
    from labkit.resc import Resc, mark_token, paced_run
except ImportError:  # a host run of the generator without labkit on PYTHONPATH
    sys.path += ["/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]
    from labkit.resc import Resc, mark_token, paced_run

import plan_page  # noqa: E402
from trusted.model.cg_plan import Plan, draw  # noqa: E402

QUANTUM_S = 0.0001
# Pace marks cut the run into ten slices and write the virtual time into the proof file
# between them, so labkit.completion knows how far a processor-budget stop had come
# even though ColdGate's trusted logs carry only end= lines and no time of their own.
MARKS = 10
EXTRA_S = 0.5              # after the END lines of the nodes
F7 = ROOT / "trusted" / "renode" / "stm32f7_discovery-bb.repl"
NET = ("gw", "scada", "panel")          # STM32F746, usart1 console
BUS = ("fridge", "rack")                # STM32F407, usart2 console
# The gateway is the participant's firmware; only its processor is judged by the busy limit.
BUSY = ("gw",)
# Memory Renode's platform files map that the boards do not have: the F4 has the 256 MiB
# fsmcBank1 at 0x60000000 and two writable ROM banks; the F7 maps fsmcBank1 at 0xC0000000
# (256 MiB, where the discovery board has only 16 MiB SDRAM, unused) and a writable rom at
# 0x1FFF0000.  Nothing is mapped at 0x60000000 on the F7, so a jump there aborts at 0x60000000.
F4_UNREGISTER = ("fsmcBank1", "rom1", "rom2")
F7_UNREGISTER = ("fsmcBank1", "rom")

CAPTURE = """from Antmicro.Renode.Core import EmulationManager

emulation = EmulationManager.Instance.CurrentEmulation
switches = [e for e in emulation.ExternalsManager.Externals if e.GetType().Name == "Switch"]
log = open("{log}", "w")


def on_frame(*args):
    frame = args[-1]
    data = frame.Bytes if hasattr(frame, "Bytes") else frame
    now = int(round(emulation.MasterTimeSource.ElapsedVirtualTime.TotalSeconds * 1000000))
    log.write("%d len=%d %s" % (now, len(data), "".join("%02x" % b for b in data)) + chr(10))
    log.flush()


for switch in switches:
    switch.FrameProcessed += on_frame
"""


def meter(path: Path) -> str:
    """Monitor command: append Renode's processor seconds and peak working set."""
    code = (f"import System; p = System.Diagnostics.Process.GetCurrentProcess(); f = open('{path}', 'a'); "
            "f.write(str(p.TotalProcessorTime.TotalSeconds) + ' ' + str(p.PeakWorkingSet64) + chr(10)); f.close()")
    return f'python "{code}"'


def shares(path: Path) -> str:
    """Monitor command: append every machine's instructions and mips after a slice (proves the shares)."""
    parts = []
    for name in NET + BUS:
        parts.append(f"('{name}', [x for x in e.Machines if x.ToString()=='{name}'][0])")
    code = ("from Antmicro.Renode.Core import EmulationManager; "
            "e=EmulationManager.Instance.CurrentEmulation; "
            "t=e.MasterTimeSource.ElapsedVirtualTime.TotalSeconds; "
            f"f=open('{path}','a'); "
            "f.write('S '+str(t)+' '+' '.join(n+':'+str(int(list(m.SystemBus.GetCPUs())[0].ExecutedInstructions))"
            "+'/'+str(list(m.SystemBus.GetCPUs())[0].PerformanceInMips) for n,m in [" + ",".join(parts) + "])+chr(10)); f.close()")
    return f'python "{code}"'


def write_pages(plan: Plan, out: Path) -> dict[str, Path]:
    (out / "pages").mkdir(parents=True, exist_ok=True)
    paths = {}
    for node, page in plan_page.pages(plan).items():
        paths[node] = out / "pages" / f"{node}.bin"
        paths[node].write_bytes(page)
    return paths


def build_script(plan: Plan, out: Path, gw_elf: Path, client_elf: Path, device_elf: Path,
                 pages: dict[str, Path], renode_dir: Path) -> str:
    script = Resc()
    script.comment(f"ColdGate seed {plan.seed} level {plan.level}, {plan.end_ms / 1000:g} virtual s")
    script.path_add(str(renode_dir))
    for name in NET + BUS:
        script.mach_create(name)
        if name in NET:
            script.platform(str(F7))
            for bank in F7_UNREGISTER:
                script.raw(f"sysbus Unregister sysbus.{bank}")
            script.raw("sysbus.nvic Frequency 216000000")
            script.load_elf(str(gw_elf if name == "gw" else client_elf))
        else:
            script.platform(str(renode_dir / "platforms/boards/stm32f4_discovery-kit.repl"))
            for bank in F4_UNREGISTER:
                script.raw(f"sysbus Unregister sysbus.{bank}")
            script.raw("sysbus.nvic Frequency 168000000")
            script.load_elf(str(device_elf))
        if name in pages:           # the plan of this run, before the first instruction
            script.raw(f"sysbus LoadBinary @{pages[name]} 0x{plan_page.ADDRESS:08X}")
        script.uart_file("usart1" if name in NET else "usart2", str(out / f"{name}.log"))
    script.raw('emulation CreateSwitch "switch"')
    for name in NET:
        script.mach_set(name)
        script.raw("connector Connect sysbus.ethernet switch")
    script.uart_hub("rs485", [("gw", "usart6"), ("fridge", "usart3"), ("rack", "usart3")])
    script.include(str(out / "capture.py"))
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.serial_execution()
    script.lift_realtime_hold()
    script.raw(meter(out / "meter.txt"))
    total = plan.end_ms / 1000 + EXTRA_S
    token = mark_token()
    for line in paced_run(total, marks=MARKS, quantum_s=QUANTUM_S, token=token, busy=BUSY):
        script.raw(line)
        if line.startswith("emulation RunFor"):
            script.raw(shares(out / "meter.txt"))
    script.raw(meter(out / "meter.txt"))
    script.finish(total)
    return script.text()


def generate(seed: int, level: int, out: Path, gw_elf: Path, client_elf: Path, device_elf: Path,
             renode_dir: Path | None = None) -> Path:
    for name, elf in (("gateway", gw_elf), ("client", client_elf), ("device", device_elf)):
        if not elf.is_file():
            raise SystemExit(f"no {name} ELF at {elf}")
    out.mkdir(parents=True, exist_ok=True)
    plan = draw(seed, level)
    (out / "plan.json").write_text(json.dumps(plan.to_dict()) + "\n", encoding="utf-8")
    (out / "capture.py").write_text(CAPTURE.replace("{log}", str(out / "frames.txt")), encoding="utf-8")
    renode_dir = renode_dir or Path(shutil.which("renode") or "/opt/renode/renode").resolve().parent
    resc = out / "run.resc"
    resc.write_text(build_script(plan, out, gw_elf.resolve(), client_elf.resolve(), device_elf.resolve(),
                                 write_pages(plan, out), renode_dir), encoding="utf-8")
    return resc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ColdGate scenario generator (plan pages and .resc).")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--gw-elf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--client-elf", type=Path, help="default: OUT/../fw/client.elf")
    ap.add_argument("--device-elf", type=Path, help="default: OUT/../fw/device.elf")
    a = ap.parse_args(argv)
    out = a.out.resolve()
    print(generate(a.seed, a.level, out, a.gw_elf, a.client_elf or out.parent / "fw" / "client.elf",
                   a.device_elf or out.parent / "fw" / "device.elf"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
