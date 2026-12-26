#!/usr/bin/env python3
"""cs12 native sweep: every reference/accepted/EXPECTED/half-solution tree at 1000 draws per
level, three worker processes, results one JSON per tree in ~/lab-scratch/cs12/native.
Resumes from the chunk files (a chunk is skipped when its JSON exists)."""
from __future__ import annotations
import json, os, sys, time, shutil
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = Path.home() / "lab-scratch/cs12/native"
TMP = Path.home() / "lab-scratch/cs12/flight-tmp"
CHUNK = 200
L1_MUTANTS = ["counter_ge","window_65","refused_keeps_counter","hk_stale","rate_le_2",
              "debounce_total","trip_at_40","trip_at_39"]
L2_MUTANTS = ["payload_whenever_sun","payload_never","planner_no_eclipse","counter_in_ram",
              "ack_before_write","one_copy","no_crc","latch_ge_4","adcs_timeout_300",
              "copies_in_turn","boots_to_safe","latch_1_report","latch_no_retry","adcs_never",
              "level1_solution","planner_split","record_split","fault_split"]
ALTS = ["alt1_ccsds_bits","alt2_tc_window","alt3_modes_guards","alt4_hk_be32","alt5_tc_xor"]
LAZY = ["never_on","always_nominal","fixed_timer"]

def jobs():
    out = [("reference",1,None),("reference",2,None)]
    for a in ALTS:
        out.append((a,1,f"accepted/{a}.patch"))
        out.append((a,2,f"accepted/{a}.patch"))
    out.append(("alt6_keepalive_late",1,"accepted/alt6_keepalive_late.patch"))
    out.append(("alt6_keepalive_late",2,"accepted/alt6_keepalive_late.patch"))
    out.append(("gate_planner",2,"accepted/gate_planner.patch"))
    for m in L1_MUTANTS:
        out.append((m,1,f"trusted/mutations/{m}.patch"))
    for m in L2_MUTANTS:
        out.append((m,2,f"trusted/mutations/l2/{m}.patch"))
    for m in LAZY:
        out.append((m,2,f"tests/half_solutions/{m}.patch"))
    return out

def run_chunk(label, level, rel, lo, hi):
    sys.path[:0] = [str(ROOT/"trusted/model"), str(ROOT/"trusted/tools"), str(ROOT/"trusted/native"),
                    os.environ.get("LABKIT_DIR","/opt/labkit")]
    import flight, check_run, checks
    pid = os.getpid()
    base = TMP / f"w{pid}"
    base.mkdir(parents=True, exist_ok=True)
    outdir = base / "out"
    shutil.rmtree(base / "lib", ignore_errors=True)
    lib = flight.build(base / "lib", (ROOT/rel) if rel else None, level)
    passed = []
    failed_counts = {}
    worst = {}
    t0 = time.time()
    for seed in range(lo, hi+1):
        if outdir.exists():
            shutil.rmtree(outdir)
        flight.fly(seed, lib, outdir, level)
        problems, results = check_run.judge(outdir)
        bad = [rid for rid, r in results.items() if not r.ok]
        if problems:
            bad = bad + ["RUNFAIL"]
            failed_counts["RUNFAIL"] = failed_counts.get("RUNFAIL",0)+1
        if not bad:
            passed.append(seed)
        for rid in bad:
            failed_counts[rid] = failed_counts.get(rid,0)+1
        for rid, r in results.items():
            if r.worst is not None:
                w = worst.get(rid)
                if w is None or (r.worst < w[0] if r.sense == "min" else r.worst > w[0]):
                    worst[rid] = (r.worst, seed)
    return {"label":label,"level":level,"lo":lo,"hi":hi,"passed":passed,
            "failed_counts":failed_counts,"worst":worst,"seconds":round(time.time()-t0,1)}

def main():
    SCRATCH.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    tasks = []
    for label, level, rel in jobs():
        for lo in range(1,1001,CHUNK):
            hi = min(1000, lo+CHUNK-1)
            f = SCRATCH / f"{label}_L{level}_{lo}-{hi}.json"
            if not f.exists():
                tasks.append((label,level,rel,lo,hi,f))
    print(f"{len(tasks)} chunks to run", flush=True)
    done = 0
    with ProcessPoolExecutor(max_workers=3, max_tasks_per_child=1) as ex:
        futs = {ex.submit(run_chunk, l, lv, rel, lo, hi): (l,lv,lo,hi,f) for l,lv,rel,lo,hi,f in tasks}
        for fut in as_completed(futs):
            l,lv,lo,hi,f = futs[fut]
            res = fut.result()
            f.write_text(json.dumps(res))
            done += 1
            print(f"[{done}/{len(tasks)}] {l} L{lv} {lo}-{hi}: pass {len(res['passed'])}/{hi-lo+1} {res['seconds']}s", flush=True)
    summary = {}
    for label, level, rel in jobs():
        passed = []; failed_counts = {}; worst = {}
        for lo in range(1,1001,CHUNK):
            hi = min(1000, lo+CHUNK-1)
            doc = json.loads((SCRATCH / f"{label}_L{level}_{lo}-{hi}.json").read_text())
            passed += doc["passed"]
            for k,v in doc["failed_counts"].items(): failed_counts[k] = failed_counts.get(k,0)+v
            for rid,(w,s) in doc["worst"].items():
                if rid not in worst or (w < worst[rid][0] if rid in ("R11","R12") else w > worst[rid][0]):
                    worst[rid] = (w,s)
        summary[f"{label}:L{level}"] = {"passed":len(passed),"of":1000,"passed_seeds":passed,
                                        "failed_counts":failed_counts,"worst":worst}
    (SCRATCH/"summary.json").write_text(json.dumps(summary,indent=1))
    print("WROTE", SCRATCH/"summary.json", flush=True)

if __name__ == "__main__":
    main()
