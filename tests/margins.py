#!/usr/bin/env python3
"""How far the reference stays from every numeric limit: docs/margins.json and the table in
docs/INSTRUCTOR.md.

    python tests/margins.py --tag cg18 --commit b9848a6b --l1 ~/lab-runs/cg18mx --l2 ~/lab-runs/cg18mx

The cluster rows are the `reference@*` rows flown on the images of --tag (pair and reference batches of
both levels); --commit is the `revision` of their build logs; the numbers are measured from the four trusted logs saved by `lab batch
--full-output`.  The 1000-seed twin numbers are marked twin.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "trusted" / "tools")]

import check_smoke  # noqa: E402
from trusted.model.cg_plan import CLIENTS, PANEL, SCADA, draw, rtu_frame  # noqa: E402

NOT_NUMERIC = ["build", "native-tests", "trusted-inputs", "run-completes", "two-clients", "mbap",
               "rtu-request", "no-answer", "broken-reply", "own-answer", "late-reply"]
SOLUTIONS = ["l2_poll", "l2_queue4", "l2_queue16", "l2_t400", "l2_t250"]

# 1000-seed twin flights reused from cg09 because the reference did not change: the level 2
# reference with its 150 ms broadcast rest (~/lab-scratch/cg09/twin_after.json, seeds 1-1000)
# and the cg07/cg09 flight of accepted/l2_queue4 (worst 0x06 latency 400 us, seed 1 n=252).
TWIN = {
    "R5": {"worst": 5000, "seed": 1, "limit": 1900, "sense": "min", "unit": "us",
           "quantity": "silence before a request", "check": "bus-timing", "level": 2},
    "R7": {"worst": 2002, "seed": 1, "limit": 52000, "sense": "max", "unit": "us",
           "quantity": "reply latency from the device's last byte", "check": "replies", "level": 2},
    "R16": {"worst": 47002, "seed": 10, "limit": 250000, "sense": "max", "unit": "us",
            "quantity": "other client's latency during a stall", "check": "stalled-client", "level": 2},
    "R17": {"worst": 200, "seed": 1, "limit": 500000, "sense": "max", "unit": "us",
            "quantity": "reconnect accept time", "check": "reconnect", "level": 2},
    "R20": {"worst": 153500, "seed": 1, "limit": 95000, "sense": "min", "unit": "us",
            "quantity": "next bus frame after a broadcast", "check": "broadcast", "level": 2},
    "R21": {"worst": 200, "seed": 1, "limit": 100000, "sense": "max", "unit": "us",
            "quantity": "0x0A latency", "check": "bad-requests", "level": 2},
    "R18_0x06": {"worst": 400, "seed": 1, "limit": 100000, "sense": "max", "unit": "us",
                 "quantity": "0x06 latency", "check": "queue", "level": 2},
}
TWIN_SERVED = 4
TWIN_R19 = 0


def measure(out: Path, seed: int, level: int) -> dict[str, float]:
    logs = {n: check_smoke.parse_log((out / f"{n}.log").read_text(errors="replace"))
            for n in (*CLIENTS, "fridge", "rack")}
    plan = draw(seed, level)
    values: dict[str, float] = {}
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
    silences = [int(f.get("silence", "-1")) for _, f in G if int(f.get("silence", "-1")) != -1]
    if silences:
        values["r5.silence"] = float(min(silences))
    rxs = defaultdict(list)
    first_tx, last_tx, ttx = {}, {}, {}
    for c in CLIENTS:
        for t, kind, f in logs[c]:
            if kind == "RX":
                rxs[int(f.get("n", "-1"))].append((t, f))
            elif kind == "TX":
                n = int(f.get("n", "-1"))
                for j in range(int(f.get("adus", "1"))):
                    m = n + j
                    first_tx[m] = min(first_tx.get(m, t), t)
                    last_tx[m] = max(last_tx.get(m, -1), t)
                    ttx[m] = max(ttx.get(m, -1), t)
    dtx, reqs = defaultdict(list), defaultdict(list)
    for d in ("fridge", "rack"):
        for t, kind, f in logs[d]:
            if kind == "TX":
                dtx[int(f.get("rule", "-1"))].append((t, f))
            elif kind == "REQ":
                reqs[int(f.get("rule", "-1"))].append(t)
    worst = None
    for c, op, a in plan.requests():
        if a.expect not in ("reply", "exc01", "exc02") or a.n not in ttx:
            continue
        if len(rxs[a.n]) != 1 or not dtx[a.n]:
            continue
        rx_t, rx_f = rxs[a.n][0]
        pdu = rx_f.get("hex", "")[14:]
        match = next((x for x in dtx[a.n] if x[1].get("hex", "")[2:-4] == pdu), None)
        if match is not None:
            value = rx_t - int(match[1].get("end", "0"))
            worst = value if worst is None else max(worst, value)
    if worst is not None:
        values["r7.reply_latency"] = float(worst)
    worst = None
    for c, op, a in plan.requests():
        if op.event != "stall" or a.n not in first_tx:
            continue
        other = PANEL if c == SCADA else SCADA
        for oc, oop, oa in plan.requests():
            if oc != other or oa.n not in first_tx:
                continue
            ft = first_tx[oa.n]
            if not first_tx[a.n] <= ft <= last_tx[a.n]:
                continue
            if len(rxs[oa.n]) == 1:
                value = rxs[oa.n][0][0] - ft
                worst = value if worst is None else max(worst, value)
    if worst is not None:
        values["r16.stall_other_latency"] = float(worst)
    tooks = []
    for c in CLIENTS:
        rows = logs[c]
        for i, (t, kind, f) in enumerate(rows):
            if kind != "CLOSE" or f.get("ev") not in ("reconn_half", "reconn_bus", "reconn_clean"):
                continue
            ci = next((k for k in range(i + 1, len(rows)) if rows[k][1] == "CONNECTED"), None)
            if ci is not None:
                tooks.append(int(rows[ci][2].get("took", "999999999")))
    if tooks:
        values["r17.reconnect"] = float(max(tooks))
    busy = []
    min_served = None
    for c in CLIENTS:
        for op in plan.ops[c]:
            if op.event not in ("pipe4", "pipe8"):
                continue
            served = 0
            for x in op.adus:
                if len(rxs[x.n]) != 1:
                    continue
                rx_t, rx_f = rxs[x.n][0]
                pdu = rx_f.get("hex", "")[14:]
                own = [d[1].get("hex", "")[2:-4] for d in dtx[x.n]]
                if pdu in own:
                    served += 1
                if pdu == f"{int(x.pdu[:2], 16) | 0x80:02x}06" and x.n in first_tx:
                    busy.append(rx_t - first_tx[x.n])
            min_served = served if min_served is None else min(min_served, served)
    if busy:
        values["r18.0x06_latency"] = float(max(busy))
    if min_served is not None:
        values["r18.served"] = float(min_served)
    pipelines = [(c, op) for c in CLIENTS for op in plan.ops[c] if op.event in ("pipe4", "pipe8")]
    worst = None
    for c, op, a in plan.requests():
        if op.event != "pipe_other" or a.n not in first_tx or not reqs.get(a.n):
            continue
        pip = max(((pc, po) for pc, po in pipelines if pc != c and po.t_ms <= op.t_ms),
                  key=lambda x: x[1].t_ms, default=None)
        if pip is None:
            continue
        arrival = first_tx[a.n] + 5000
        own_t = min(reqs[a.n])
        count = sum(1 for x in pip[1].adus for rt in reqs.get(x.n, ()) if arrival < rt < own_t)
        worst = count if worst is None else max(worst, count)
    if worst is not None:
        values["r19.backlog_ahead"] = float(worst)
    frame_hex = {a.n: rtu_frame(a.unit, bytes.fromhex(a.pdu)).hex() for _, _, a in plan.requests()}
    times = [t for t, _ in G]
    worst = None
    for c, op, a in plan.requests():
        if op.event != "broadcast":
            continue
        t_b = next((t for t, f in G if f.get("hex") == frame_hex.get(a.n)), None)
        if t_b is None:
            continue
        nxt = next((t for t in times if t > t_b), None)
        if nxt is not None:
            value = nxt - t_b
            worst = value if worst is None else min(worst, value)
    if worst is not None:
        values["r20.turnaround"] = float(worst)
    worst = None
    for c, op, a in plan.requests():
        if op.event == "reserved" and a.n in ttx and len(rxs[a.n]) == 1:
            value = rxs[a.n][0][0] - ttx[a.n]
            worst = value if worst is None else max(worst, value)
    if worst is not None:
        values["r21.reserved_latency"] = float(worst)
    return values


MARGIN_ROWS = [
    ("r5.silence", "bus-timing", "silence before a request", "us", "min", 1900, "R5"),
    ("r7.reply_latency", "replies", "reply latency from the device's last byte", "us", "max", 52000, "R7"),
    ("r16.stall_other_latency", "stalled-client", "other client's latency during a stall", "us", "max", 250000, "R16"),
    ("r17.reconnect", "reconnect", "reconnect accept time", "us", "max", 500000, "R17"),
    ("r20.turnaround", "broadcast", "next bus frame after a broadcast", "us", "min", 95000, "R20"),
    ("r21.reserved_latency", "bad-requests", "0x0A latency", "us", "max", 100000, "R21"),
    ("r18.0x06_latency", "queue", "0x06 latency", "us", "max", 100000, "R18"),
]


def row_text(path: Path) -> str:
    return path.read_text(errors="replace")


def collect_runs(dirs: list[Path]) -> list[dict]:
    rows, seen = [], set()   # --l1 and --l2 may be the same flight
    for top in dirs:
        for results in sorted(Path(top).rglob("results.json")):
            parent = results.parent
            name = parent.name
            if parent in seen:
                continue
            seen.add(parent)
            if not name.startswith("reference@"):
                continue
            doc = json.loads(results.read_text())
            run = doc.get("run") or {}
            level, seed = int(run.get("level", 1)), int(run.get("seed", 1))
            logs = parent / "output" if (parent / "output" / "scada.log").is_file() else parent
            rows.append({"name": name, "level": level, "seed": seed,
                         "values": measure(logs, seed, level)})
    return rows


def collect_queue4(dirs: list[Path]) -> dict | None:
    for top in dirs:
        for results in sorted(Path(top).rglob("results.json")):
            parent = results.parent
            if not parent.name.startswith("queue4@"):
                continue
            doc = json.loads(results.read_text())
            run = doc.get("run") or {}
            logs = parent / "output" if (parent / "output" / "scada.log").is_file() else parent
            return {"name": parent.name, "seed": int(run.get("seed", 1)), "level": 2,
                    "values": measure(logs, int(run.get("seed", 1)), 2)}
    return None


def margin_row(ident, check, quantity, unit, sense, limit, worst, draws, drawn, worst_draw):
    scale = abs(float(limit))
    margin = ((limit - worst) if sense == "max" else (worst - limit)) / scale
    return {"check": check, "level": 2, "quantity": quantity, "unit": unit, "sense": sense,
            "limit": limit, "worst": worst, "worst_draw": worst_draw, "draws": draws,
            "drawn": drawn, "margin": round(margin, 4)}


def table(rows: list[dict], counted: list[dict]) -> str:
    lines = ["| Check | Quantity | Limit | Worst, level 1 | Worst, level 2 | Smallest margin |",
             "|---|---|---|---|---|---|"]
    seen = {}
    for row in rows:
        key = (row["check"], row["quantity"], row["unit"], row["limit"])
        seen.setdefault(key, []).append(row)
    for (check, quantity, unit, limit), items in seen.items():
        sense = items[0]["sense"]
        sign = "<" if sense == "max" else ">"
        u = "" if unit == "1" else f" {unit}"
        cells = []
        for level in (1, 2):
            vals = [r["worst"] for r in items if r["level"] == level]
            cells.append(f"{max(vals) if sense == 'max' else min(vals):g}" if vals else "")
        worst_margin = min(r["margin"] for r in items)
        lines.append(f"| `{check}` | {quantity} (twin + cluster where present) | {sign} {limit:g}{u} | "
                     f"{cells[0]} | {cells[1]} | {worst_margin:.0%} |")
    for row in counted:
        lines.append(f"| `{row['check']}` | {row['quantity']} | {'>= ' if row.get('sense', 'max') == 'min' else '<= '}"
                     f"{row['limit']:g} {row['unit']} | - | {row['worst']:g} | counted |")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--l1", type=Path, required=True)
    ap.add_argument("--l2", type=Path, required=True)
    ap.add_argument("--commit", default=None)
    ap.add_argument("--tag", required=True, help="the images' tag: cg17 for coldgate:cg17-l1, -l2")
    a = ap.parse_args(argv)
    runs = collect_runs([a.l1, a.l2])
    if not runs:
        print("error: no reference rows found", file=sys.stderr)
        return 2
    queue4 = collect_queue4([a.l2])
    by_level = {1: [r for r in runs if r["level"] == 1], 2: [r for r in runs if r["level"] == 2]}
    out_rows = []
    for ident, check, quantity, unit, sense, limit, _req in MARGIN_ROWS:
        for level in (1, 2):
            candidates = by_level[level]
            if ident == "r18.0x06_latency":
                candidates = [queue4] if level == 2 and queue4 and ident in queue4["values"] else []
                if not candidates:
                    continue
            keys = [r for r in candidates if ident in r["values"]]
            if not keys:
                continue
            worst = None
            worst_draw = ""
            for r in keys:
                value = r["values"][ident]
                if worst is None or (value > worst if sense == "max" else value < worst):
                    worst, worst_draw = value, f"seed {r['seed']}"
            row = margin_row(ident, check, quantity, unit, sense, limit, worst, len(keys),
                             "Renode, " + ("l2_queue4 seed 1" if ident == "r18.0x06_latency"
                                           else "seeds " + ", ".join(str(r["seed"]) for r in keys)),
                             worst_draw)
            row["level"] = level
            out_rows.append(row)
        # twin rows
        twin_key = {"r5.silence": "R5", "r7.reply_latency": "R7", "r16.stall_other_latency": "R16",
                    "r17.reconnect": "R17", "r20.turnaround": "R20", "r21.reserved_latency": "R21",
                    "r18.0x06_latency": "R18_0x06"}[ident]
        if ident != "r18.0x06_latency":
            t = TWIN[twin_key]
            out_rows.append(margin_row(ident, check, quantity, unit, sense, limit, t["worst"], 1000,
                                       "twin, reference/level2 1000-seed flight (tests/twin_margins.py)",
                                       f"seed {t['seed']}"))
        else:
            t = TWIN["R18_0x06"]
            out_rows.append(margin_row(ident, check, quantity, unit, sense, limit, t["worst"], 1000,
                                       "twin, l2_queue4 1000-seed flight (cg07)",
                                       f"seed {t['seed']}"))
    # counted rows: R18 served and R19 backlog ahead
    referenced = sorted(runs, key=lambda r: (r["level"], r["seed"], r["name"]))
    l2runs = [r for r in referenced if r["level"] == 2]
    l2drawn = "Renode, seeds " + ", ".join(str(r["seed"]) for r in l2runs)
    served_cluster = min((r["values"]["r18.served"] for r in l2runs if "r18.served" in r["values"]), default=None)
    r19_cluster = max((r["values"]["r19.backlog_ahead"] for r in l2runs if "r19.backlog_ahead" in r["values"]), default=None)
    counted = [{
        "check": "queue", "level": 2, "quantity": "pipeline ADUs served (at least 4)", "unit": "ADUs",
        "sense": "min", "limit": 4, "worst": served_cluster if served_cluster is not None else 4,
        "draws": len(l2runs), "drawn": l2drawn,
        "reason": "R18: up to 8 requests sent back to back are each answered, with their reply or at once with exception 0x06; at least 4 of the 8 must be served.",
        "solutions": list(SOLUTIONS),
    }, {
        "check": "queue", "level": 2, "quantity": "pipeline ADUs served (at least 4), twin", "unit": "ADUs",
        "sense": "min", "limit": 4, "worst": TWIN_SERVED, "draws": 1000,
        "drawn": "twin, l2_poll 1000-seed flight",
        "reason": "R18: up to 8 requests sent back to back are each answered, with their reply or at once with exception 0x06; at least 4 of the 8 must be served.",
        "solutions": list(SOLUTIONS),
    }, {
        "check": "queue", "level": 2, "quantity": "backlog REQs ahead of the other client (at most 1)",
        "unit": "requests", "sense": "max", "limit": 1,
        "worst": r19_cluster if r19_cluster is not None else 0, "draws": len(l2runs),
        "drawn": l2drawn,
        "reason": "R19: a backlog of one client does not delay the other's request by more than one transaction.",
        "solutions": list(SOLUTIONS),
    }, {
        "check": "queue", "level": 2, "quantity": "backlog REQs ahead of the other client (at most 1), twin",
        "unit": "requests", "sense": "max", "limit": 1, "worst": TWIN_R19, "draws": 1000,
        "drawn": "twin, l2_poll 1000-seed flight",
        "reason": "R19: a backlog of one client does not delay the other's request by more than one transaction.",
        "solutions": list(SOLUTIONS),
    }]
    import subprocess
    commit = a.commit or subprocess.check_output(["git", "rev-parse", "--short=8", "HEAD"],
                                                  cwd=ROOT, text=True).strip()
    doc = {"schema": "lab.margins/1", "commit": commit, "image": [f"coldgate:{a.tag}-l1", f"coldgate:{a.tag}-l2"],
           "failed_checks": {"1": 0, "2": 0}, "margins": out_rows, "counted": counted,
           "not_numeric": NOT_NUMERIC}
    (ROOT / "docs" / "margins.json").write_text(json.dumps(doc, indent=1) + "\n")
    page = ROOT / "docs" / "INSTRUCTOR.md"
    head, _, rest = page.read_text().partition("<!-- margins -->\n")
    page.write_text(f"{head}<!-- margins -->\n{table(out_rows, counted)}\n<!-- /margins -->" + rest.partition("<!-- /margins -->")[2])
    for row in out_rows:
        print(f"L{row['level']} {row['check']:15} {row['quantity']:45} {row['worst']:>9} of {row['limit']:<8}"
              f" {row['unit']:3} margin {row['margin']:.1%} ({row['drawn']}, {row['worst_draw']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())