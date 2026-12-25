#!/usr/bin/env python3
"""One Renode run of the probe: gateway and two clients on a switch, gateway and two devices on a UART hub."""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
from labkit.resc import Resc, run_renode  # noqa: E402

HERE = Path(__file__).resolve().parent
F7 = str(HERE / "platform/stm32f7_discovery-bb.repl")
F4 = "stm32f4_discovery-kit.repl"
WORD = 0x080FC000  # a flash word the runner writes: the seed (clients), the unit address (devices)

CAPTURE = """from Antmicro.Renode.Core import EmulationManager

emulation = EmulationManager.Instance.CurrentEmulation
switches = [e for e in emulation.ExternalsManager.Externals if e.GetType().Name == "Switch"]
log = open("{log}", "w")


def on_frame(*args):
    frame = args[-1]
    data = frame.Bytes if hasattr(frame, "Bytes") else frame
    now = emulation.MasterTimeSource.ElapsedVirtualTime
    log.write("%s len=%d %s" % (now, len(data), "".join("%02x" % b for b in data)) + chr(10))
    log.flush()


for switch in switches:
    switch.FrameProcessed += on_frame
"""


def meter(path):
    """Monitor command: append Renode's processor seconds and peak working set."""
    code = (f"import System; p = System.Diagnostics.Process.GetCurrentProcess(); f = open('{path}', 'a'); "
            "f.write(str(p.TotalProcessorTime.TotalSeconds) + ' ' + str(p.PeakWorkingSet64) + chr(10)); f.close()")
    return f'python "{code}"'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--fw", default="/workspace/output/fw")
    ap.add_argument("--gw", default="gw")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--quantum", type=float, default=1e-4)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--timeout", type=float, default=900.0)
    a = ap.parse_args()
    out = Path("/workspace/output") / a.name
    out.mkdir(parents=True, exist_ok=True)
    renode_dir = Path(shutil.which("renode")).resolve().parent
    resc = Resc()
    resc.path_add(str(renode_dir))
    resc.path_add(str(renode_dir / "platforms/boards"))
    net = [("gw", a.gw, None), ("c1", "c1", a.seed), ("c2", "c2", a.seed)]
    for name, elf, word in net:
        resc.mach_create(name)
        resc.platform(F7)
        resc.raw("sysbus.nvic Frequency 216000000")
        resc.load_elf(f"{a.fw}/{elf}.elf")
        if word is not None:
            resc.raw(f"sysbus WriteDoubleWord 0x{WORD:08X} {word}")
        resc.uart_file("usart1", str(out / f"{name}.log"))
    for unit in (1, 2):
        resc.mach_create(f"d{unit}")
        resc.platform(F4)
        resc.raw("sysbus.nvic Frequency 168000000")
        resc.load_elf(f"{a.fw}/dev.elf")
        resc.raw(f"sysbus WriteDoubleWord 0x{WORD:08X} {unit}")
        resc.uart_file("usart2", str(out / f"d{unit}.log"))
    resc.raw('emulation CreateSwitch "switch"')
    for name, _, _ in net:
        resc.mach_set(name)
        resc.raw("connector Connect sysbus.ethernet switch")
    resc.uart_hub("rs485", [("gw", "usart6"), ("d1", "usart3"), ("d2", "usart3")])
    hook = out / "capture.py"
    hook.write_text(CAPTURE.replace("{log}", str(out / "frames.txt")))
    resc.include(str(hook))
    resc.raw("logLevel 3")
    resc.quantum(a.quantum)
    resc.serial_execution()
    resc.lift_realtime_hold()
    resc.raw(meter(out / "meter.txt"))
    resc.run_for(a.seconds)
    resc.raw(meter(out / "meter.txt"))
    resc.finish()
    info = run_renode(resc.write(out / "run.resc"), out / "renode.log", timeout_s=a.timeout)
    (out / "run.json").write_text(json.dumps(info, indent=2) + "\n")
    rows = [line.split() for line in (out / "meter.txt").read_text().splitlines()]
    print(f"COST {a.name} quantum_us={a.quantum * 1e6:.0f} virtual_s={a.seconds} wall_s={info['wall_seconds']} "
          f"cpu_s={info['cpu_seconds']} cpu_s_in_run={float(rows[-1][0]) - float(rows[0][0]):.1f} "
          f"peak_rss_mib={int(rows[-1][1]) / 2**20:.0f} exit={info['exit_code']} end={info['end_reached']}")


if __name__ == "__main__":
    main()
