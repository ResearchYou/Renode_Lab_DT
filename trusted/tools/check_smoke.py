#!/usr/bin/env python3
"""Count what the trusted logs of one run hold against its plan.  Not a validator: it judges nothing.

    check_smoke.py OUT        # OUT as gen_resc.py and the run left it

Prints the END line of every trusted node, a table per event kind (planned, sent by a client,
seen by a device, answered), the requests without a response, the pauses inside cut replies at the
devices and at the gateway, and what happened to pipelines, closes and reconnects.
"""
from __future__ import annotations

import argparse
import copy
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from trusted.model.cg_plan import CLIENTS, EVENTS, MAC, Plan, draw  # noqa: E402

DEVICES = ("fridge", "rack")
LINE = re.compile(r"^(\d+) ([A-Z_]+)\b ?(.*)$")
FIELD = re.compile(r"(\w+)=([^ ]*)")


def parse_log(text: str) -> list[tuple[int, str, dict[str, str]]]:
    """(time in us, kind, fields) of every line that has the form of a trusted log line."""
    out = []
    for line in text.splitlines():
        m = LINE.match(line.strip("\r"))
        if m:
            out.append((int(m[1]), m[2], dict(FIELD.findall(m[3]))))
    return out


def tcp_frames(text: str) -> list[dict]:
    """The TCP segments of frames.txt: time, source and destination MAC, flags, payload length."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 3:
            continue
        f = bytes.fromhex(parts[2])
        if len(f) < 54 or f[12:14] != b"\x08\x00" or f[23] != 6:
            continue
        ihl = 4 * (f[14] & 15)
        total = int.from_bytes(f[16:18], "big")
        tcp = 14 + ihl
        flags = f[tcp + 13]
        out.append({"t": int(parts[0]), "src": f[6:12].hex(), "dst": f[0:6].hex(),
                    "flags": "".join(n for bit, n in ((2, "S"), (1, "F"), (4, "R"), (16, "A")) if flags & bit),
                    "payload": total - ihl - 4 * (f[tcp + 12] >> 4)})
    return out


def sent_numbers(log) -> set[int]:
    out: set[int] = set()
    for _, kind, f in log:
        if kind == "TX" and "adus" in f:
            out.update(range(int(f["n"]), int(f["n"]) + int(f["adus"])))
    return out


def filtered_counts(plan: Plan, keep) -> dict[str, int]:
    part = copy.copy(plan)
    part.ops = {c: [op for op in plan.ops[c] if keep(c, op)] for c in CLIENTS}
    return part.counts()


def event_table(plan: Plan, logs: dict) -> list[tuple[str, int, int, int, str]]:
    """(event, planned, sent by the clients, seen by a device, answered/ADUs) per planned event kind."""
    sent = {c: sent_numbers(logs[c]) for c in CLIENTS}
    closes = {c: sum(1 for _, k, f in logs[c] if k == "CLOSE" and f.get("ev") == "reconn_clean") for c in CLIENTS}
    seen = {int(f["rule"]) for d in DEVICES for _, k, f in logs[d] if k == "REQ"}
    answered = {int(f["n"]) for c in CLIENTS for _, k, f in logs[c] if k == "RX"}
    planned = plan.counts()

    def was_sent(c, op):
        if op.adus:
            return op.adus[0].n in sent[c]
        if op.event == "reconn_clean" and closes[c] > 0:
            closes[c] -= 1
            return True
        return False

    client = filtered_counts(plan, was_sent)
    device = filtered_counts(plan, lambda c, op: any(a.n in seen for a in op.adus))
    rows = []
    for name in EVENTS:
        if not planned[name]:
            continue
        adus = [a for _, op, a in plan.requests() if op.event == name]
        rows.append((name, planned[name], client[name], device[name],
                     f"{sum(a.n in answered for a in adus)}/{len(adus)}"))
    return rows


def pauses(logs: dict) -> dict:
    """The pauses inside cut replies, at the device that sent them and at the gateway that read them."""
    replies = [(t, f) for d in DEVICES for t, k, f in logs[d] if k == "TX"]
    heard = [(t, f) for t, k, f in logs["gw"] if k == "SMOKE" and "maxgap" in f]
    device, gateway, unmatched, whole = [], [], 0, []
    for t, f in replies:
        match = next(((th, g) for th, g in heard if t <= th <= t + 30000 and g["n"] == f["n"]), None)
        gaps = [int(x) for x in match[1].get("gaps", "").split(",") if x] if match else []
        if int(f["parts"]) == 1:
            if match:
                whole.append(int(match[1]["maxgap"]))
            continue
        device.append(int(f["gap"]))
        if not match:
            unmatched += 1
        else:
            gateway += gaps if len(gaps) == int(f["parts"]) - 1 else [int(match[1]["maxgap"])]
    return {"cut": len(device), "unmatched": unmatched, "device": device, "gateway": gateway, "whole": whole}


def twin_skew(logs: dict) -> list[int]:
    """How far apart in us the two clients sent each twin pair."""
    at = [[t for t, k, f in logs[c] if k == "TX" and f.get("ev") == "twin"] for c in CLIENTS]
    return [abs(a - b) for a, b in zip(*at)]


def report(out: Path) -> list[str]:
    logs = {n: parse_log((out / f"{n}.log").read_text(errors="replace")) for n in (*CLIENTS, *DEVICES, "gw")}
    head = next((f for _, k, f in logs["scada"] if k == "BOOT"), None)
    if head is None:
        return ["no BOOT line in scada.log"]
    plan = draw(int(head["seed"]), int(head["level"]))
    lines = [f"== seed {plan.seed} level {plan.level}"]
    for node in (*CLIENTS, *DEVICES):
        text = (out / f"{node}.log").read_text(errors="replace").splitlines()
        stat = next((s for s in reversed(text) if " STAT " in s), "no STAT")
        lines.append(f"end {node}: {text[-1].strip() if text else '(empty)'} | {stat.strip()}")
    lines.append("event planned sent device answered")
    for name, planned, client, device, ans in event_table(plan, logs):
        lines.append(f"{name:13} {planned:4} {client:4} {device:4} {ans}")
    skew = twin_skew(logs)
    lines.append(f"twin pairs={len(skew)} largest start difference={max(skew, default=0)} us")
    missing: dict[str, int] = {}
    for c in CLIENTS:
        for _, k, f in logs[c]:
            if k == "NORESP":
                missing[f["ev"]] = missing.get(f["ev"], 0) + 1
    lines.append("NORESP " + (" ".join(f"{k}={v}" for k, v in missing.items()) or "none"))
    p = pauses(logs)
    for where in ("device", "gateway"):
        v = p[where]
        if v:
            outside = sum(not 300 <= x <= 860 for x in v)
            lines.append(f"pause {where}: cut replies={p['cut']} pauses={len(v)} min={min(v)} max={max(v)} us, "
                         f"outside 300..860: {outside}")
    lines.append(f"cut replies not found at the gateway: {p['unmatched']}; largest gap in whole replies at the "
                 f"gateway: {max(p['whole'], default=0)} us")
    frames = tcp_frames((out / "frames.txt").read_text(errors="replace"))
    for c in CLIENTS:
        kinds = [k for _, k, _ in logs[c]]
        lines.append(f"tcp {c}: CONNECTED={kinds.count('CONNECTED')} CONNFAIL={kinds.count('CONNFAIL')} "
                     f"CLOSE={kinds.count('CLOSE')} EOF={kinds.count('EOF')} "
                     f"CLOSED_BY_SERVER={kinds.count('CLOSED_BY_SERVER')} NOCLOSE={kinds.count('NOCLOSE')} "
                     f"RXBAD={kinds.count('RXBAD')}")
        rows = logs[c]
        for i, (t, k, f) in enumerate(rows):
            if k == "CLOSE":
                after = next((g for _, kk, g in rows[i + 1:] if kk in ("CONNECTED", "CONNFAIL")), {})
                lines.append(f"  close t={t} ev={f['ev']} -> took={after.get('took')} us "
                             f"errno={after.get('errno', '0')}")
            if k == "TX" and f.get("ev") in ("pipe4", "pipe8"):
                ns = range(int(f["n"]), int(f["n"]) + int(f["adus"]))
                got = [int(g["n"]) for _, kk, g in rows if kk == "RX" and int(g["n"]) in ns]
                lines.append(f"  {f['ev']} t={t} sent={f['sent']} bytes responses={len(got)}/{len(ns)} "
                             f"in_order={got == sorted(got)}")
    mac = {address: node for node, address in MAC.items()}
    flags: dict[str, int] = {}
    for f in frames:
        for letter in "SFR":
            if letter in f["flags"]:
                key = f"{mac.get(f['src'], f['src'])}:{letter}"
                flags[key] = flags.get(key, 0) + 1
    lines.append(f"frames: {len(frames)} TCP segments; flags by sender " +
                 " ".join(f"{k}={v}" for k, v in sorted(flags.items())))
    lines.append("largest TCP payload by sender " + " ".join(
        f"{mac.get(s, s)}={max(f['payload'] for f in frames if f['src'] == s)}"
        for s in sorted({f["src"] for f in frames})))
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Count the trusted logs of a ColdGate run against its plan.")
    ap.add_argument("out", type=Path)
    print("\n".join(report(ap.parse_args(argv).out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
