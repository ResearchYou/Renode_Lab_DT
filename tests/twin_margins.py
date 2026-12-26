#!/usr/bin/env python3
"""Measure the twin margins of a gateway over seeds, for docs/margins.json.

    tests/twin_margins.py --gateway accepted/l2_poll --level 2 --seeds 1-1000 --out FILE

Prints and writes one JSON object with the worst value of each numeric limit that the host twin
can measure (R5 silence, R7 reply latency, R16, R17, R18 served, R18 0x06, R19, R20, R21).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT), str(ROOT / "trusted" / "tools")]

import cg06_flight  # noqa: E402
import cg_checks  # noqa: E402
import check_smoke  # noqa: E402
import twin_run  # noqa: E402
from trusted.model.cg_plan import CLIENTS, PANEL, SCADA, draw, rtu_frame  # noqa: E402


def extra_margins(out: Path, seed: int, level: int) -> dict:
    plan = draw(seed, level)
    logs = {n: check_smoke.parse_log((out / f"{n}.log").read_text(errors="replace"))
            for n in (*CLIENTS, "fridge", "rack")}
    # G: every frame the gateway put on the bus (fridge RX, rack replies matched away).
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
    res = {}
    # R5: smallest silence before a gateway frame.
    sil = [(int(f.get("silence", "-1")), seed) for _, f in G if int(f.get("silence", "-1")) != -1]
    res["R5"] = {"worst": min(sil)[0] if sil else None, "n": len(sil)}
    # R7: largest latency of a matching reply from the device's last byte to the client's RX.
    rxs = defaultdict(list)
    ttx = {}
    for c in CLIENTS:
        for t, kind, f in logs[c]:
            if kind == "RX":
                rxs[int(f.get("n", "-1"))].append((t, f))
            elif kind == "TX":
                n = int(f.get("n", "-1"))
                for j in range(int(f.get("adus", "1"))):
                    ttx[n + j] = max(ttx.get(n + j, -1), t)
    dtx = defaultdict(list)
    for d in ("fridge", "rack"):
        for t, kind, f in logs[d]:
            if kind == "TX":
                dtx[int(f.get("rule", "-1"))].append((t, f))
    worst = None
    for c, op, a in plan.requests():
        if a.expect not in ("reply", "exc01", "exc02") or a.n not in ttx:
            continue
        if len(rxs[a.n]) != 1 or not dtx[a.n]:
            continue
        rx_t, rx_f = rxs[a.n][0]
        pdu = rx_f.get("hex", "")[14:]
        match = next((x for x in dtx[a.n] if x[1].get("hex", "")[2:-4] == pdu), None)
        if match is None:
            continue
        value = rx_t - int(match[1].get("end", "0"))
        if worst is None or value > worst:
            worst = value
    res["R7"] = {"worst": worst, "n": 1}
    # R19: most pipeline REQ lines of the other client between arrival and its own service.
    reqs = defaultdict(list)
    for d in ("fridge", "rack"):
        for t, kind, f in logs[d]:
            if kind == "REQ":
                reqs[int(f.get("rule", "-1"))].append(t)
    pipelines = [(c, op) for c in CLIENTS for op in plan.ops[c] if op.event in ("pipe4", "pipe8")]
    far = res.setdefault("R19", {"worst": 0, "n": 0})
    for c, op, a in plan.requests():
        if op.event != "pipe_other" or a.n not in ttx or not reqs.get(a.n):
            continue
        pip = max(((pc, po) for pc, po in pipelines if pc != c and po.t_ms <= op.t_ms),
                  key=lambda x: x[1].t_ms, default=None)
        if pip is None:
            continue
        arrival = ttx[a.n] + 5000
        own_t = min(reqs[a.n])
        count = sum(1 for x in pip[1].adus for rt in reqs.get(x.n, ()) if arrival < rt < own_t)
        far["n"] += 1
        far["worst"] = max(far["worst"], count)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway", type=Path, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=2)
    ap.add_argument("--seeds", default="1-1000")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args(argv)
    first, _, last = a.seeds.partition("-")
    seeds = list(range(int(first), int(last or first) + 1))
    out = a.out.parent / (a.out.stem + "-runs")
    out.mkdir(parents=True, exist_ok=True)
    binary = twin_run.build(a.gateway, out / ".twin-build")
    best = {}
    passed = 0
    failed_seeds = {}

    def note(key, value, seed):
        if value is None:
            return
        cur = best.get(key)
        if cur is None or value > cur["worst"] or (key in ("R5", "R18_served") and value < cur["worst"]):
            best[key] = {"worst": value, "seed": seed}

    def one(seed):
        where = out / f"s{seed}"
        wrong = twin_run.run(binary, seed, a.level, where)
        if wrong:
            return seed, None, None, ["no END line"]
        bad = sorted(k for k, v in cg_checks.judge(where, seed, a.level).items() if v.status != "pass")
        m = cg06_flight.margins_of(where, seed, a.level)
        x = extra_margins(where, seed, a.level)
        shutil.rmtree(where)
        return seed, m, x, bad

    for i in range(0, len(seeds), 100):
        chunk = seeds[i:i + 100]
        with ThreadPoolExecutor(a.jobs) as pool:
            rows = list(pool.map(one, chunk))
        for seed, m, x, bad in rows:
            if bad:
                failed_seeds[seed] = bad
                continue
            passed += 1
            if m is None:
                continue
            note("R16", m["R16"]["worst"], seed)
            note("R17", m["R17"]["worst"], seed)
            note("R20", m["R20"]["worst"], seed)
            note("R21", m["R21"]["worst"], seed)
            if m["R18"].get("worst") is not None:
                note("R18_0x06", m["R18"]["worst"], seed)
            if m["R18"].get("min_served") is not None:
                cur = best.get("R18_served")
                if cur is None or m["R18"]["min_served"] < cur["worst"]:
                    best["R18_served"] = {"worst": m["R18"]["min_served"], "seed": seed}
            if x["R5"]["worst"] is not None:
                cur = best.get("R5")
                if cur is None or x["R5"]["worst"] < cur["worst"]:
                    best["R5"] = {"worst": x["R5"]["worst"], "seed": seed}
            if x["R7"]["worst"] is not None:
                cur = best.get("R7")
                if cur is None or x["R7"]["worst"] > cur["worst"]:
                    best["R7"] = {"worst": x["R7"]["worst"], "seed": seed}
            if "R19" in x:
                cur = best.get("R19")
                if cur is None or x["R19"]["worst"] > cur["worst"]:
                    best["R19"] = {"worst": x["R19"]["worst"], "seed": seed}
    doc = {"gateway": str(a.gateway), "level": a.level, "seeds": [seeds[0], seeds[-1]],
           "passed": passed, "total": len(seeds), "failed_seeds": failed_seeds, "worst": best}
    a.out.write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(doc, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())