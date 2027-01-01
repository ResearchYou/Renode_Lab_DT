#!/usr/bin/env python3
"""Run one StreamGate probe case in Renode (two F746 machines: s and p)."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
from labkit.resc import Resc, run_renode  # noqa: E402

PLATFORM = "/work/p/platform/stm32f7_discovery-bb.repl"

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


def meter(path):
    code = (
        f"import System; p = System.Diagnostics.Process.GetCurrentProcess(); f = open('{path}', 'a'); "
        "f.write(str(p.TotalProcessorTime.TotalSeconds) + ' ' + str(p.PeakWorkingSet64) + chr(10)); "
        "f.close()"
    )
    return f'python "{code}"'


def do_event(resc, action):
    if action == "disconnect_p":
        resc.mach_set("p")
        resc.raw("connector Disconnect sysbus.ethernet switch")
    elif action == "connect_p":
        resc.mach_set("p")
        resc.raw("connector Connect sysbus.ethernet switch")
    elif action == "reset_s":
        resc.mach_set("s")
        resc.raw("machine Reset")
    elif action == "disconnect_s":
        resc.mach_set("s")
        resc.raw("connector Disconnect sysbus.ethernet switch")
    elif action == "connect_s":
        resc.mach_set("s")
        resc.raw("connector Connect sysbus.ethernet switch")
    else:
        raise SystemExit(f"unknown event {action}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--fw-s", required=True)
    ap.add_argument("--fw-p", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--fw-c", default="")
    ap.add_argument("--plan-c", default="")
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--events", default="")
    ap.add_argument("--out", default="/workspace/output")
    ap.add_argument("--cpu-budget", type=float, required=True)
    ap.add_argument("--timeout", type=float, required=True)
    a = ap.parse_args()
    out = Path(a.out) / a.name
    out.mkdir(parents=True, exist_ok=True)
    events = []
    for item in a.events.split(";"):
        if item.strip():
            t, act = item.split(":")
            events.append((float(t), act.strip()))
    events.sort()
    resc = Resc()
    machines = [("s", a.fw_s), ("p", a.fw_p)]
    if a.fw_c:
        machines.append(("c", a.fw_c))
    for m, fw in machines:
        resc.mach_create(m)
        resc.platform(PLATFORM)
        resc.raw("sysbus.nvic Frequency 216000000")
        resc.load_elf(f"{fw}/zephyr/zephyr.elf")
        resc.uart_file("usart1", str(out / f"{m}.log"))
        if m == "p":
            resc.raw(f"sysbus LoadBinary @{a.plan} 0x080C0000")
        if m == "c":
            resc.raw(f"sysbus LoadBinary @{a.plan_c} 0x080C0000")
    resc.mach_set("s")
    resc.raw(f'macro reset "sysbus LoadELF @{a.fw_s}/zephyr/zephyr.elf; sysbus.nvic Frequency 216000000"')
    resc.raw('emulation CreateSwitch "switch"')
    for m, _ in machines:
        resc.mach_set(m)
        resc.raw("connector Connect sysbus.ethernet switch")
    hook = out / "capture.py"
    hook.write_text(CAPTURE.replace("{log}", str(out / "frames.txt")))
    resc.include(str(hook))
    resc.quantum(1e-4)
    resc.serial_execution()
    resc.lift_realtime_hold()
    resc.raw(meter(out / "cpu.txt"))
    prev = 0.0
    for t, act in events:
        if t > prev:
            resc.run_for(t - prev)
            resc.raw(meter(out / "cpu.txt"))
        do_event(resc, act)
        prev = t
    if a.duration > prev:
        resc.run_for(a.duration - prev)
        resc.raw(meter(out / "cpu.txt"))
    resc.finish()
    info = run_renode(resc.write(out / "run.resc"), out / "renode.log", timeout_s=a.timeout,
                      cpu_budget_s=a.cpu_budget)
    (out / "run.json").write_text(json.dumps(info, indent=2) + "\n")
    cpu = out / "cpu.txt"
    samples = [l.split() for l in cpu.read_text().splitlines()] if cpu.exists() else []
    rows = [float(s[0]) for s in samples]
    peak = max((int(s[1]) for s in samples), default=0)
    print(f"RESULT {a.name} end_reached={info['end_reached']} cpu_s={info['cpu_seconds']} "
          f"wall_s={info['wall_seconds']} cpu_exceeded={info['cpu_exceeded']} "
          f"timed_out={info['timed_out']} peak_mib={peak / 2**20:.0f}")
    if len(rows) > 1:
        print(f"METER {a.name} cpu_delta_s={rows[-1] - rows[0]:.2f}")


if __name__ == "__main__":
    main()
