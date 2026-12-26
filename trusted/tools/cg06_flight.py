#!/usr/bin/env python3
"""Measure a gateway over seeds in the host twin: level 2 checks, failing seeds, and margins.

    cg06_flight.py --gateway accepted/l2_poll --level 2 --seeds 1-1000 --out DIR [--jobs 3]

Passing seed logs are deleted unless --keep; failing seed logs stay under OUT/s<seed>.
Writes OUT/summary.json (per check failed seeds, per-seed verdicts, smallest margins).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cg_checks  # noqa: E402
import check_smoke  # noqa: E402
import twin_run  # noqa: E402
from trusted.model.cg_plan import CLIENTS, PANEL, SCADA, draw, rtu_frame  # noqa: E402


def margins_of(out: Path, seed: int, level: int) -> dict:
    """Smallest slack against R16 250 ms, R18 100 ms, R20 95 ms, R21 100 ms, R17 500 ms."""
    plan = draw(seed, level)
    logs = {n: check_smoke.parse_log((out / f"{n}.log").read_text(errors="replace"))
            for n in (*CLIENTS, "fridge", "rack")}
    own_pdus = defaultdict(list)
    for d in ("fridge", "rack"):
        for _, kind, f in logs[d]:
            if kind == "TX":
                own_pdus[int(f.get("rule", "-1"))].append(f.get("hex", "")[2:-4])
    reqs = [(c, op, a) for c, op, a in plan.requests()]
    first_tx, last_tx, rxs, ttx = {}, {}, defaultdict(list), {}
    for c in CLIENTS:
        for t, kind, f in logs[c]:
            if kind == "TX":
                n = int(f.get("n", "-1"))
                for j in range(int(f.get("adus", "1"))):
                    m = n + j
                    first_tx[m] = min(first_tx.get(m, t), t)
                    last_tx[m] = max(last_tx.get(m, -1), t)
                    ttx[m] = max(ttx.get(m, -1), t)
            elif kind == "RX":
                rxs[int(f.get("n", "-1"))].append((t, f))
    res = {}
    # R16: other client's response latency during a stall
    best = None
    count = 0
    for c, op, a in reqs:
        if op.event != "stall" or a.n not in first_tx:
            continue
        other = PANEL if c == SCADA else SCADA
        for oc, oop, oa in reqs:
            if oc != other or oa.n not in first_tx:
                continue
            ft = first_tx[oa.n]
            if not first_tx[a.n] <= ft <= last_tx[a.n]:
                continue
            count += 1
            if len(rxs[oa.n]) == 1:
                value = rxs[oa.n][0][0] - ft
                if best is None or value > best[0]:
                    best = (value, oa.n)
    res["R16"] = {"n": count, "worst": best[0] if best else None, "req": best[1] if best else None,
                  "margin": 250000 - best[0] if best else None}
    # R18: 0x06 answers to pipeline ADUs within 100 ms, and pipeline ADUs actually served
    busy = []
    min_served = None
    for c in CLIENTS:
        for op in plan.ops[c]:
            if op.event not in ("pipe4", "pipe8"):
                continue
            served = 0
            for x in op.adus:
                if len(rxs[x.n]) == 1:
                    pdu = rxs[x.n][0][1].get("hex", "")[14:]
                    if pdu in own_pdus.get(x.n, ()):
                        served += 1
                    if pdu == f"{int(x.pdu[:2], 16) | 0x80:02x}06" and first_tx.get(x.n) is not None:
                        busy.append((rxs[x.n][0][0] - first_tx[x.n], x.n))
            min_served = served if min_served is None else min(min_served, served)
    res["R18"] = {"n06": len(busy), "min_served": min_served,
                  "worst": max((v for v, _ in busy), default=None),
                  "req": max(busy, key=lambda x: x[0])[1] if busy else None,
                  "margin": 100000 - max((v for v, _ in busy), default=0) if busy else None}
    # R20: next frame after a broadcast
    rack_tx = defaultdict(deque)
    for t, kind, f in logs["rack"]:
        if kind == "TX":
            rack_tx[f.get("hex", "")].append(t)
    G = []
    for t, kind, f in logs["fridge"]:
        if kind != "RX":
            continue
        dq = rack_tx.get(f.get("hex", ""))
        if dq and dq[0] <= t + 1000:
            dq.popleft()
        else:
            G.append((t, f))
    frame_hex = {a.n: rtu_frame(a.unit, bytes.fromhex(a.pdu)).hex() for _, _, a in reqs}
    times = [t for t, _ in G]
    worst = None
    nb = 0
    for c, op, a in reqs:
        if op.event != "broadcast":
            continue
        nb += 1
        h = frame_hex[a.n]
        t_b = next((t for t, f in G if f.get("hex") == h), None)
        if t_b is None:
            continue
        nxt = next((t for t in times if t > t_b), None)
        if nxt is not None:
            value = nxt - t_b
            if worst is None or value < worst[0]:
                worst = (value, a.n)
    res["R20"] = {"n": nb, "worst": worst[0] if worst else None, "req": worst[1] if worst else None,
                  "margin": worst[0] - 95000 if worst else None}
    # R21: 0x0A for reserved units
    worst = None
    nr = 0
    for c, op, a in reqs:
        if op.event != "reserved":
            continue
        nr += 1
        if a.n in ttx and len(rxs[a.n]) == 1:
            value = rxs[a.n][0][0] - ttx[a.n]
            if worst is None or value > worst[0]:
                worst = (value, a.n)
    res["R21"] = {"n": nr, "worst": worst[0] if worst else None, "req": worst[1] if worst else None,
                  "margin": 100000 - worst[0] if worst else None}
    # R17: took of the CONNECTED line after each reconnect CLOSE
    tooks = []
    for c in CLIENTS:
        rows = logs[c]
        for i, (t, kind, f) in enumerate(rows):
            if kind != "CLOSE" or f.get("ev") not in ("reconn_half", "reconn_bus", "reconn_clean"):
                continue
            ci = next((k for k in range(i + 1, len(rows)) if rows[k][1] == "CONNECTED"), None)
            if ci is not None:
                tooks.append((int(rows[ci][2].get("took", "999999999")), f.get("ev")))
    worst = max(tooks, default=None)
    res["R17"] = {"n": len(tooks), "worst": worst[0] if worst else None,
                  "req": worst[1] if worst else None, "margin": 500000 - worst[0] if worst else None}
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway", type=Path, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=2)
    ap.add_argument("--seeds", default="1-1000")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--chunk", type=int, default=100)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--keep-fail", action="store_true")
    ap.add_argument("--margins", action="store_true")
    a = ap.parse_args(argv)
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    first, _, last = a.seeds.partition("-")
    seeds = list(range(int(first), int(last or first) + 1))
    binary = twin_run.build(a.gateway, out / ".twin-build")
    start = time.monotonic()
    per_check = defaultdict(list)
    per_seed = {}
    margin_best = {}
    passed_seeds = []
    r18_n06 = 0
    r18_min_served = None

    def one(seed):
        where = out / f"s{seed}"
        wrong = twin_run.run(binary, seed, a.level, where)
        verdicts = cg_checks.judge(where, seed, a.level) if not wrong else {}
        fails = {k: v.why for k, v in verdicts.items() if v.status == "fail"}
        m = margins_of(where, seed, a.level) if (a.margins and not wrong) else None
        if not wrong and not fails and not a.keep:
            shutil.rmtree(where)
        elif fails and not a.keep_fail and not a.keep:
            shutil.rmtree(where)
        return seed, wrong, fails, m

    for start_i in range(0, len(seeds), a.chunk):
        chunk = seeds[start_i:start_i + a.chunk]
        with ThreadPoolExecutor(a.jobs) as pool:
            results = list(pool.map(one, chunk))
        for seed, wrong, fails, m in results:
            per_seed[seed] = {"wrong": wrong, "fails": fails, "margins": m}
            if not wrong and not fails:
                passed_seeds.append(seed)
            if m and m.get("R18"):
                r18_n06 += m["R18"]["n06"]
                ms = m["R18"].get("min_served")
                if ms is not None:
                    r18_min_served = ms if r18_min_served is None else min(r18_min_served, ms)
            for name in fails:
                per_check[name].append(seed)
            if m:
                for key, v in m.items():
                    if v.get("margin") is None:
                        continue
                    cur = margin_best.get(key)
                    if cur is None or v["margin"] < cur["margin"]:
                        margin_best[key] = {"margin": v["margin"], "worst": v["worst"],
                                            "seed": seed, "req": v.get("req"),
                                            "n": v.get("n", v.get("n06"))}
        failed = sum(1 for s in chunk if per_seed[s]["wrong"] or per_seed[s]["fails"])
        print(f"seeds {chunk[0]}-{chunk[-1]}: {len(chunk) - failed} pass, {failed} fail, "
              f"wall={time.monotonic() - start:.1f}s", flush=True)
    passed = sum(1 for s in seeds if not per_seed[s]["wrong"] and not per_seed[s]["fails"])
    summary = {
        "gateway": str(a.gateway), "level": a.level, "seeds": [seeds[0], seeds[-1]],
        "passed": passed, "total": len(seeds),
        "failed_per_check": {k: sorted(v) for k, v in sorted(per_check.items())},
        "margins_smallest": margin_best,
        "passed_seeds": sorted(passed_seeds),
        "r18_n06": r18_n06,
        "r18_min_served": r18_min_served,
        "per_seed": {str(k): {"wrong": v["wrong"], "fails": v["fails"]}
                     for k, v in per_seed.items() if v["wrong"] or v["fails"]},
        "margin_rows": {str(k): v["margins"] for k, v in per_seed.items() if v["margins"]},
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(f"{a.gateway}: level {a.level} seeds={len(seeds)} passed={passed} "
          f"wall={time.monotonic() - start:.1f}s")
    for name, ids in sorted(per_check.items()):
        print(f"  fail {name}: {len(ids)} seeds {ids[:10]}{'...' if len(ids) > 10 else ''}")
    for key, v in sorted(margin_best.items()):
        print(f"  margin {key}: {v['margin']} (worst {v['worst']}, seed {v['seed']}, req {v['req']})")
    return 0 if passed == len(seeds) else 1


if __name__ == "__main__":
    raise SystemExit(main())