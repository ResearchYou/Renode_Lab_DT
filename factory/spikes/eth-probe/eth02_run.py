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
    code = (
        "from Antmicro.Renode.Core import EmulationManager; import System; "
        f"f = open('{path}', 'a'); "
        "f.write(str(EmulationManager.Instance.CurrentEmulation.MasterTimeSource.ElapsedVirtualTime.TotalSeconds) "
        "+ ' ' + str(System.Diagnostics.Process.GetCurrentProcess().TotalProcessorTime.TotalSeconds) + chr(10)); "
        "f.close()"
    )
    return f'python "{code}"'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--fw", default="/workspace/output/fw")
    ap.add_argument("--machines", default="server,client")
    ap.add_argument("--slice", type=float, default=0.1)
    ap.add_argument("--slices", type=int, default=20)
    ap.add_argument("--quantum", type=float, default=1e-4)
    ap.add_argument("--cpu-budget", type=float, required=True)
    ap.add_argument("--timeout", type=float, required=True)
    ap.add_argument("--trace", default="", help="machine whose ethernet accesses are logged")
    ap.add_argument("--trace-from", type=int, default=0, help="first traced slice")
    ap.add_argument("--trace-slices", type=int, default=1)
    a = ap.parse_args()
    machines = a.machines.split(",")
    out = Path("/workspace/output") / a.name
    out.mkdir(parents=True, exist_ok=True)
    resc = Resc()
    for m in machines:
        resc.mach_create(m)
        resc.platform(PLATFORM)
        resc.raw("sysbus.nvic Frequency 216000000")
        resc.load_elf(f"{a.fw}/{m}.elf")
        resc.raw("sysbus.cpu VectorTableOffset 0x08000000")  # stripped ELF: Renode does not guess it
        resc.uart_file("usart1", str(out / f"{m}.log"))
    resc.raw('emulation CreateSwitch "switch"')
    for m in machines:
        resc.mach_set(m)
        resc.raw("connector Connect sysbus.ethernet switch")
    resc.quantum(a.quantum)
    resc.serial_execution()
    resc.lift_realtime_hold()
    resc.raw(meter(out / "cpu.txt"))
    for i in range(a.slices):
        if a.trace and i in (a.trace_from, a.trace_from + a.trace_slices):
            on = "true" if i == a.trace_from else "false"
            resc.mach_set(a.trace)
            resc.raw(f"sysbus LogPeripheralAccess sysbus.ethernet {on}")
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
    rows = [tuple(map(float, l.split())) for l in (out / "cpu.txt").read_text().split("\n") if l]
    for (v0, c0), (v1, c1) in zip(rows, rows[1:]):
        print(f"SLICE v={v1:.3f} cpu_per_virtual_s={(c1 - c0) / (v1 - v0):.1f}")
    if len(rows) > 1:
        (v0, c0), (v1, c1) = rows[0], rows[-1]
        print(f"COST {a.name} virtual_s={v1 - v0:.3f} cpu_s={c1 - c0:.1f} "
              f"cpu_per_virtual_s={(c1 - c0) / (v1 - v0):.1f} machines={len(machines)}")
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
