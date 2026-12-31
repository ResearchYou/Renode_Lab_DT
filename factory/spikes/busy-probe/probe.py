#!/usr/bin/env python3
"""kt19 part 1 probe: read ExecutedInstructions and PerformanceInMips of named cpus
between paced RunFor slices in one pod; build reference and spin, fly reference twice,
reference without the reading lines, and spin once.  Writes summary.json.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

OUT = Path("/workspace/output")
WORK = Path("/tmp/kt19")
UPLOAD = Path("/work/p")
HARNESS = Path("/workspace/harness/trusted")
sys.path[:0] = [str(HARNESS / "tools"), str(HARNESS / "model"), "/opt/labkit"]

import corridor  # noqa: E402
import gen_resc  # noqa: E402
from labkit.resc import mark_token, paced_run, run_renode  # noqa: E402

SECONDS = 30.0          # 10 slices of 3 s (the time window is short)
MARKS = 10
QUANTUM = 0.0004
MACHINES = ("c0", "c1", "c2", "c3")
DEST = OUT / "runs"


def log(*a):
    print(*a, flush=True)


def build(name: str, tree: Path) -> Path:
    d = WORK / "build" / name
    cmd = ["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", str(d), str(tree),
           "--", f"-DUSER_CACHE_DIR={WORK / 'zcache' / name}"]
    t0 = time.monotonic()
    log("BUILD start", name)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (OUT / f"build_{name}.log").write_text(p.stdout)
    log("BUILD done", name, "rc", p.returncode, "wall", round(time.monotonic() - t0, 1))
    if p.returncode != 0:
        log(p.stdout[-3000:])
        raise SystemExit("build failed: " + name)
    return d / "zephyr" / "zephyr.elf"


def generate_script(folder: Path, elf: Path, seconds: float) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    return gen_resc.write_from_plan(plan=WORK / "plan", elf_ctl=elf, out=folder,
                                    base_plan=True, seconds=seconds)


def make_read_line(machine: str, busy_file: Path) -> str:
    """One monitor python line: read ExecutedInstructions and PerformanceInMips of a named cpu."""
    code = (
        "from Antmicro.Renode.Core import EmulationManager; "
        "e=EmulationManager.Instance.CurrentEmulation; "
        "t=e.MasterTimeSource.ElapsedVirtualTime.TotalSeconds; "
        f"m=[x for x in e.Machines if x.ToString()=='{machine}'][0]; "
        "c=list(m.SystemBus.GetCPUs())[0]; "
        f"f=open('{busy_file}','a'); "
        f"f.write('{machine} '+str(t)+' '+str(int(c.ExecutedInstructions))+' '+str(c.PerformanceInMips)+chr(10)); "
        "f.close()"
    )
    return f'python "{code}"'


def parse_busy(path: Path):
    rows = []
    if not path.is_file():
        return rows
    for line in path.read_text().splitlines():
        p = line.split()
        if len(p) == 4:
            rows.append({"machine": p[0], "t": float(p[1]), "instr": int(p[2]), "mips": float(p[3])})
    return rows


def hashes(folder: Path):
    groups = {"lamps": "lamps*.log", "io": "io*.log", "tick": "tick*.log",
              "bus": "bus.log", "console": "console*.log"}
    out = {}
    for g, pat in groups.items():
        out[g] = {}
        for f in sorted(folder.glob(pat)):
            data = f.read_bytes()
            out[g][f.name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True)
    t_all = time.monotonic()

    (WORK / "plan").mkdir(parents=True, exist_ok=True)
    corridor.write_plan(WORK / "plan", 1, 1)

    elf_ref = build("reference", UPLOAD / "reference")
    elf_spin = build("spin", UPLOAD / "spin")

    def prepare(folder, elf, with_reads, seconds=SECONDS, marks=MARKS):
        resc = generate_script(folder, elf, seconds)
        lines = resc.read_text().splitlines()
        idx = next(i for i, l in enumerate(lines) if l.startswith("emulation RunFor "))
        token = mark_token()
        paced = paced_run(seconds, marks=marks, quantum_s=QUANTUM, token=token)
        busy_file = folder / "busy.log"
        new = []
        for line in paced:
            new.append(line)
            if line.startswith("emulation RunFor ") and with_reads:
                for m in MACHINES:
                    new.append(make_read_line(m, busy_file))
        lines[idx:idx + 1] = new
        resc.write_text("\n".join(lines) + "\n")
        return resc, busy_file

    # 1) verify the exact reading line on a 2 virtual second reference run
    smoke_dir = DEST / "smoke"
    smoke_resc, smoke_busy = prepare(smoke_dir, elf_ref, True, seconds=2.0)
    d = run_renode(smoke_resc, smoke_dir / "renode.log", timeout_s=90)
    smoke_rows = parse_busy(smoke_busy)
    log("SMOKE run", {k: d[k] for k in ("exit_code", "wall_seconds", "end_reached")},
        "rows", len(smoke_rows), smoke_rows[:4])
    ok = len(smoke_rows) == 40 and len({(r["t"], r["machine"]) for r in smoke_rows}) == 40
    ok = ok and all(r["instr"] > 0 and r["mips"] > 0 for r in smoke_rows)
    if not ok:
        log("SMOKE renode log tail:")
        log((smoke_dir / "renode.log").read_text(errors="replace")[-3000:])
        summary = {"error": "smoke reading line failed", "rows": smoke_rows,
                   "renode_tail": (smoke_dir / "renode.log").read_text(errors="replace")[-3000:]}
        (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        return

    (OUT / "reading_line.txt").write_text(make_read_line("c0", DEST / "ref1" / "busy.log") + "\n")

    plans = [("ref1", elf_ref, True, 180.0, 260.0),
             ("ref2", elf_ref, True, 180.0, 260.0),
             ("ref_noread", elf_ref, False, 180.0, 260.0),
             ("spin", elf_spin, True, 140.0, 220.0)]
    summary = {"seconds": SECONDS, "marks": MARKS, "quantum": QUANTUM, "smoke_rows": smoke_rows,
               "reading_line": make_read_line("c0", DEST / "ref1" / "busy.log"),
               "runs": {}}
    for name, elf, reads, cpu_budget, timeout in plans:
        folder = DEST / name
        resc, busy = prepare(folder, elf, reads)
        t0 = time.monotonic()
        log("RUN start", name)
        info = run_renode(resc, folder / "renode.log", timeout_s=timeout,
                          cpu_budget_s=cpu_budget,
                          outputs=[folder / f"{k}{i}.log" for k in ("lamps", "io", "console", "tick") for i in range(4)])
        rows = parse_busy(busy)
        summary["runs"][name] = {"info": info, "rows": rows, "wall": round(time.monotonic() - t0, 1)}
        (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        log("RUN done", name, {k: info[k] for k in ("exit_code", "wall_seconds", "cpu_seconds", "end_reached")},
            "rows", len(rows), "last_t", rows[-1]["t"] if rows else None)

    def by_mark(rows):
        tab = {}
        for r in rows:
            tab.setdefault(r["t"], {})[r["machine"]] = (r["instr"], r["mips"])
        return tab

    r1 = by_mark(summary["runs"]["ref1"]["rows"])
    r2 = by_mark(summary["runs"]["ref2"]["rows"])
    a_equal = sorted(r1) == sorted(r2)
    a_detail = {}
    for t in sorted(set(r1) | set(r2)):
        one, two = r1.get(t, {}), r2.get(t, {})
        same = one == two
        if not same:
            a_equal = False
        a_detail[str(t)] = {"same": same, "ref1": one, "ref2": two}
    summary["answer_a"] = {"equal": a_equal, "marks": len(r1), "detail": a_detail}

    def busy_table(rows):
        out = {}
        for r in rows:
            share = r["instr"] / (r["mips"] * 1e6 * r["t"]) if r["t"] > 0 else None
            out.setdefault(str(r["t"]), {})[r["machine"]] = {
                "instr": r["instr"], "mips": r["mips"], "busy": share}
        return out

    b = {}
    for name in ("ref1", "spin"):
        rows = summary["runs"][name]["rows"]
        tab = busy_table(rows)
        times = sorted(tab, key=float)
        if times:
            b[name] = {"first_t": times[0], "first": tab[times[0]],
                       "last_t": times[-1], "last": tab[times[-1]]}
        else:
            b[name] = {}
    summary["answer_b"] = b

    h1 = hashes(DEST / "ref1")
    h0 = hashes(DEST / "ref_noread")
    c_equal = h1 == h0
    c_detail = {}
    for g in h1:
        c_detail[g] = {"equal": h1[g] == h0.get(g),
                       "files": len(h1[g]),
                       "ref1": h1[g], "ref_noread": h0.get(g, {})}
    summary["answer_c"] = {"equal": c_equal, "detail": c_detail}
    summary["wall_total"] = round(time.monotonic() - t_all, 1)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    log("DONE total_wall", summary["wall_total"], "a", a_equal, "c", c_equal)


if __name__ == "__main__":
    main()