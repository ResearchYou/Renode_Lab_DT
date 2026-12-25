#!/usr/bin/env python3
"""Summarise collected eth-probe lab run output directories."""
import json, re, sys
from pathlib import Path

def read(p):
    return p.read_text(errors="replace").splitlines() if p.exists() else []

def parse_done(lines):
    for line in reversed(lines):
        if line.startswith("DONE "):
            return dict(re.findall(r"(\w+)=([0-9]+)", line)), line
    return {}, ""

def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b), 1):
        if x != y:
            return i, x, y
    if len(a) != len(b):
        return min(len(a), len(b)) + 1, f"<len {len(a)}>", f"<len {len(b)}>"
    return None

def main():
    for arg in sys.argv[1:]:
        root = Path(arg)
        print(f"### {root}")
        m = root / "metrics.json"
        if m.exists():
            mj = json.loads(m.read_text())
            print(f"lab metrics: wall_s={mj.get('wall_seconds')} cmd_s={mj.get('cmd_seconds')} "
                  f"cpu_s={mj.get('cpu_usec', 0)/1e6:.1f} peak_mib={mj.get('memory_peak_bytes',0)/1048576:.1f} "
                  f"run_id={mj.get('run_id')}")
        out = root / "output"
        if not out.exists():
            # maybe direct logs in out root? collected output has subdirs variants
            out = root
        for vdir in sorted(p for p in out.iterdir() if p.is_dir()) if out.exists() else []:
            rj = vdir / "run.json"
            info = json.loads(rj.read_text()) if rj.exists() else {}
            print(f"variant={vdir.name} renode_wall_s={info.get('wall_seconds')} "
                  f"renode_cpu_s={info.get('cpu_seconds')} exit={info.get('exit_code')} "
                  f"end={info.get('end_reached')}")
            cl = read(vdir / "client.log")
            fields, done = parse_done(cl)
            print(f"  client DONE: {done or '(none)'}")
            for line in cl:
                if "CLIENT late" in line or "CLIENT bad" in line or "CLIENT send_fail" in line:
                    print(f"  {line}")
            print(f"  client progress lines: {sum('CLIENT progress' in l for l in cl)}; "
                  f"server progress lines: {sum('SERVER progress' in l for l in read(vdir/'server.log'))}")
            nl = read(vdir / "noise.log")
            if nl:
                print(f"  noise last: {nl[-1] if nl else ''}")
        # compare two-a and two-b if present
        a, b = out / "two-a" / "client.log", out / "two-b" / "client.log"
        if a.exists() and b.exists():
            for name in ("client.log", "server.log"):
                la, lb = read(out / "two-a" / name), read(out / "two-b" / name)
                d = first_diff(la, lb)
                print(f"diff two-a vs two-b {name}: {'IDENTICAL' if d is None else d}")
            for name in ("client.log", "server.log"):
                la, lb = read(out / "two-a" / name), read(out / "q1ms" / name)
                if lb:
                    print(f"diff two-a vs q1ms {name} lines: {len(la)} vs {len(lb)}")

if __name__ == "__main__":
    main()
