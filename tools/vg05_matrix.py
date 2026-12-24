#!/usr/bin/env python3
"""Summarize a collected vg05 matrix table + row results.json files.

    vg05_matrix.py ROWS_DIR TABLE [EXPECTED] [--markdown] [--counts]
"""
import json, sys
from collections import defaultdict
from pathlib import Path

args = sys.argv[1:]
markdown = "--markdown" in args
show_counts = "--counts" in args
args = [a for a in args if not a.startswith("--")]
rows_dir, table = Path(args[0]), Path(args[1])
expected_na = set()
if len(args) > 2:
    for line in Path(args[2]).read_text().splitlines():
        p = line.strip().split()
        if len(p) >= 3 and p[1] in ("L1", "L2") and p[2].startswith("not"):
            expected_na.add((p[0], p[1]))
    import re
    for line in Path(args[2]).read_text().splitlines():
        m = re.match(r"(\S+)\s+(L[12]):\s*not applicable", line.strip())
        if m:
            expected_na.add((m.group(1), m.group(2)))

data = defaultdict(dict)
pairs = set()
for line in table.read_text().splitlines():
    parts = line.split("\t")
    if parts[0] == "name" or len(parts) < 6:
        continue
    name, level, seed, phase, failing, secs = parts[:6]
    lvl = f"L{level}"
    key = (seed, phase)
    pairs.add(key)
    failed = set() if failing in ("none", "NO_RESULTS", "") else set(failing.split())
    detail = {}
    rp = rows_dir / f"{name}-l{level}-s{seed}-ph{phase}/results.json"
    if rp.is_file():
        try:
            d = json.loads(rp.read_text())
            for c in d.get("checks", []):
                if not c.get("passed") and c["id"] not in ("build", "native-tests"):
                    detail[c["id"]] = str(c.get("detail", ""))[:160]
        except Exception:
            pass
    data[(name, lvl)][key] = (failed, detail, float(secs))

pairs = sorted(pairs)
counts = defaultdict(lambda: defaultdict(int))
if markdown:
    print("| Mutant | Level | Verdict | Fails all pairs | Sometimes (reason) | Run check? |")
    print("|---|---|---|---|---|---|")
for (name, lvl), d in sorted(data.items()):
    complete = len(d) == len(pairs)
    verdict = set.intersection(*(v[0] for v in d.values())) if d and complete else set()
    union = set.union(*(v[0] for v in d.values())) if d else set()
    sometimes = sorted(union - verdict)
    run_check = bool(verdict - {"native-tests"})
    if (name, lvl) in expected_na:
        v = "NA"
    elif not complete:
        v = "INCOMPLETE"
    elif verdict:
        v = "KILLED" if run_check else "NATIVE-ONLY"
    else:
        v = "SURVIVED"
    counts[lvl][v] += 1
    reasons = []
    for cid in sometimes:
        reason = "-"
        for key in sorted(d):
            dct = d[key][1]
            if cid in dct:
                reason = dct[cid]
        reasons.append(f"{cid}: {reason}")
    if markdown:
        print(f"| {name} | {lvl} | {v} | {' '.join(sorted(verdict)) or '-'} | {'; '.join(reasons) or '-'} | {'yes' if run_check else 'no'} |")
    else:
        print(f"{name}\t{lvl}\t{v}\t{len(d)}/{len(pairs)}\t{' '.join(sorted(verdict)) or '-'}\t{' ; '.join(reasons) or '-'}\t{'yes' if run_check else 'no'}")
if show_counts:
    for lvl in sorted(counts):
        print(lvl, dict(sorted(counts[lvl].items())))
