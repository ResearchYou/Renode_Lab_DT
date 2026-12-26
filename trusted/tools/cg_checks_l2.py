#!/usr/bin/env python3
"""Level 2 checks of a ColdGate run (R15 to R22), called by cg_checks.judge at level 2."""
from __future__ import annotations

from cg_checks import RECONN, Verdict, DEVICES, _exc, _own_pdus, _pdu, _verdict
from trusted.model.cg_plan import CLIENTS, PANEL, SCADA


def judge_l2(plan, requests, logs, rxs, dtx, reqs, req_dev, on_bus, first_tx, last_tx, ttx,
             ttx_conn, dropped_rules, owner_problems, all_by_n, G):
    # level 2 checks (R15 to R22)
    v = {}

    # late-reply (R15)
    problems = list(owner_problems["late-reply"])
    facts = 0
    lates = [(c, op, a) for c, op, a in requests if op.event == "late"]
    repeats = [(c, op, a) for c, op, a in requests if op.event == "late_repeat"]
    paired_late = {}
    for c, op, a in repeats:
        cand = [(lo.t_ms, la) for lc, lo, la in lates
                if lc == c and lo.t_ms < op.t_ms and la.unit == a.unit and la.pdu == a.pdu]
        if cand:
            paired_late[a.n] = max(cand, key=lambda x: x[0])[1]
    for c, op, a in lates:
        lines = rxs[a.n]
        want = _exc(a, "0b")
        if len(lines) != 1:
            problems.append(f"n={a.n} late: " + ("no response" if not lines else f"{len(lines)} responses"))
        else:
            pdu = _pdu(lines[0][1])
            if pdu != want:
                problems.append(f"n={a.n} late: response PDU {pdu[:16]} not {want}")
        late_tx = [d for d in dtx[a.n] if d[1].get("act") == "late"]
        if not late_tx:
            if a.n in dropped_rules:
                problems.append(f"n={a.n} late: the late reply was not sent: the bus was not quiet")
            else:
                problems.append(f"n={a.n} late: the device did not send the late reply")
    for c, op, a in repeats:
        facts += 1
        lines = rxs[a.n]
        if len(lines) != 1:
            problems.append(f"n={a.n} late_repeat: " + ("no response" if not lines else f"{len(lines)} responses"))
            continue
        rx_pdu = _pdu(lines[0][1])
        own = _own_pdus(dtx, a.n)
        if not own:
            problems.append(f"n={a.n} late_repeat: the device did not answer its own rule")
            continue
        if rx_pdu == own[0]:
            continue
        la = paired_late.get(a.n)
        stale = _own_pdus(dtx, la.n) if la is not None else []
        if la is not None and any(d[1].get("act") == "late" for d in dtx[la.n]) and rx_pdu in stale:
            problems.append(f"n={a.n} late_repeat: got the stale reply of request {la.n}")
        else:
            problems.append(f"n={a.n} late_repeat: response PDU {rx_pdu[:16]} is not its own reply")
    v["late-reply"] = _verdict(problems, facts, "no late_repeat request judged")

    # stalled-client (R16)
    problems = list(owner_problems["stalled-client"])
    facts = 0
    for c, op, a in [(c, op, a) for c, op, a in requests if op.event == "stall"]:
        lines = rxs[a.n]
        own = _own_pdus(dtx, a.n)
        if len(lines) != 1:
            problems.append(f"n={a.n} stall: " + ("no response" if not lines else f"{len(lines)} responses"))
        elif not own:
            problems.append(f"n={a.n} stall: answered without its device")
        elif _pdu(lines[0][1]) != own[0]:
            problems.append(f"n={a.n} stall: response PDU is not its own reply")
        if a.n not in first_tx or a.n not in last_tx:
            continue
        t0, t1 = first_tx[a.n], last_tx[a.n]
        other = PANEL if c == SCADA else SCADA
        for oc, oop, oa in requests:
            if oc != other or oa.n not in first_tx:
                continue
            ft = first_tx[oa.n]
            if not t0 <= ft <= t1:
                continue
            facts += 1
            ol = rxs[oa.n]
            if len(ol) != 1:
                problems.append(f"n={oa.n} {oop.event}: " + ("no response" if not ol
                                                             else f"{len(ol)} responses") + f" during the stall of n={a.n}")
            else:
                delta = ol[0][0] - ft
                if delta > 250000:
                    problems.append(f"n={oa.n} {oop.event}: answered {delta} us after its TX during the "
                                    f"stall of n={a.n} (limit 250000)")
    v["stalled-client"] = _verdict(problems, facts, "no request of the other client during a stall")

    # reconnect (R17)
    problems = list(owner_problems["reconnect"])
    facts = 0
    for c in CLIENTS:
        ops = plan.ops[c]
        closes = [(i, t, f) for i, (t, kind, f) in enumerate(logs[c])
                  if kind == "CLOSE" and f.get("ev") in RECONN]
        reconn_idx = [i for i, op in enumerate(ops) if op.event in RECONN]
        for j, oi in enumerate(reconn_idx):
            op = ops[oi]
            if j >= len(closes):
                problems.append(f"{c}: {op.event}: no CLOSE line")
                continue
            ci, ct, cf = closes[j]
            if cf.get("ev") != op.event or int(cf.get("n", "0")) != (op.adus[0].n if op.adus else 0):
                problems.append(f"{c}: CLOSE line ev={cf.get('ev')} n={cf.get('n')} does not match {op.event} n="
                                f"{op.adus[0].n if op.adus else 0}")
            facts += 1
            rows = logs[c]
            conn_i = next((k for k in range(ci + 1, len(rows)) if rows[k][1] == "CONNECTED"), None)
            fails = [k for k in range(ci + 1, conn_i if conn_i is not None else len(rows))
                     if rows[k][1] == "CONNFAIL"]
            if fails:
                problems.append(f"{c}: CONNFAIL after the CLOSE of {op.event} n="
                                f"{op.adus[0].n if op.adus else 0}")
            if conn_i is None:
                problems.append(f"{c}: no CONNECTED after the CLOSE of {op.event}")
            else:
                took = int(rows[conn_i][2].get("took", "999999999"))
                if took > 500000:
                    problems.append(f"{c}: reconnect after {op.event} took={took} us (limit 500000)")
            ar_op = next((o for o in ops[oi + 1:] if o.event == "after_reconn"), None)
            if ar_op is None or not ar_op.adus:
                problems.append(f"{c}: {op.event}: no after_reconn request")
                continue
            ar = ar_op.adus[0]
            lines = rxs[ar.n]
            own = _own_pdus(dtx, ar.n)
            if len(lines) != 1:
                problems.append(f"n={ar.n} after_reconn: " + ("no response" if not lines
                                                               else f"{len(lines)} responses"))
            elif not own:
                problems.append(f"n={ar.n} after_reconn: answered without its device")
            elif _pdu(lines[0][1]) != own[0]:
                problems.append(f"n={ar.n} after_reconn: response PDU is not its own reply")
    for c in CLIENTS:
        for t, kind, f in logs[c]:
            if kind != "RX":
                continue
            n = int(f.get("n", "-1"))
            if n in ttx_conn and int(f.get("conn", "0")) > ttx_conn[n]:
                problems.append(f"n={n} {all_by_n[n][1].event}: an old answer on a new connection: RX "
                                f"conn={f.get('conn')} for TX conn={ttx_conn[n]}")
    v["reconnect"] = _verdict(problems, facts, "fewer than 8 reconnect cycles judged")

    # queue (R18, R19)
    problems = list(owner_problems["queue"])
    facts = 0
    pipelines = []
    for c in CLIENTS:
        for op in plan.ops[c]:
            if op.event not in ("pipe4", "pipe8"):
                continue
            pipelines.append((c, op, [x.n for x in op.adus]))
            t_tx = first_tx.get(op.adus[0].n)
            served = []
            for x in op.adus:
                facts += 1
                lines = rxs[x.n]
                if len(lines) != 1:
                    problems.append(f"n={x.n} {op.event}: " + ("no response" if not lines
                                                               else f"{len(lines)} responses"))
                    continue
                rx_t, rx_f = lines[0]
                pdu = _pdu(rx_f)
                own = _own_pdus(dtx, x.n)
                if own and pdu == own[0]:
                    served.append(x.n)
                elif pdu == _exc(x, "06"):
                    if on_bus[x.n] or reqs[x.n]:
                        problems.append(f"n={x.n} {op.event}: answered 0x06 but sent on the bus")
                    if t_tx is not None and rx_t - t_tx > 100000:
                        problems.append(f"n={x.n} {op.event}: 0x06 after {rx_t - t_tx} us (limit 100000)")
                elif own:
                    problems.append(f"n={x.n} {op.event}: response PDU {pdu[:16]} is neither its reply nor 0x06")
                else:
                    problems.append(f"n={x.n} {op.event}: answered without its device")
            need = min(4, len(op.adus))
            if len(served) < need:
                problems.append(f"n={op.adus[0].n} {op.event}: only {len(served)} of {len(op.adus)} served, "
                                f"at least {need} required")
            times = []
            for n in served:
                if not reqs[n]:
                    problems.append(f"n={n} {op.event}: served but no REQ line on the bus")
                    continue
                times.append((min(t for t, _ in reqs[n]), n))
            order = [n for _, n in sorted(times)]
            if order != served:
                problems.append(f"n={op.adus[0].n} {op.event}: REQ lines out of the order of their n: {order}")
    for c, op, a in [(c, op, a) for c, op, a in requests if op.event == "pipe_other"]:
        lines = rxs[a.n]
        own = _own_pdus(dtx, a.n)
        if len(lines) != 1:
            problems.append(f"n={a.n} pipe_other: " + ("no response" if not lines
                                                       else f"{len(lines)} responses"))
        elif not own:
            problems.append(f"n={a.n} pipe_other: answered without its device")
        elif _pdu(lines[0][1]) != own[0]:
            problems.append(f"n={a.n} pipe_other: response PDU is not its own reply")
        pip = max(((pc, po, pn) for pc, po, pn in pipelines
                   if pc != c and po.t_ms <= op.t_ms), key=lambda x: x[1].t_ms, default=None)
        if pip is None:
            problems.append(f"n={a.n} pipe_other: no pipeline of the other client")
            continue
        if a.n not in reqs or not reqs[a.n]:
            problems.append(f"n={a.n} pipe_other: never on the bus")
            continue
        if a.n not in first_tx:
            continue
        arrival = first_tx[a.n] + 5000
        own_t = min(t for t, _ in reqs[a.n])
        count = sum(1 for pn in pip[2] for rt, _ in reqs[pn] if arrival < rt < own_t)
        if count > 1:
            problems.append(f"n={a.n} pipe_other: {count} REQ lines of the other client's pipeline in "
                            f"({arrival}, {own_t}) (limit 1)")
    v["queue"] = _verdict(problems, facts, "no pipeline ADU judged")

    # broadcast (R20)
    problems = list(owner_problems["broadcast"])
    facts = 0
    follows = [(c, op, a) for c, op, a in requests if op.event == "bcast_follow"]
    for c, op, a in [(c, op, a) for c, op, a in requests if op.event == "broadcast"]:
        facts += 1
        ob = on_bus[a.n]
        if len(ob) != 1:
            problems.append(f"n={a.n} broadcast: its frame is on the bus {len(ob)} times")
        t_b = ob[0][0] if ob else None
        if rxs[a.n]:
            problems.append(f"n={a.n} broadcast: the client got a response")
        quiet = [f for _, k, f in logs[c] if k == "QUIET" and int(f.get("n", "-1")) == a.n]
        if not quiet:
            problems.append(f"n={a.n} broadcast: no QUIET line")
        elif any(int(f.get("rx_bytes", "-1")) != 0 for f in quiet):
            problems.append(f"n={a.n} broadcast: QUIET rx_bytes={quiet[0].get('rx_bytes')} not 0")
        for d in DEVICES:
            if not any(k == "REQ" and int(f.get("rule", "-1")) == a.n for _, k, f in logs[d]):
                problems.append(f"n={a.n} broadcast: {d} has no REQ line for it")
        if t_b is not None:
            nxt = next((tg for tg, _ in G if tg > t_b), None)
            if nxt is None:
                problems.append(f"n={a.n} broadcast: no bus frame after it")
            elif nxt - t_b < 95000:
                problems.append(f"n={a.n} broadcast: next bus frame {nxt - t_b} us after it (limit 95000)")
        other = PANEL if c == SCADA else SCADA
        fol = [(fo, fa) for fc, fo, fa in follows if fc == other and fo.t_ms >= op.t_ms]
        if not fol:
            problems.append(f"n={a.n} broadcast: no bcast_follow request of {other} after it")
        else:
            fo, fa = min(fol, key=lambda x: x[0].t_ms)
            fl = rxs[fa.n]
            own = _own_pdus(dtx, fa.n)
            if len(fl) != 1:
                problems.append(f"n={fa.n} bcast_follow: " + ("no response" if not fl
                                                               else f"{len(fl)} responses"))
            elif not own:
                problems.append(f"n={fa.n} bcast_follow: answered without its device")
            elif _pdu(fl[0][1]) != own[0]:
                problems.append(f"n={fa.n} bcast_follow: response PDU is not its own reply")
    v["broadcast"] = _verdict(problems, facts, "no broadcast judged")

    # bad-requests (R21, R22)
    problems = list(owner_problems["bad-requests"])
    facts = 0
    for c, op, a in [(c, op, a) for c, op, a in requests if op.event == "reserved"]:
        facts += 1
        lines = rxs[a.n]
        want = _exc(a, "0a")
        if len(lines) != 1:
            problems.append(f"n={a.n} reserved: " + ("no response" if not lines
                                                     else f"{len(lines)} responses"))
        else:
            rx_t, rx_f = lines[0]
            pdu = _pdu(rx_f)
            if pdu != want:
                problems.append(f"n={a.n} reserved: response PDU {pdu[:16]} not {want}")
            elif a.n in ttx and rx_t - ttx[a.n] > 100000:
                problems.append(f"n={a.n} reserved: 0x0A after {rx_t - ttx[a.n]} us (limit 100000)")
        if on_bus[a.n]:
            problems.append(f"n={a.n} reserved: on the bus")
        if reqs[a.n]:
            problems.append(f"n={a.n} reserved: a device saw it")
    for c in CLIENTS:
        ops = plan.ops[c]
        for oi, op in enumerate(ops):
            if op.event == "proto_id":
                facts += 1
                bad = next((x for x in op.adus if x.expect == "none"), None)
                good = next((x for x in op.adus if x.expect == "reply"), None)
                if bad is not None:
                    if rxs[bad.n]:
                        problems.append(f"n={bad.n} proto_id: the wrong-protocol ADU got a response")
                    if on_bus[bad.n]:
                        problems.append(f"n={bad.n} proto_id: the wrong-protocol ADU was on the bus")
                if good is not None:
                    lines = rxs[good.n]
                    own = _own_pdus(dtx, good.n)
                    if len(lines) != 1:
                        problems.append(f"n={good.n} proto_id: " + ("no response" if not lines
                                                                     else f"{len(lines)} responses"))
                    elif not own:
                        problems.append(f"n={good.n} proto_id: answered without its device")
                    elif _pdu(lines[0][1]) != own[0]:
                        problems.append(f"n={good.n} proto_id: response PDU is not its own reply")
            elif op.event in ("len300", "len1"):
                facts += 1
                a = op.adus[0]
                closed = any(k == "CLOSED_BY_SERVER" and int(f.get("n", "-1")) == a.n
                             for _, k, f in logs[c])
                noclose = any(k == "NOCLOSE" and int(f.get("n", "-1")) == a.n
                              for _, k, f in logs[c])
                if not closed:
                    problems.append(f"n={a.n} {op.event}: no CLOSED_BY_SERVER line")
                if noclose:
                    problems.append(f"n={a.n} {op.event}: NOCLOSE line")
                if on_bus[a.n] or reqs[a.n]:
                    problems.append(f"n={a.n} {op.event}: sent on the bus")
                # R22: a wrong length closes THAT connection only.  The trusted client logs EOF
                # when its peer closes: from this op's TX until the other client's next TX none
                # may appear in the other client's log.
                if a.n in ttx:
                    other = PANEL if c == SCADA else SCADA
                    t0 = ttx[a.n]
                    t_next = min((t for t, k, _f in logs[other] if k == "TX" and t > t0),
                                 default=None)
                    closed = any(k == "EOF" and t >= t0 and (t_next is None or t < t_next)
                                 for t, k, _f in logs[other])
                    if closed:
                        problems.append(f"n={a.n} {op.event}: the other client's connection was closed too")
                ar_op = next((o for o in ops[oi + 1:] if o.event == "after_reconn"), None)
                if ar_op is None or not ar_op.adus:
                    problems.append(f"n={a.n} {op.event}: no after_reconn request")
                    continue
                facts += 1
                ar = ar_op.adus[0]
                lines = rxs[ar.n]
                own = _own_pdus(dtx, ar.n)
                if len(lines) != 1:
                    problems.append(f"n={ar.n} after_reconn: " + ("no response" if not lines
                                                                   else f"{len(lines)} responses"))
                elif not own:
                    problems.append(f"n={ar.n} after_reconn: answered without its device")
                elif _pdu(lines[0][1]) != own[0]:
                    problems.append(f"n={ar.n} after_reconn: response PDU is not its own reply")
    v["bad-requests"] = _verdict(problems, facts, "no bad request judged")

    return {name: v[name] for name in ("late-reply", "stalled-client", "reconnect", "queue", "broadcast", "bad-requests")}
