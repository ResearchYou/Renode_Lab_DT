#!/usr/bin/env python3
"""SkyPatch of record, station by station, from the reference runs on disk (no run).

  sa02_skypatch.py CHECKER_DIR RUNDIR...     (CHECKER_DIR: trusted/harness of 1dab6759)

Station id 1, 2, 3 is node n0, n1, n2; n2 is created last. Roles A, B, C are drawn per seed.
"""
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import check_skypatch as c  # noqa: E402

runs = {}
for root in map(Path, sys.argv[2:]):
    for logs in sorted(root.glob("**/output/batch/reference@s*/output/logs")):
        label = logs.parent.parent.name.split("@")[1]
        if "again" not in label:
            runs.setdefault(label, logs)
table = {}
for seed, logs in sorted(runs.items(), key=lambda kv: int(kv[0][1:])):
    run = c.load(logs)
    v2, bad = run.draw["wire"][3], run.draw["wire"][4]
    for st in c.STATIONS:
        role = "".join(r for r in "abc" if run.draw[r] == st).upper()
        own = c.Run(**{**run._asdict(), "drv": [e for e in run.drv if e.f.get("st") == st]})
        used, limit = c.airtime_of(run, st)
        table[seed, st] = (role, {
            "journal lag, B (8192)": c.largest_lag(own, {v2, bad})[0],
            "DATA for the image, B (49152)": c.data_bytes(run, st, v2),
            "airtime, bytes/byte (1.75)": round(used / limit * c.AIRTIME_FACTOR, 4),
            "longest silence, s (25)": round(max(c.silences(run, st)), 3),
            "journal erases (4)": len([e for e in c.pick(run.drv, "ERASE", st) if e.f["sector"] in (1, 2)]),
        })
seeds = sorted({s for s, _ in table}, key=lambda s: int(s[1:]))
names = list(table[seeds[0], 1][1])
limits = [8192, 49152, 1.75, 25, 4]
print(f"{len(seeds)} seeds: {' '.join(seeds)}")
for seed in seeds[:2]:
    print(f"\n## {seed}: n0 / n1 / n2 (roles {' / '.join(table[seed, s][0] for s in c.STATIONS)})")
    for name in names:
        print(f"{name:32} {' / '.join(f'{table[seed, s][1][name]:g}' for s in c.STATIONS)}")
print("\n## all seeds: mean n0/n1/n2; n2 minus mean of peers as share of limit; same by role (n2 against n0,n1 in that role); worst per node")
for name, limit in zip(names, limits):
    mean = [sum(table[s, st][1][name] for s in seeds) / len(seeds) for st in c.STATIONS]
    byrole = []
    for role in "ABC":
        last = [table[s, 3][1][name] for s in seeds if table[s, 3][0] == role]
        peers = [table[s, st][1][name] for s in seeds for st in (1, 2) if table[s, st][0] == role]
        diff = sum(last) / len(last) - sum(peers) / len(peers) if last and peers else float("nan")
        byrole.append(f"{role} {100 * diff / limit:+.2f}% (n={len(last)}/{len(peers)})")
    worst = [max(table[s, st][1][name] for s in seeds) for st in c.STATIONS]
    print(f"{name:32} mean {' / '.join(f'{m:.5g}' for m in mean)} diff {100 * (mean[2] - (mean[0] + mean[1]) / 2) / limit:+.2f}% "
          f"| {', '.join(byrole)} | worst {' / '.join(f'{w:g}' for w in worst)}")
