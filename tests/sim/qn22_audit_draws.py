#!/usr/bin/env python3
"""qn22 analysis for mask-confirm-76 and the four qn21 rows.

    qn22_audit_draws.py SEED...       station-audit on the host model, seeds default 1..200
    qn22_audit_draws.py network SEED  full host simulation of that seed (with audit)
    qn22_audit_draws.py row LEVEL PATCH_OR_- SEED...  full host simulation of a row
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_sim as sim

args = sys.argv[1:]
if args and args[0] == "network":
    lvl = 2
    seed = int(args[1])
    patch = sim.ROOT / "tests/half_solutions/l2/mask-confirm-76.patch"
    res = sim.predict(sim.REFERENCE_L2, patch, [seed], level=lvl, audit=True)
    print(json.dumps({k: v for k, v in res.items()}, indent=1))
elif args and args[0] == "row":
    lvl = int(args[1])
    patch = None if args[2] == "-" else Path(args[2])
    seeds = [int(x) for x in args[3:]]
    base = sim.REFERENCE_L2 if lvl == 2 else sim.REFERENCE
    res = sim.predict(base, patch, seeds, level=lvl, audit=False)
    print(json.dumps({str(k): {ck: (ok, str(d)[:400]) for ck, (ok, d) in v.items()}
                      if isinstance(v, dict) else list(v) for k, v in res.items()}, indent=1))
else:
    seeds = [int(x) for x in args] or list(range(1, 201))
    patch = sim.ROOT / "tests/half_solutions/l2/mask-confirm-76.patch"
    out = {"seeds": len(seeds), "audit_fire": 0, "details": {}}
    with sim.tempfile.TemporaryDirectory(prefix="qn22-mask-") as tmp:
        src = sim.tree(sim.REFERENCE_L2, patch, Path(tmp))
        for seed in seeds:
            ok, detail = sim.audit_check(src, seed, 2)
            if not ok:
                out["audit_fire"] += 1
                out["details"][str(seed)] = detail
    out["first_details"] = dict(list(out["details"].items())[:5])
    out["seed1"] = out["details"].get("1")
    del out["details"]
    print(json.dumps(out, indent=1))
