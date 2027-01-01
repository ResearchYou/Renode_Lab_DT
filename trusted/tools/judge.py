#!/usr/bin/env python3
"""Judge one flight from the switch capture and P's log alone; S's console is never read.

    judge.py RUN_DIR... [--row NAME] [--json FILE]     RUN_DIR holds plan.txt, frames.txt, p.log
    judge.py --from-model --level L --seed N --row NAME (the host model's flight, written as logs)

Both logs are turned into the entries gate.evaluate reads; gate.py is never changed. Times are
microseconds from the plan's zero. The trusted stimulus must be the plan's (frames byte for byte,
P's actions at their times within TOL_US), otherwise the run is void. The times gate sees for the
sensor frames and the connects are the ones on the switch (docs/SPEC-DELTA-sg04.md).
"""
import argparse
import collections
import dataclasses
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_plan  # noqa: E402
import gate  # noqa: E402  (gen_plan put trusted/model on the path)

TOL_US = 5_000
P_IP, S_IP = bytes((10, 0, 0, 1)), bytes((10, 0, 0, 2))
SEQ_BASE = {"sp": 1000, "ps": 5000}     # gate.evaluate's stream bases
ISN = {"sp": 999, "ps": 4999}           # of the logs written from the host model
Void = gate.Void


# --- TCP --------------------------------------------------------------------------------------
def reassemble(segments):
    """One direction of one connection: [(offset, data, time)] of any order, with retransmissions
    and overlaps, to contiguous pieces from offset 0, each byte with the time it first crossed the
    switch. Stops at the first hole."""
    first = {}
    for off, data, t in sorted(segments, key=lambda s: s[2]):
        for i, byte in enumerate(data):
            first.setdefault(off + i, (byte, t))
    out = []
    pos = 0
    while pos in first:
        t = first[pos][1]
        start, data = pos, bytearray()
        while pos in first and first[pos][1] == t:
            data.append(first[pos][0])
            pos += 1
        out.append((start, bytes(data), t))
    return out


# --- reading the logs -------------------------------------------------------------------------
def read_capture(lines):
    """(frames, stamps, end) of frames.txt: frames are (t, sender, bytes) on Renode's clock.

    The sender column (s or p) is the machine whose interface put the frame on the switch; an
    old line without it is not evidence."""
    frames, stamps, end = [], [], None
    for line in lines:
        w = line.split()
        if not line.endswith("\n") or not w:
            continue                                    # a line cut in the middle is no line
        if w[0] == "STAMP":
            stamps.append(int(w[1]))
        elif w[0] == "END":
            end = int(w[1])
        else:
            if len(w) < 4 or w[1] not in ("s", "p") or not w[2].startswith("len="):
                raise Void("frames.txt line is not '<time> s|p len=N hex': " + line[:80])
            data = bytes.fromhex(w[3])
            if int(w[2][4:]) != len(data):
                raise Void("frames.txt line's length does not match its bytes: " + line[:80])
            frames.append((int(w[0]), w[1], data))
    return frames, stamps, end


def read_plog(lines):
    """[(t, kind, words)] of P's log, and the END line's fields."""
    out, end = [], None
    for line in lines:
        w = line.split()
        if not line.endswith("\n") or len(w) < 2:
            continue
        t, kind = int(w[0]), w[1]
        if kind == "END":
            end = (t, dict(x.split("=", 1) for x in w[2:]))
        else:
            out.append((t, kind, w[2:]))
    return out, end


def decode(frames, t0):
    """Sensor datagrams [(t, raw)] and TCP segments by port, from the sender's frames alone.

    A frame's sender is the interface the switch saw put it on the wire, not the addresses the
    frame claims: sensor datagrams and client segments are taken from p's frames only, the
    server's segments from s's only."""
    udp, tcp = [], collections.defaultdict(list)
    for at, who, b in frames:
        t = at - t0
        if len(b) < 34 or b[12:14] != b"\x08\x00":
            continue
        ihl = (b[14] & 0x0F) * 4
        total = struct.unpack_from(">H", b, 16)[0]
        proto = b[23]
        if 14 + ihl + 8 > len(b) or total < ihl + 1:
            continue
        body = b[14 + ihl:14 + total]
        if proto == 17 and who == "p" and len(body) >= 8:
            _, dport, length = struct.unpack_from(">HHH", body)
            if dport == gate.SENSOR_PORT and 8 <= length <= len(body):
                udp.append((t, bytes(body[8:length])))
        elif proto == 6 and len(body) >= 20:
            sport, dport, seq = struct.unpack_from(">HHI", body)
            data_at, flags = (body[12] >> 4) * 4, body[13]
            if who == "s" and sport == gate.SERVER_PORT:
                tcp[dport].append((t, "sp", flags, seq, bytes(body[data_at:])))
            elif who == "p" and dport == gate.SERVER_PORT:
                tcp[sport].append((t, "ps", flags, seq, bytes(body[data_at:])))
    return udp, tcp


def tcp_entries(port, segments, end_us):
    """gate's ("TCP", t, direction, sport, dport, flags, seq, data) entries of one connection."""
    isn, parts = {}, {"sp": [], "ps": []}
    out, syn_t = [], None
    for t, d, flags, seq, data in segments:
        if flags & 0x02:                                # SYN
            isn.setdefault(d, seq)
            if d == "ps" and syn_t is None:
                syn_t = t
    for t, d, flags, seq, data in segments:
        if t > end_us:
            continue
        ends = (gate.SERVER_PORT, port) if d == "sp" else (port, gate.SERVER_PORT)
        if data and d in isn:
            parts[d].append(((seq - isn[d] - 1) & 0xFFFFFFFF, data, t))
        if flags & 0x02:
            out.append(("TCP", t, d) + ends + ("S", 0, b""))
        elif flags & 0x04:                              # RST: gate reads a server's as a close
            out.append(("TCP", t, d) + ends + ("RA" if d == "sp" else "FA", 0, b""))
        elif flags & 0x01:                              # FIN
            out.append(("TCP", t, d) + ends + ("FA", 0, b""))
    for d, segs in parts.items():
        ends = (gate.SERVER_PORT, port) if d == "sp" else (port, gate.SERVER_PORT)
        for off, data, t in reassemble(segs):
            out.append(("TCP", t, d) + ends + ("PA", SEQ_BASE[d] + off, data))
    return out, syn_t


# --- to gate's entries ------------------------------------------------------------------------
def load_plan(plan_text):
    head = gen_plan.header(plan_text)
    plan = gen_plan.make(head["level"], head["seed"], head["stall_us"])
    if gen_plan.text(plan, head["stall_us"]) != plan_text:
        raise Void("the plan file is not the one gate.draw gives for its level and seed")
    return plan, head


def check_time(what, got, want, stats):
    stats["late"].append(got - want)
    if abs(got - want) > TOL_US:
        raise Void(f"P was {got - want} us off the plan: {what} planned {want}, done {got}")


def s_first_answer(frames):
    """When S's network first answered (an ARP reply or an IPv4 frame from s), or None."""
    for at, who, b in frames:
        if who != "s" or len(b) < 14:
            continue
        if b[12:14] == b"\x08\x00" or (b[12:14] == b"\x08\x06" and b[20:22] == b"\x00\x02"):
            return at
    return None


def s_offline(frames):
    """True when S's network never came up."""
    return s_first_answer(frames) is None


def p_sensors_planned(log, planned):
    """P's SENSOR lines are the plan's (a prefix is enough: a blocked sendto stops its thread)."""
    seen = collections.Counter(tuple(w) for _t, kind, w in log if kind == "SENSOR")
    want = collections.Counter((str(e.t), str(e.src), str(e.num), e.kind, e.reason or "-")
                               for e in planned)
    return all(key in want and count <= want[key] for key, count in seen.items())


def entries(plan_text, frame_lines, plog_lines):
    """(capture, P log, plan with the switch's times, measurements) for gate.evaluate."""
    plan, head = load_plan(plan_text)
    t0, end_us = head["t0_us"], plan.end_us
    frames, stamps, cap_end = read_capture(frame_lines)
    if cap_end is None or cap_end - t0 < end_us:
        raise Void("capture was cut before the plan's end")
    log, p_end = read_plog(plog_lines)
    if p_end is None or p_end[0] < end_us:
        raise Void("P log has no END line")
    if p_end[1].get("drops") != "0":
        raise Void(f"P's log queue dropped {p_end[1].get('drops')} lines")
    stats = {"late": [], "p_end": p_end[1]}
    udp, tcp = decode(frames, t0)

    # sensor frames: the plan's, byte for byte, each once; all from p's interface
    unused = collections.defaultdict(collections.deque)
    for t, raw in udp:
        unused[raw].append(t)
    planned = [e for e in plan.sensor_events if e.t < end_us]
    sensors, lost = [], 0
    for e in planned:
        if not unused[e.raw]:
            lost += 1
            continue
        t = unused[e.raw].popleft()
        check_time(f"sensor {e.src}/{e.num}", t, e.t, stats)
        sensors.append(dataclasses.replace(e, t=t))
    extra = sum(len(q) for q in unused.values())
    unreached = 0
    if lost or extra:
        # P logs every SENSOR line of the plan itself. When S's network never came up (it answered
        # no ARP and sent no IPv4 frame), P's UDP datagrams never leave the board; that is the
        # firmware's doing and the run checks judge it, not a void capture.
        if lost and not extra and s_offline(frames) and p_sensors_planned(log, planned):
            unreached = lost
            lost = 0
            sensors = [dataclasses.replace(e, t=e.t) for e in planned]
        else:
            stats["sensor_lost"], stats["sensor_extra"] = lost, extra
            raise Void(f"sensor frames on the switch: {lost} of the plan's missing, {extra} extra")
    stats["sensor_lost"], stats["sensor_extra"] = lost, extra
    stats["sensor_unreached"] = unreached

    capture = [("MODEL", plan.level, plan.seed)]
    capture += [("STAMP", s - t0) for s in stamps if 0 <= s - t0 <= end_us]
    capture += [("UDP", e.t, e.src, e.num, e.raw) for e in sensors]
    conns = []
    for c in plan.conns:
        got, syn_t = tcp_entries(c.port, tcp.get(c.port, []), end_us)
        capture += got
        if syn_t is not None and c.connect_us < end_us:
            check_time(f"{c.cid} SYN", syn_t, c.connect_us, stats)
            c = dataclasses.replace(c, connect_us=syn_t)
        conns.append(c)
    capture.append(("END", end_us))
    capture.sort(key=lambda e: -1 if e[0] == "MODEL" else
                 e[1] if e[0] in ("STAMP", "UDP", "TCP", "END") else 0)

    plog = []
    said = collections.defaultdict(collections.deque)   # P's SENSOR lines by what they name
    p_actions = collections.defaultdict(collections.deque)
    for t, _, text in gen_plan.actions(plan):
        w = text.split()
        if w[0] == "W":
            p_actions[("SEND", int(w[2]), w[3])].append(t)
        elif w[0] in "RFX" and len(w[0]) == 1:
            name = {"F": "STOP_FRAMES", "X": "CLOSE"}.get(w[0]) or \
                ("RESUME_READ" if w[3] == "1" else "STOP_READ")
            p_actions[(name, int(w[2]), None)].append(t)
    names = [c.cid for c in plan.conns]
    for t, kind, w in log:
        if kind == "MODEL":
            plog.append(("MODEL", int(w[0]), int(w[1])))
        elif kind == "STAMP":
            plog.append(("STAMP", t))
        elif kind == "SENSOR":
            said[tuple(w)].append(t)
        elif kind in ("CONNECT", "CONNECT_RESULT", "SEND", "STACK_ALIVE", "STOP_READ",
                      "RESUME_READ", "STOP_FRAMES", "CLOSE", "EOF", "RECV", "RECV_LOST",
                      "RECV_BAD"):
            i, port = int(w[0]), int(w[1])
            key = (kind, i, w[2] if kind == "SEND" else None)
            if key in p_actions and p_actions[key]:
                check_time(f"{names[i]} {kind}", t, p_actions[key].popleft(), stats)
            row = (kind, t, names[i], port)
            if kind == "CONNECT":
                row += (w[3],)
            elif kind == "CONNECT_RESULT":
                row += (int(w[2]),)
            elif kind == "RECV":
                row += (int(w[2]), int(w[3]))
            elif kind == "RECV_LOST":
                row += (int(w[2]),)
            elif kind == "SEND":
                row += (w[2],)
            plog.append(row)
    for e, seen in zip(planned, sensors):
        key = (str(e.t), str(e.src), str(e.num), e.kind, e.reason or "-")
        if said[key]:
            said[key].popleft()
            plog.append(("SENSOR", seen.t, e.src, e.num, e.kind, e.reason))
        elif unreached:
            plog.append(("SENSOR", seen.t, e.src, e.num, e.kind, e.reason))
    plog.append(("END", p_end[0]))
    seen_plan = dataclasses.replace(plan, sensor_events=sensors, conns=conns)
    return capture, plog, seen_plan, stats


def spread(values):
    """least, middle, most"""
    v = sorted(values)
    return [v[0], v[len(v) // 2], v[-1]] if v else None


def _slot(cid):
    """c0_3 -> c0, tr4 -> tr: the connections that follow each other."""
    return cid.split("_")[0] if "_" in cid else cid.rstrip("0123456789")


def measure(capture, plog, plan, stats):
    """The numbers SPEC section 9 assumes, from one flight."""
    sensor_t = {(e.src, e.num): e.t for e in reversed(plan.sensor_events) if e.kind == "good"}
    out = {"p_late_us": spread(stats["late"]), "pool": stats["p_end"]}
    by_port = collections.defaultdict(lambda: {"sp": [], "ps": []})
    fin = collections.defaultdict(dict)
    for e in capture:
        if e[0] != "TCP":
            continue
        _, t, d, sport, dport, flags, seq, data = e
        port = dport if d == "sp" else sport
        if data:
            by_port[port][d].append((seq - SEQ_BASE[d], data, t))
        if flags in ("FA", "RA"):
            fin[port].setdefault(d, t)
        elif flags == "S":
            fin[port].setdefault("syn_" + d, t)
    # The switch is the only clock of the frames (P's own clock lags Renode's, so a P time minus a
    # switch time is no delay). A connect's SYN to S's SYN-ACK, both seen on the switch, is the way
    # from the switch to S and back with S's stack between.
    out["syn_to_synack_us"] = spread(
        [fin[c.port]["syn_sp"] - fin[c.port]["syn_ps"] for c in plan.conns
         if {"syn_sp", "syn_ps"} <= set(fin.get(c.port, {}))])
    # a close to the next connect of the same kind of slot
    gaps = []
    closes = sorted(((fin[c.port]["ps"], c) for c in plan.conns
                    if c.close_us is not None and "ps" in fin[c.port]), key=lambda x: x[0])
    for t, c in closes:
        later = [n.connect_us for n in plan.conns
                 if _slot(n.cid) == _slot(c.cid) and n.connect_us > t]
        if later:
            gaps.append(min(later) - t)
    out["close_to_connect_us"] = spread(gaps)
    for c in plan.conns:
        if c.role == "slow":
            # what the stalled client's window took: S's stream up to the resume, less what P had
            # read when it stopped (its RECV lines before STOP_READ)
            mine = [e for e in plog if len(e) > 3 and e[3] == c.port]
            stop = next((i for i, e in enumerate(mine) if e[0] == "STOP_READ"), None)
            if stop is not None and c.resume_read_us is not None:
                read = sum(47 if e[0] == "RECV" else 7 for e in mine[:stop]
                           if e[0] in ("RECV", "RECV_LOST"))
                taken = reassemble(by_port[c.port]["sp"])
                out["slow_bytes_after_stop"] = sum(
                    len(d) for _, d, t in taken if t < c.resume_read_us) - read
        if c.role in ("too_many", "silent") and "sp" in fin[c.port]:
            out[c.cid + "_closed_us"] = fin[c.port]["sp"]
    return out


def judge(plan_text, frame_lines, plog_lines):
    """{"void": reason} or {"why": {check: reason or None}, "numbers", "measured"}"""
    try:
        capture, plog, plan, stats = entries(plan_text, frame_lines, plog_lines)
        numbers = {}
        why = gate.evaluate(capture, plog, plan, numbers)
    except Void as exc:
        return {"void": str(exc)}
    return {"why": why, "numbers": {k: v[0] for k, v in numbers.items()},
            "measured": measure(capture, plog, plan, stats)}


def failed(result):
    return [k for k, v in result["why"].items() if v]


# --- the host model's flight as the twin's logs (calibration and tests) -----------------------
def _frame(src, dst, proto, body):
    ip = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(body), 0, 0, 64, proto, 0, src, dst)
    return bytes(12) + b"\x08\x00" + ip + body


def model_logs(plan, row, t0=gen_plan.T0_US):
    """(plan text, frames.txt lines, p.log lines) of gate.fly(plan, row)."""
    capture, plog = gate.fly(plan, row)
    names = {c.cid: i for i, c in enumerate(plan.conns)}
    frames, isn_sent = [], set()

    def add(t, who, b):
        frames.append((t, who, f"{t + t0} {who} len={len(b)} {b.hex()}\n"))

    def tcp(t, d, port, flags, seq, data):
        sport, dport = (502, port) if d == "sp" else (port, 502)
        head = struct.pack(">HHIIBBHHH", sport, dport, seq, 0, 0x50, flags, 4096, 0, 0)
        src, dst = (S_IP, P_IP) if d == "sp" else (P_IP, S_IP)
        add(t, "s" if d == "sp" else "p", _frame(src, dst, 6, head + data))

    def syn(t, d, port):
        if (d, port) not in isn_sent:
            isn_sent.add((d, port))
            tcp(t, d, port, 0x02, ISN[d], b"")

    for e in plog:
        if e[0] == "CONNECT":
            syn(e[1], "ps", e[3])
            syn(e[1], "sp", e[3])
    for e in capture:
        if e[0] == "UDP":
            body = struct.pack(">HHHH", 49000, 5000, 8 + len(e[4]), 0) + e[4]
            add(e[1], "p", _frame(P_IP, S_IP, 17, body))
        elif e[0] == "TCP":
            _, t, d, sport, dport, flags, seq, data = e
            port = dport if d == "sp" else sport
            if data:
                tcp(t, d, port, 0x18, ISN[d] + 1 + seq - SEQ_BASE[d], bytes(data))
            if flags == "FA":
                tcp(t, d, port, 0x11, 0, b"")
            elif flags == "RA":
                tcp(t, d, port, 0x14, 0, b"")
    frames.sort(key=lambda f: f[0])
    end = next(e[1] for e in capture if e[0] == "END")
    lines = [f for _, _, f in frames]
    lines += [f"STAMP {e[1] + t0}\n" for e in capture if e[0] == "STAMP"]
    lines.append(f"END {end + t0}\n")
    out = []
    for e in plog:
        kind = e[0]
        if kind == "MODEL":
            out.append(f"0 MODEL {e[1]} {e[2]}\n")
        elif kind == "STAMP":
            out.append(f"{e[1]} STAMP\n")
        elif kind == "END":
            out.append(f"{e[1]} END drops=0\n")
        elif kind == "SENSOR":
            out.append(f"{e[1]} SENSOR {e[1]} {e[2]} {e[3]} {e[4]} {e[5] or '-'}\n")
        elif kind in ("CONNECT", "CONNECT_RESULT", "SEND", "STACK_ALIVE", "STOP_READ",
                      "RESUME_READ", "STOP_FRAMES", "CLOSE", "EOF", "RECV", "RECV_LOST"):
            i, port = names[e[2]], e[3]
            tail = list(e[4:])
            if kind == "CONNECT":
                tail = [e[2]] + tail
            out.append(" ".join(map(str, [e[1], kind, i, port] + tail)) + "\n")
    return gen_plan.text(plan), lines, out


def model_verdict(plan, row):
    capture, plog = gate.fly(plan, row)
    return [k for k, v in gate.evaluate(capture, plog, plan).items() if v]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*", type=Path)
    ap.add_argument("--row", default="reference")
    ap.add_argument("--from-model", action="store_true")
    ap.add_argument("--level", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    todo = []
    if a.from_model:
        plan = gen_plan.make(a.level, a.seed)
        todo.append((f"model-l{a.level}s{a.seed}-{a.row}", a.row, model_logs(plan, a.row)))
    for run in a.runs:
        label, _, row = str(run).partition("=")
        run = Path(label)
        with open(run / "frames.txt") as f, open(run / "p.log", errors="replace") as p:
            todo.append((run.name, row or a.row,
                         ((run / "plan.txt").read_text(), f.readlines(), p.readlines())))
    results = {}
    for name, row, (plan_text, frames, plog) in todo:
        result = judge(plan_text, frames, plog)
        head = gen_plan.header(plan_text)
        plan = gen_plan.make(head["level"], head["seed"], head["stall_us"])
        result.update(level=head["level"], seed=head["seed"], row=row,
                      model_failed=model_verdict(plan, row))
        results[name] = result
        if "void" in result:
            print(f"{name} L{head['level']} s{head['seed']} {row}: VOID {result['void']}")
            continue
        print(f"{name} L{head['level']} s{head['seed']} {row}: twin failed {failed(result)}"
              f" | model failed {result['model_failed']}")
        for check, why in result["why"].items():
            if why:
                print(f"    {check}: {why}")
        print("    numbers", json.dumps(result["numbers"]))
        print("    measured", json.dumps(result["measured"]))
    if a.json:
        a.json.write_text(json.dumps(results, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
