#!/usr/bin/env python3
"""Run one eth-probe variant under Renode using the labkit Resc builder."""
import argparse, json, shutil, sys, time
from pathlib import Path
sys.path.insert(0, "/opt/labkit")
from labkit.resc import Resc, run_renode  # noqa: E402

PLATFORM = "/opt/renode/platforms/boards/stm32f7_discovery-bb.repl"

VARIANTS = {
    "short":       {"machines": ["server", "client"], "seconds": 3.0, "quantum": 1e-4, "serial": True, "advance": True, "disturb": False},
    "short-dist":  {"machines": ["server", "client"], "seconds": 3.0, "quantum": 1e-4, "serial": True, "advance": True, "disturb": True},
    "two-a":       {"machines": ["server", "client"], "seconds": 30.0, "quantum": 1e-4, "serial": True, "advance": True, "disturb": False},
    "two-b":       {"machines": ["server", "client"], "seconds": 30.0, "quantum": 1e-4, "serial": True, "advance": True, "disturb": False},
    "q1ms":        {"machines": ["server", "client"], "seconds": 30.0, "quantum": 1e-3, "serial": True, "advance": True, "disturb": False},
    "noserial":    {"machines": ["server", "client"], "seconds": 30.0, "quantum": 1e-4, "serial": False, "advance": True, "disturb": False},
    "noise":       {"machines": ["server", "client", "noise"], "seconds": 30.0, "quantum": 1e-4, "serial": True, "advance": True, "disturb": False},
    "disturb":     {"machines": ["server", "client"], "seconds": 30.0, "quantum": 1e-4, "serial": True, "advance": True, "disturb": True},
}

def build_resc(name, cfg, outdir):
    resc = Resc()
    resc.comment(f"eth-probe variant {name}")
    for m in cfg["machines"]:
        resc.mach_create(m)
        resc.platform(PLATFORM)
        resc.raw("sysbus.nvic Frequency 216000000")
        resc.load_elf(f"/workspace/build/{m}/zephyr/zephyr.elf")
        resc.uart_file("usart1", str(outdir / f"{m}.log"))
    resc.raw('emulation CreateSwitch "switch"')
    for m in cfg["machines"]:
        resc.mach_set(m)
        resc.raw("connector Connect sysbus.ethernet switch")
    resc.quantum(cfg["quantum"])
    if cfg["serial"]:
        resc.serial_execution()
    if cfg["advance"]:
        resc.lift_realtime_hold()
    if cfg["disturb"]:
        # dev uses 1.5 s disconnect for 0.3 s; final disturb uses 10 s for 0.5 s
        if name == "short-dist":
            t0, gap = 1.5, 0.3
        else:
            t0, gap = 10.0, 0.5
        resc.run_for(t0)
        resc.mach_set("client")
        resc.raw("connector Disconnect sysbus.ethernet switch")
        resc.run_for(gap)
        resc.raw("connector Connect sysbus.ethernet switch")
        resc.run_for(cfg["seconds"] - t0 - gap)
    else:
        resc.run_for(cfg["seconds"])
    resc.finish()
    return resc.write(outdir / "run.resc")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variant", choices=sorted(VARIANTS))
    ap.add_argument("--out", default="/workspace/output")
    ap.add_argument("--timeout", type=float, default=1200)
    ap.add_argument("--cpu-budget", type=float, default=900)
    a = ap.parse_args()
    cfg = VARIANTS[a.variant]
    outdir = Path(a.out) / a.variant
    outdir.mkdir(parents=True, exist_ok=True)
    resc_path = build_resc(a.variant, cfg, outdir)
    log_path = outdir / "renode.log"
    info = run_renode(resc_path, log_path, timeout_s=a.timeout, cpu_budget_s=a.cpu_budget)
    (outdir / "run.json").write_text(json.dumps(info, indent=2) + "\n")
    print(f"RENODE_RESULT variant={a.variant} exit={info['exit_code']} wall_s={info['wall_seconds']} "
          f"cpu_s={info['cpu_seconds']} end_reached={info['end_reached']} timed_out={info['timed_out']} "
          f"cpu_exceeded={info['cpu_exceeded']}", flush=True)
    for m in cfg["machines"]:
        p = outdir / f"{m}.log"
        print(f"===== {a.variant} {m} =====", flush=True)
        if p.exists():
            lines = p.read_text(errors="replace").splitlines()
            for line in lines[-10:]:
                print(line, flush=True)
        else:
            print("(missing)", flush=True)
    return 0 if info["end_reached"] and info["exit_code"] == 0 else 1

if __name__ == "__main__":
    raise SystemExit(main())
