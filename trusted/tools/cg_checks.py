#!/usr/bin/env python3
"""Checks of a ColdGate run, as functions over the four trusted logs.

    cg_checks.py OUT --seed N [--level 1|2]
    judge(OUT, seed, level=1) -> {check name: Verdict}

A check judges what its requirement in SPEC section 3 says and reports the first problem with the
n= of the request where there is one, and how many things it judged.  At level 2 the nine level 1
checks judge every request whose kind they own (by the plan's expect field: reply, exc01 and exc02
are answered; the level 2 kinds are owned by the six level 2 checks instead) and six checks for
R15 to R22 are added.
"""
from __future__ import annotations

import argparse
import bisect
import sys
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import check_smoke  # noqa: E402
from trusted.model.cg_plan import CLIENTS, PANEL, SCADA, draw, rtu_frame, crc16  # noqa: E402

NODES = ("scada", "panel", "fridge", "rack")
DEVICES = ("fridge", "rack")
DEAD = ("silent", "absent")
BROKEN = ("bad_crc", "truncated", "wrong_addr", "wrong_func")
SILENCE_US = 1900  # SPEC correction 13: R5 accepts 1.9 ms (MB-SL 3.5 characters at 19200 less 100 us)
L1_CHECKS = ("run-completes", "two-clients", "mbap", "rtu-request", "bus-timing", "replies",
             "no-answer", "broken-reply", "own-answer")
L2_CHECKS = ("late-reply", "stalled-client", "reconnect", "queue", "broadcast", "bad-requests")
CHECKS = L1_CHECKS + L2_CHECKS
RECONN = ("reconn_half", "reconn_bus", "reconn_clean")
# The check that owns each event kind when the client never got to send a request (its TX line is
# missing): a held-up client fails there instead of escaping by starving the plan.
KIND_OWNER = {
    "split": "mbap",
    "silent": "no-answer", "absent": "no-answer",
    "bad_crc": "broken-reply", "truncated": "broken-reply",
    "wrong_addr": "broken-reply", "wrong_func": "broken-reply",
    "exc01": "replies", "exc02": "replies",
}
L2_OWNER = {
    "late": "late-reply", "late_repeat": "late-reply",
    "stall": "stalled-client",
    "reconn_half": "reconnect", "reconn_bus": "reconnect", "reconn_clean": "reconnect",
    "after_reconn": "reconnect",
    "pipe4": "queue", "pipe8": "queue", "pipe_other": "queue",
    "broadcast": "broadcast", "bcast_follow": "broadcast",
    "reserved": "bad-requests", "proto_id": "bad-requests",
    "len300": "bad-requests", "len1": "bad-requests",
}


def owner_of(event: str) -> str:
    if event in L2_OWNER:
        return L2_OWNER[event]
    return KIND_OWNER.get(event, "own-answer")


@dataclass(frozen=True)
class Verdict:
    status: str
    why: str
    facts: int


def _verdict(problems: list[str], facts: int, empty: str = "") -> Verdict:
    if problems:
        return Verdict("fail", problems[0], facts)
    if facts == 0:
        return Verdict("fail", empty or "nothing judged", 0)
    return Verdict("pass", "", facts)


def _crc_ok(h: str) -> bool:
    try:
        data = bytes.fromhex(h)
    except ValueError:
        return False
    if len(data) < 4:
        return False
    return crc16(data[:-2]) == (data[-2] | (data[-1] << 8))


def _exc(a, code: str) -> str:
    return f"{int(a.pdu[:2], 16) | 0x80:02x}{code}"


def _end_ok(text: str, node: str) -> bool:
    lines = text.splitlines()
    return bool(lines) and lines[-1].strip().split()[-2:] == ["END", node]


def _pdu(rx_f: dict) -> str:
    return rx_f.get("hex", "")[14:]


def _own_pdus(dtx: dict, n: int) -> list[str]:
    return [pdu for _, _, pdu in dtx.get(n, ())]


def judge(out_dir: Path, seed: int, level: int = 1) -> dict[str, Verdict]:
    out = Path(out_dir)
    texts = {n: ((out / f"{n}.log").read_text(errors="replace")
                 if (out / f"{n}.log").is_file() else "") for n in NODES}
    logs = {n: check_smoke.parse_log(texts[n]) for n in NODES}
    plan = draw(seed, level)
    all_requests = plan.requests()
    requests = all_requests
    by_n = {a.n: (c, op, a) for c, op, a in requests}
    all_by_n = {a.n: (c, op, a) for c, op, a in all_requests}

    # client side
    all_rx = []                      # (client, time, fields) of the judged requests and n=-1
    rxs = {n: [] for n in by_n}
    ttx = {}
    first_tx = {}
    last_tx = {}
    ttx_conn = {}
    for c in CLIENTS:
        for t, kind, f in logs[c]:
            if kind == "RX":
                n = int(f.get("n", "-1"))
                if n == -1 or n in by_n:
                    all_rx.append((c, t, f))
                    if n in by_n:
                        rxs[n].append((t, f))
            elif kind == "TX":
                n = int(f.get("n", "-1"))
                conn = int(f.get("conn", "0"))
                for adus in range(int(f.get("adus", "1"))):
                    m = n + adus
                    if m in by_n:
                        ttx[m] = max(ttx.get(m, -1), t)
                        first_tx[m] = min(first_tx.get(m, t), t)
                        last_tx[m] = max(last_tx.get(m, -1), t)
                        ttx_conn[m] = conn

    # device side
    reqs = {n: [] for n in by_n}
    req_dev = {n: defaultdict(int) for n in by_n}
    dtx = {n: [] for n in by_n}
    all_tx_times = []
    pdu_rules = defaultdict(set)
    dropped_rules = set()
    for d in DEVICES:
        for t, kind, f in logs[d]:
            if kind == "REQ":
                n = int(f.get("rule", "-1"))
                if n in by_n:
                    reqs[n].append((t, f))
                    req_dev[n][d] += 1
            elif kind == "DROPPED":
                dropped_rules.add(int(f.get("rule", "-1")))
            elif kind == "TX":
                rule = int(f.get("rule", "-1"))
                pdu = f.get("hex", "")[2:-4]
                all_tx_times.append(t)
                pdu_rules[pdu].add(rule)
                if rule in by_n:
                    dtx[rule].append((t, f, pdu))
    all_tx_times.sort()

    # G: every frame the gateway put on the bus, on the fridge's clock.  A rack reply is matched to
    # the earliest unmatched rack TX of the same hex at or before the line (a write request echoes
    # its reply's bytes, so time matters when matching).
    rack_tx = defaultdict(deque)
    for t, kind, f in logs["rack"]:
        if kind == "TX":
            rack_tx[f.get("hex", "")].append(t)
    G = []
    for t, kind, f in logs["fridge"]:
        if kind != "RX":
            continue
        h = f.get("hex", "")
        dq = rack_tx.get(h)
        if dq and dq[0] <= t + 1000:
            dq.popleft()
        else:
            G.append((t, f))

    frame_hex = {n: rtu_frame(a.unit, bytes.fromhex(a.pdu)).hex()
                 for n, (_, _, a) in all_by_n.items()}
    all_frames = set(frame_hex.values())
    frame_to_n = defaultdict(list)
    for n, h in frame_hex.items():
        frame_to_n[h].append(n)
    # late and late_repeat carry the same RTU frame; assign an occurrence to the request whose
    # device REQ line has that time.
    on_bus = {n: [] for n in by_n}
    for t, f in G:
        h = f.get("hex", "")
        cands = [n for n in frame_to_n.get(h, ()) if n in on_bus]
        if not cands:
            continue
        if len(cands) == 1:
            on_bus[cands[0]].append((t, f))
            continue

        def near(n: int) -> bool:
            return any(abs(rt - t) <= 5000 for rt, _ in reqs[n])
        pick = next((n for n in cands if near(n) and not any(abs(ot - t) <= 5000 for ot, _ in on_bus[n])),
                    None)
        if pick is None:
            pick = next((n for n in cands if near(n)), cands[0])
        on_bus[pick].append((t, f))

    def line_n(f) -> str:
        ns = frame_to_n.get(f.get("hex", ""))
        return f"n={ns[0]}" if ns else "n=-1"

    never_sent = sorted(n for n in by_n if n not in ttx)
    owner_problems: dict[str, list[str]] = defaultdict(list)
    for n in never_sent:
        _, op, _ = by_n[n]
        owner_problems[owner_of(op.event)].append(f"n={n} {op.event}: never sent: the client was held up")

    v: dict[str, Verdict] = {}

    # run-completes
    bad = [f"{n}.log has no END {n}" for n in NODES if not _end_ok(texts[n], n)]
    v["run-completes"] = _verdict(bad, 4)

    # two-clients (R1, SPEC correction 16)
    problems, judged_tx = [], 0
    for c in CLIENTS:
        connected = any(k == "CONNECTED" and int(f.get("took", "999999999")) <= 500000
                        for _, k, f in logs[c])
        if not connected:
            problems.append(f"{c}: no CONNECTED within 500 ms")
        if any(k == "CONNFAIL" for _, k, f in logs[c]):
            problems.append(f"{c}: CONNFAIL")
        rows = logs[c]
        for i, (t, kind, f) in enumerate(rows):
            if kind != "TX" or f.get("ev") in L2_OWNER:
                continue
            judged_tx += 1
            ok = False
            for rt, rkind, _ in rows[i + 1:]:
                if rkind == "RX" and rt - t <= 2_000_000:
                    ok = True
                    break
                if rkind == "END":
                    ok = rt - t <= 2_000_000
                    break
            if not ok:
                problems.append(f"{c}: no response within 2 s of TX at {t}")
    v["two-clients"] = _verdict(problems, judged_tx, "a client was never answered")

    # mbap (R2, R3)
    problems = []
    for _, t, f in all_rx:
        n = int(f.get("n", "-1"))
        if n == -1:
            problems.append("a response with a transaction id no request has")
            continue
        _, op, a = by_n[n]
        h = f.get("hex", "")
        if len(h) < 14:
            problems.append(f"n={n} short response {h}")
            continue
        if h[0:4] != f"{a.tid:04x}":
            problems.append(f"n={n} transaction id {h[0:4]} not {a.tid:04x}")
        elif h[4:8] != "0000":
            problems.append(f"n={n} protocol id {h[4:8]}")
        elif int(h[8:12], 16) != int(f.get("len", "0")) - 6:
            problems.append(f"n={n} length {h[8:12]} not {int(f.get('len', '0')) - 6}")
        elif h[12:14] != f"{a.unit:02x}":
            problems.append(f"n={n} unit {h[12:14]} not {a.unit:02x}")
    for _, op, a in requests:
        if op.event == "split" and not rxs[a.n] and a.n not in never_sent:
            problems.append(f"n={a.n} split: no response")
    problems += owner_problems["mbap"]
    v["mbap"] = _verdict(problems, len(all_rx), "no response lines")

    # rtu-request (R4)
    problems = []
    l1_requests = [(c, op, a) for c, op, a in requests if op.event not in L2_OWNER]
    facts = sum(1 for c, op, a in l1_requests if on_bus[a.n] or reqs[a.n])
    for c, op, a in l1_requests:
        if a.n in never_sent:
            continue
        if not on_bus[a.n] and not reqs[a.n]:
            problems.append(f"n={a.n} {op.event}: not on the bus")
    for _, f in G:
        h = f.get("hex", "")
        if not _crc_ok(h) and not any(h.endswith(fh) for fh in all_frames):
            problems.append(f"{line_n(f)} bad CRC on the bus: {h[:24]}")
    v["rtu-request"] = _verdict(problems, facts, "no request on the bus")

    # bus-timing (R5, R11)
    problems = []
    broadcast_frames = {frame_hex[n] for n, (_, op, a) in all_by_n.items()
                        if a.unit == 0 or op.event == "broadcast"}
    for t, f in G:
        silence = int(f.get("silence", "-1"))
        gap = int(f.get("gap", "0"))
        if silence != -1 and silence < SILENCE_US:
            problems.append(f"{line_n(f)} silence={silence} before a request")
        if gap > 860:
            problems.append(f"{line_n(f)} gap={gap} inside a frame")
    for d in DEVICES:
        for _, kind, f in logs[d]:
            if kind == "REQ" and int(f.get("off", "0")) != 0:
                problems.append(f"n={f.get('rule')} request off={f.get('off')}")
    for (ta, fa), (tb, fb) in zip(G, G[1:]):
        if tb - ta >= 198000:
            continue
        if fa.get("hex", "") in broadcast_frames:
            continue   # R11: a broadcast frame has no reply to wait for
        i = bisect.bisect_left(all_tx_times, ta)
        if i >= len(all_tx_times) or all_tx_times[i] > tb:
            problems.append(f"{line_n(fb)} {tb - ta} us after the previous bus frame with no reply")
    v["bus-timing"] = _verdict(problems, len(G), "no frames on the bus")

    # replies (R6, R7, R8)
    problems, judged = [], 0
    seen_r6 = seen_r7 = seen_r8 = False
    for c, op, a in requests:
        if a.expect not in ("reply", "exc01", "exc02") or op.event in L2_OWNER:
            continue
        if len(rxs[a.n]) != 1 or not dtx[a.n]:
            continue
        judged += 1
        if any(int(f.get("parts", "1")) >= 2 for _, f, _ in dtx[a.n]):
            seen_r6 = True
        if any(int(f.get("parts", "1")) == 1 for _, f, _ in dtx[a.n]):
            seen_r7 = True
        if op.event in ("exc01", "exc02"):
            seen_r8 = True
        rx_t, rx_f = rxs[a.n][0]
        rx_pdu = _pdu(rx_f)
        match = next((d for d in dtx[a.n] if d[2] == rx_pdu), None)
        if match is not None:
            latency = rx_t - int(match[1].get("end", "0"))
            if latency > 52000:
                problems.append(f"n={a.n} reply {latency} us after the device's last byte")
        elif not any(m != a.n for m in pdu_rules.get(rx_pdu, ())):
            problems.append(f"n={a.n} response is not what the device sent")
    missing = [s for ok, s in ((seen_r6, "R6 reply in parts"), (seen_r7, "R7 whole reply"),
                               (seen_r8, "R8 exception reply")) if not ok]
    if missing:
        problems.append("wanted state never happened: " + ", ".join(missing))
    problems += owner_problems["replies"]
    v["replies"] = _verdict(problems, judged, "no judged reply")

    # no-answer (R9, R14)
    problems = []
    dead = [(c, op, a) for c, op, a in requests if op.event in DEAD]
    for c, op, a in dead:
        if a.n in never_sent:
            continue
        lines = rxs[a.n]
        if len(lines) != 1:
            problems.append(f"n={a.n} {op.event}: " + ("no response" if not lines else f"{len(lines)} responses"))
            continue
        rx_t, rx_f = lines[0]
        pdu = _pdu(rx_f)
        want = _exc(a, "0b")
        if pdu != want:
            problems.append(f"n={a.n} {op.event}: response PDU {pdu[:16]} not {want}")
            continue
        if not on_bus[a.n]:
            problems.append(f"n={a.n} {op.event}: never on the bus")
            continue
        delta = rx_t - on_bus[a.n][0][0]
        if not 198000 <= delta <= 502000:
            problems.append(f"n={a.n} {op.event}: 0x0B after {delta} us")
    for c, op, a in requests:
        if op.event in L2_OWNER:
            continue
        if not rxs[a.n] or a.n not in ttx:
            continue
        for rx_t, _ in rxs[a.n]:
            if rx_t - ttx[a.n] > 1200000:
                problems.append(f"n={a.n} {op.event}: answered after {rx_t - ttx[a.n]} us")
    problems += owner_problems["no-answer"]
    v["no-answer"] = _verdict(problems, len(dead), "no dead request")

    # broken-reply (R10)
    problems = []
    broken = [(c, op, a) for c, op, a in requests if op.event in BROKEN]
    for c, op, a in broken:
        if a.n in never_sent:
            continue
        lines = rxs[a.n]
        if len(lines) != 1:
            problems.append(f"n={a.n} {op.event}: " + ("no response" if not lines else f"{len(lines)} responses"))
            continue
        rx_t, rx_f = lines[0]
        pdu = _pdu(rx_f)
        want = _exc(a, "0b")
        if pdu != want:
            problems.append(f"n={a.n} {op.event}: response PDU {pdu[:16]} not {want}")
            continue
        if a.n in ttx and rx_t - ttx[a.n] > 502000:
            problems.append(f"n={a.n} {op.event}: 0x0B after {rx_t - ttx[a.n]} us")
    problems += owner_problems["broken-reply"]
    v["broken-reply"] = _verdict(problems, len(broken), "no broken request")

    # own-answer (R12, R13)
    problems = []
    answered = [(c, op, a) for c, op, a in requests
                if a.expect in ("reply", "exc01", "exc02") and op.event not in L2_OWNER]
    facts = sum(1 for c, op, a in answered if len(rxs[a.n]) == 1)
    for c, op, a in answered:
        if a.n in never_sent:
            continue
        if not rxs[a.n]:
            problems.append(f"n={a.n} {op.event}: no response")
    for c, op, a in requests:
        if len(rxs[a.n]) > 1:
            problems.append(f"n={a.n} {op.event}: {len(rxs[a.n])} responses")
    for c, t, f in all_rx:
        if int(f.get("again", "0")) == 1:
            problems.append(f"n={f.get('n')} again=1")
    for c, op, a in answered:
        if len(rxs[a.n]) != 1:
            continue
        rx_f = rxs[a.n][0][1]
        rx_pdu = _pdu(rx_f)
        own = {pdu for _, _, pdu in dtx[a.n]}
        if not dtx[a.n]:
            problems.append(f"n={a.n} {op.event}: answered without its device")
        elif rx_pdu not in own:
            other = sorted(m for m in pdu_rules.get(rx_pdu, ()) if m != a.n)
            if other:
                problems.append(f"n={a.n} {op.event}: got the answer of request {other[0]}")
    for c, op, a in requests:
        k_on, k_req = len(on_bus[a.n]), len(reqs[a.n])
        if op.event == "broadcast":
            per_dev = max((req_dev[a.n].get(d, 0) for d in DEVICES), default=0)
            if k_on > 1 or per_dev > 1 or k_req > len(DEVICES):
                problems.append(f"n={a.n} {op.event}: sent {max(k_on, k_req)} times")
        elif k_on > 1 or k_req > 1:
            problems.append(f"n={a.n} {op.event}: sent {max(k_on, k_req)} times")
    for _, f in G:
        h = f.get("hex", "")
        if _crc_ok(h) and h not in all_frames:
            problems.append(f"a frame nobody asked for: {h[:24]}")
    problems += owner_problems["own-answer"]
    v["own-answer"] = _verdict(problems, facts, "no answered request with one response")

    if level < 2:
        return {name: v[name] for name in L1_CHECKS}

    from cg_checks_l2 import judge_l2

    v.update(judge_l2(plan, requests, logs, rxs, dtx, reqs, req_dev, on_bus, first_tx,
                       last_tx, ttx, ttx_conn, dropped_rules, owner_problems, all_by_n, G))

    return {name: v[name] for name in CHECKS}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Checks of a ColdGate run over its four trusted logs.")
    ap.add_argument("out", type=Path)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    a = ap.parse_args(argv)
    bad = False
    for node in NODES:
        path = a.out / f"{node}.log"
        if not path.is_file():
            print(f"cg_checks: missing {node}.log", file=sys.stderr)
            bad = True
        elif not _end_ok(path.read_text(errors="replace"), node):
            print(f"cg_checks: {node}.log has no END {node} line", file=sys.stderr)
            bad = True
    if bad:
        return 3
    verdicts = judge(a.out, a.seed, a.level)
    for name, ver in verdicts.items():
        line = f"{name} {ver.status} facts={ver.facts}"
        if ver.why:
            line += f" {ver.why}"
        print(line)
    return 0 if all(ver.status == "pass" for ver in verdicts.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
