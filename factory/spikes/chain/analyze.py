#!/usr/bin/env python3
"""Numbers of the VoltChain chain spike from the node logs of each run.

    analyze.py --results results --out results/summary.json

A run is a directory under --results with a `meta` file ("<virtual s> <quantum us> <wall s>
<peak KiB> <rc>", written by run_spike.sh) and n<i>.log files in the firmware's format
(node/src/main.c): "<line> t_us=<t> TX|RX|SHORT <hex>", "T n<i> t_us=<t>", "DROPPED <n>".
The experiment is the run name's prefix (e1q100-2 -> e1).

Every latency is a difference of two stamps of one machine's clock, except the physics
broadcast's receive-minus-send, which mixes two clocks and is reported with its trend
(first against last tenth of the run) so a drift between the clocks shows.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import statistics

CHAIN_LINE, DOWN_LINE, PHYS_LINE = "3", "1", "0"
BACK_HOP = 7          # each of the 7 holds (n1..n3 down, n4, n3..n1 up) adds 1
HOLDS = 7             # n1, n2, n3 down; n4 turn; n3, n2, n1 up
CYCLE_US = 50_000
PHYS_PERIOD_US = 10_000
PHYS_VALUE = 1234
PDU_REQ, PDU_RSP = 0x5A, 0xA5
BREAK_US = (5_000_000, 5_800_000)
IN_FLIGHT_US = 100_000  # a frame sent this close to the end may still be on its way
EXP_NODES = {"e1": range(0, 5), "e2": range(1, 6), "e3": range(0, 5), "e4": range(0, 6)}

EVENT_RE = re.compile(r"^([013]) t_us=(\d+) (TX|RX|SHORT)((?: [0-9a-f]{2})*)$")
TICK_RE = re.compile(r"^T n(\d) t_us=(\d+)$")
DROP_RE = re.compile(r"^DROPPED (\d+)$")


def parse(text: str) -> dict:
    """One node log -> {"events": [(line, t_us, ev, bytes)], "ticks": [t_us], "dropped": n}."""
    out: dict = {"events": [], "ticks": [], "dropped": 0}
    for raw in text.splitlines():
        s = raw.strip()
        if m := EVENT_RE.match(s):
            out["events"].append((m[1], int(m[2]), m[3], bytes.fromhex(m[4].replace(" ", ""))))
        elif m := TICK_RE.match(s):
            out["ticks"].append(int(m[2]))
        elif m := DROP_RE.match(s):
            out["dropped"] += int(m[1])
    return out


def stats(values: list[int]) -> dict:
    if not values:
        return {"n": 0, "median": None, "p95": None, "min": None, "max": None}
    v = sorted(values)
    return {"n": len(v), "median": statistics.median(v),
            "p95": v[min(len(v) - 1, math.ceil(0.95 * len(v)) - 1)], "min": v[0], "max": v[-1]}


def xor_ok(frame: bytes) -> bool:
    x = 0
    for b in frame[:-1]:
        x ^= b
    return x == frame[-1]


def seq16(frame: bytes) -> int:
    return int.from_bytes(frame[:2], "big")


def chain(logs: dict[int, dict], seconds: float) -> dict:
    """E1/E3: round trips and lost frames on n0's clock, hold times on each CMU's clock."""
    n0 = logs[0]["events"]
    sent = {seq16(d): t for ln, t, ev, d in n0 if ln == CHAIN_LINE and ev == "TX" and len(d) == 4}
    back = {seq16(d): t for ln, t, ev, d in n0
            if ln == CHAIN_LINE and ev == "RX" and len(d) == 4 and d[2] == BACK_HOP and xor_ok(d)}
    bad = sum(1 for ln, _, ev, d in n0 if ln == CHAIN_LINE and ev == "RX"
              and not (len(d) == 4 and d[2] == BACK_HOP and xor_ok(d)))
    end_us = seconds * 1_000_000
    due = {s: t for s, t in sent.items() if t < end_us - IN_FLIGHT_US}
    rtt = {s: back[s] - due[s] for s in due if s in back}
    holds: dict[int, dict[int, int]] = {}  # node -> seq*16+hop -> hold
    for node in range(1, 5):
        rx_at = {}
        hold = {}
        for ln, t, ev, d in logs.get(node, {"events": []})["events"]:
            if len(d) != 4 or ln not in (CHAIN_LINE, DOWN_LINE):
                continue
            key = (seq16(d), d[2])
            if ev == "RX":
                rx_at[key] = t
            elif ev == "TX" and (key[0], key[1] - 1) in rx_at:
                hold[key[0] * 16 + key[1]] = t - rx_at[(key[0], key[1] - 1)]
        holds[node] = hold
    all_holds = [h for node in holds.values() for h in node.values()]
    links = []
    for s, r in rtt.items():
        hs = [h for node in holds.values() for k, h in node.items() if k // 16 == s]
        if len(hs) == HOLDS:
            links.append((r - sum(hs)) / (HOLDS + 1))
    res = {
        "sent": len(sent), "due": len(due), "round_trips": len(rtt), "bad_frames_at_n0": bad,
        "lost": sorted(s for s in due if s not in back),
        "round_trip_us": stats(list(rtt.values())),
        "hold_us": stats(all_holds),
        "hold_us_per_node": {n: stats(list(h.values())) for n, h in holds.items()},
        "link_us": stats([round(x) for x in links]),
    }
    return res


def break_window(logs: dict[int, dict], res: dict) -> dict:
    """E3: which frames the 5.0-5.8 s break of chain23 cost, and what got through."""
    n0 = logs[0]["events"]
    sent = {seq16(d): t for ln, t, ev, d in n0 if ln == CHAIN_LINE and ev == "TX" and len(d) == 4}
    lost = set(res["lost"])
    good = sorted((t, s) for s, t in sent.items() if s not in lost and s in sent)
    before = [x for x in good if x[0] < BREAK_US[0]]
    after = [x for x in good if x[0] >= BREAK_US[0] and sent[x[1]] > max(
        (sent[s] for s in lost), default=0)]
    shorts = {n: [(ln, t, d.hex()) for ln, t, ev, d in log["events"] if ev == "SHORT"]
              for n, log in logs.items()}
    return {
        "lost_seqs": sorted(lost),
        "lost_sent_us": [sent[s] for s in sorted(lost)],
        "last_good_before": {"seq": before[-1][1], "sent_us": before[-1][0]} if before else None,
        "first_good_after": {"seq": after[0][1], "sent_us": after[0][0]} if after else None,
        "short_frames": {n: s for n, s in shorts.items() if s},
    }


def physics(logs: dict[int, dict], seconds: float) -> dict:
    """E2/E4: n5's 10 ms broadcast as n1..n4 got it."""
    tx = {int.from_bytes(d[:4], "big"): t for ln, t, ev, d in logs[5]["events"]
          if ln == PHYS_LINE and ev == "TX" and len(d) == 8}
    end_us = seconds * 1_000_000
    due = {s for s, t in tx.items() if t < end_us - IN_FLIGHT_US}
    out = {"sent": len(tx), "receivers": {}}
    for node in range(1, 5):
        got = [(int.from_bytes(d[:4], "big"), t, d) for ln, t, ev, d in logs[node]["events"]
               if ln == PHYS_LINE and ev == "RX" and len(d) == 8]
        seqs = [s for s, _, _ in got]
        stamps = [t for _, t, _ in got]
        delta = [t - tx[s] for s, t, _ in got if s in tx]
        tenth = max(len(delta) // 10, 1)
        out["receivers"][node] = {
            "received": len(got),
            "lost": len(due - set(seqs)),
            "duplicates": len(seqs) - len(set(seqs)),
            "out_of_order": sum(b <= a for a, b in zip(seqs, seqs[1:])),
            "bad": sum(not xor_ok(d) or int.from_bytes(d[4:6], "big") != PHYS_VALUE
                       for _, _, d in got),
            "period_us": stats([b - a for a, b in zip(stamps, stamps[1:])]),
            "rx_minus_tx_us": stats(delta),
            "rx_minus_tx_first_tenth_median": statistics.median(delta[:tenth]) if delta else None,
            "rx_minus_tx_last_tenth_median": statistics.median(delta[-tenth:]) if delta else None,
        }
    rs = out["receivers"].values()
    out.update(lost=sum(r["lost"] for r in rs), duplicates=sum(r["duplicates"] for r in rs),
               out_of_order=sum(r["out_of_order"] for r in rs), bad=sum(r["bad"] for r in rs))
    return out


def pdu(logs: dict[int, dict]) -> dict:
    """E4: n0's 100 ms request on USART1 and n5's answer, on n0's clock. The seq is 8 bits and
    wraps, so an answer pairs with the latest request of its seq before it."""
    last_req: dict[int, int] = {}
    lat = []
    requests = 0
    for ln, t, ev, d in logs[0]["events"]:
        if ln != DOWN_LINE or len(d) != 2:
            continue
        if ev == "TX" and d[0] == PDU_REQ:
            requests += 1
            last_req[d[1]] = t
        elif ev == "RX" and d[0] == PDU_RSP and d[1] in last_req:
            lat.append(t - last_req.pop(d[1]))
    return {"requests": requests, "answers": len(lat), "round_trip_us": stats(lat),
            "answered_by_n5": sum(1 for ln, _, ev, _ in logs[5]["events"]
                                  if ln == DOWN_LINE and ev == "TX")}


def read_meta(path: pathlib.Path) -> dict:
    try:
        secs, q, wall, peak, rc = path.read_text().split()[:5]
    except (OSError, ValueError):
        return {}
    meta = {"seconds": float(secs), "quantum_us": int(q), "wall_s": float(wall),
            "peak_gib": round(int(peak) / 2**20, 3), "rc": int(rc)}
    meta["wall_s_per_virtual_s"] = round(meta["wall_s"] / meta["seconds"], 2)
    return meta


def analyze_run(run: pathlib.Path) -> dict:
    exp = run.name[:2]
    meta = read_meta(run / "meta")
    res: dict = {"exp": exp, **meta}
    logs = {n: parse((run / f"n{n}.log").read_text(errors="replace"))
            for n in EXP_NODES.get(exp, ()) if (run / f"n{n}.log").exists()}
    missing = [n for n in EXP_NODES.get(exp, ()) if n not in logs]
    if missing or not meta:
        res["error"] = f"missing logs {missing}" if missing else "no meta"
        return res
    res["log_lines_dropped"] = sum(log["dropped"] for log in logs.values())
    res["ticks"] = {n: len(log["ticks"]) for n, log in logs.items()}
    if exp in ("e1", "e3", "e4"):
        res["chain"] = chain(logs, meta["seconds"])
    if exp == "e3":
        res["break"] = break_window(logs, res["chain"])
    if exp in ("e2", "e4"):
        res["physics"] = physics(logs, meta["seconds"])
    if exp == "e4":
        res["pdu"] = pdu(logs)
    return res


def identical(runs: list[pathlib.Path]) -> bool | None:
    if len(runs) < 2:
        return None
    names = sorted(p.name for p in runs[0].glob("n*.log"))
    return bool(names) and all(
        sorted(p.name for p in r.glob("n*.log")) == names
        and all((r / n).read_bytes() == (runs[0] / n).read_bytes() for n in names)
        for r in runs[1:])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", required=True, type=pathlib.Path)
    ap.add_argument("--out", required=True, type=pathlib.Path)
    a = ap.parse_args()
    runs = sorted(p.parent for p in a.results.glob("*/meta"))
    summary: dict = {"runs": {r.name: analyze_run(r) for r in runs}, "identical": {}}
    for phase in sorted({r.name.rsplit("-", 1)[0] for r in runs if "-" in r.name}):
        summary["identical"][phase] = identical([r for r in runs
                                                 if r.name.rsplit("-", 1)[0] == phase])
    a.out.write_text(json.dumps(summary, indent=1, default=str))
    for name, r in summary["runs"].items():
        c, p = r.get("chain", {}), r.get("physics", {})
        print(f"{name}: rc={r.get('rc')} wall/virt={r.get('wall_s_per_virtual_s')} "
              f"peak={r.get('peak_gib')}GiB {r.get('error', '')}"
              + (f" rtt={c['round_trip_us']} hold={c['hold_us']['median']} lost={len(c['lost'])}"
                 if c else "")
              + (f" phys lost={p['lost']} dup={p['duplicates']} ooo={p['out_of_order']}"
                 if p else ""))
    print("identical:", summary["identical"])
    return 0 if all("error" not in r for r in summary["runs"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
