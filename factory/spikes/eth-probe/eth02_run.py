#!/usr/bin/env python3
"""eth02 runner: server + client (+ noise) on one switch, virtual time in slices.

After every slice the monitor writes virtual time and Renode's process CPU time to cpu.txt, so the
CPU cost per virtual second is known even when the budget kills the run.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
from labkit.resc import Resc, run_renode  # noqa: E402

PLATFORM = "/work/p/platform/stm32f7_discovery-bb.repl"


def meter(path):
    """Monitor command: append Renode's process CPU seconds, one line per call."""
    code = (
        f"import System; p = System.Diagnostics.Process.GetCurrentProcess(); f = open('{path}', 'a'); "
        "f.write(str(p.TotalProcessorTime.TotalSeconds) + ' ' + str(p.PeakWorkingSet64) + chr(10)); "
        "f.close()"
    )
    return f'python "{code}"'


CAPTURE = """from Antmicro.Renode.Core import EmulationManager

emulation = EmulationManager.Instance.CurrentEmulation
switches = [e for e in emulation.ExternalsManager.Externals if e.GetType().Name == "Switch"]
log = open("{log}", "w")
log.write("# switch members: " + " ".join(n for n in dir(switches[0]) if not n.startswith("_")) + chr(10))


def on_frame(*args):
    # FrameProcessed fires once per frame entering the switch; FrameTransmitted once per delivery.
    frame = args[-1]
    data = frame.Bytes if hasattr(frame, "Bytes") else frame
    now = emulation.MasterTimeSource.ElapsedVirtualTime
    log.write("%s len=%d %s" % (now, len(data), "".join("%02x" % b for b in data)) + chr(10))
    log.flush()


for switch in switches:
    switch.FrameProcessed += on_frame
log.write("# hooked FrameProcessed" + chr(10))
log.flush()
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--fw", default="/workspace/build")
    ap.add_argument("--machines", default="server,client")
    ap.add_argument("--slice", type=float, default=0.1)
    ap.add_argument("--slices", type=int, default=20)
    ap.add_argument("--quantum", type=float, default=1e-4)
    ap.add_argument("--cpu-budget", type=float, required=True)
    ap.add_argument("--timeout", type=float, required=True)
    ap.add_argument("--trace", default="", help="machine whose ethernet accesses are logged")
    ap.add_argument("--trace-from", type=int, default=0, help="first traced slice")
    ap.add_argument("--trace-slices", type=int, default=1)
    ap.add_argument("--capture", action="store_true", help="write every frame the switch sees to frames.txt")
    ap.add_argument("--disturb-slice", type=int, default=-1, help="disconnect the client before this slice")
    ap.add_argument("--disturb-slices", type=int, default=1)
    a = ap.parse_args()
    machines = a.machines.split(",")
    out = Path("/workspace/output") / a.name
    out.mkdir(parents=True, exist_ok=True)
    resc = Resc()
    for m in machines:
        resc.mach_create(m)
        resc.platform(PLATFORM)
        resc.raw("sysbus.nvic Frequency 216000000")
        resc.load_elf(f"{a.fw}/{m}/zephyr/zephyr.elf")
        resc.uart_file("usart1", str(out / f"{m}.log"))
    resc.raw('emulation CreateSwitch "switch"')
    for m in machines:
        resc.mach_set(m)
        resc.raw("connector Connect sysbus.ethernet switch")
    if a.capture:
        hook = out / "capture.py"
        hook.write_text(CAPTURE.replace("{log}", str(out / "frames.txt")))
        resc.include(str(hook))
    resc.quantum(a.quantum)
    resc.serial_execution()
    resc.lift_realtime_hold()
    resc.raw(meter(out / "cpu.txt"))
    for i in range(a.slices):
        if a.trace and i in (a.trace_from, a.trace_from + a.trace_slices):
            on = "true" if i == a.trace_from else "false"
            resc.mach_set(a.trace)
            resc.raw(f"sysbus LogPeripheralAccess sysbus.ethernet {on}")
        if a.disturb_slice >= 0 and i in (a.disturb_slice, a.disturb_slice + a.disturb_slices):
            verb = "Disconnect" if i == a.disturb_slice else "Connect"
            resc.mach_set("client")
            resc.raw(f"connector {verb} sysbus.ethernet switch")
        if a.trace and a.trace_from <= i < a.trace_from + a.trace_slices:
            resc.raw(f'log "eth02-slice {i}"')  # dates the traced accesses in renode.log
        resc.run_for(a.slice)
        resc.raw(meter(out / "cpu.txt"))
    resc.finish()
    info = run_renode(resc.write(out / "run.resc"), out / "renode.log", timeout_s=a.timeout,
                      cpu_budget_s=a.cpu_budget)
    (out / "run.json").write_text(json.dumps(info, indent=2) + "\n")
    report(a, out, machines, info)


def report(a, out, machines, info):
    print(f"RESULT {a.name} end_reached={info['end_reached']} cpu_s={info['cpu_seconds']} "
          f"wall_s={info['wall_seconds']} cpu_exceeded={info['cpu_exceeded']} timed_out={info['timed_out']} "
          f"output={info.get('output_exceeded', '')!r}")
    cpu = out / "cpu.txt"
    samples = [l.split() for l in cpu.read_text().splitlines()] if cpu.exists() else []
    rows = [float(s[0]) for s in samples]
    if samples:
        print(f"RENODE_PEAK_RSS {a.name} mib={int(samples[-1][1]) / 2**20:.0f}")
    for i, (c0, c1) in enumerate(zip(rows, rows[1:]) if a.slices <= 30 else []):
        print(f"SLICE {a.name} v_end={(i + 1) * a.slice:.3f} cpu_s={c1 - c0:.2f} "
              f"cpu_per_virtual_s={(c1 - c0) / a.slice:.1f}")
    if len(rows) > 1:
        virtual = (len(rows) - 1) * a.slice
        print(f"COST {a.name} virtual_s={virtual:.3f} cpu_s={rows[-1] - rows[0]:.1f} "
              f"cpu_per_virtual_s={(rows[-1] - rows[0]) / virtual:.1f} machines={len(machines)}")
    reads = dict.fromkeys(machines, 0)
    pat = re.compile(r"(\w+)/ethernet: Unhandled read from offset 0x38\.(?: \((\d+)\))?")
    with (out / "renode.log").open(errors="replace") as f:
        for line in f:
            hit = pat.search(line)
            if hit:
                reads[hit[1]] = reads.get(hit[1], 0) + int(hit[2] or 1)
    print(f"READS_0x38 {a.name} {reads}")
    for m in machines:
        p = out / f"{m}.log"
        lines = p.read_text(errors="replace").splitlines() if p.exists() else []
        print(f"===== {a.name} {m} ({len(lines)} lines)")
        print("\n".join(lines[:8] + (["..."] + lines[-8:] if len(lines) > 16 else lines[8:])))


if __name__ == "__main__":
    main()
