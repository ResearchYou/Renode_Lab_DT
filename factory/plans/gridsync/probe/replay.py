#!/usr/bin/env python3
"""Python replay of the GridSync spike model and firmware, without Renode.

Reads a seed, generates the same plan as ClkProbe.cs (plan.py), runs the 1 ms
clock model, the PTP exchange, the drawn delays and the C servo/firmware logic
in integer arithmetic, and writes truth-<n>.csv and msg-<n>.log in the exact
format the C# model writes.  Usage:
    python3 replay.py --seed 1 --out DIR [--node 0] [--end 85000000000]
"""
import argparse
import os
import sys

import plan as P

TICK_NS = P.TICK_NS
END_NS = P.END_NS
UPPB = P.UPPB

PRIMARY_ID = P.PRIMARY_ID
BACKUP_ID = P.BACKUP_ID


def trunc_div(a, b):
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q


def be16(b, o):
    return (b[o] << 8) | b[o + 1]


def be32(b, o):
    return int.from_bytes(b[o:o + 4], "big", signed=False)


def be64s(b, o):
    return int.from_bytes(b[o:o + 8], "big", signed=True)


def put_be16(b, o, v):
    b[o] = (v >> 8) & 0xFF
    b[o + 1] = v & 0xFF


def put_be32(b, o, v):
    b[o] = (v >> 24) & 0xFF
    b[o + 1] = (v >> 16) & 0xFF
    b[o + 2] = (v >> 8) & 0xFF
    b[o + 3] = v & 0xFF


def put_be48(b, o, v):
    for i in range(6):
        b[o + 5 - i] = (v >> (8 * i)) & 0xFF


def put_be64s(b, o, v):
    u = v & ((1 << 64) - 1)
    for i in range(8):
        b[o + 7 - i] = (u >> (8 * i)) & 0xFF


def put_ts(b, o, ns):
    sec = ns // 1_000_000_000
    nsec = ns % 1_000_000_000
    put_be48(b, o, sec)
    put_be32(b, o + 6, nsec)


def get_ts(b, o):
    sec = 0
    for i in range(6):
        sec = (sec << 8) | b[o + i]
    nsec = be32(b, o + 6)
    return sec * 1_000_000_000 + nsec


TYPE_SYNC = 0
TYPE_DELAY_REQ = 1
TYPE_FOLLOW_UP = 8
TYPE_DELAY_RESP = 9
TYPE_ANNOUNCE = 11
TYPE_PRIO = {TYPE_SYNC: 0, TYPE_FOLLOW_UP: 1, TYPE_DELAY_RESP: 2, TYPE_ANNOUNCE: 3}


def build_header(mtype, length, corr_ns, clock_id, seq, flags=0, ctrl=0):
    b = bytearray(length)
    b[0] = mtype & 0x0F
    b[1] = 0x02
    put_be16(b, 2, length)
    b[4] = 0               # domain 0
    put_be16(b, 6, flags)
    put_be64s(b, 8, corr_ns * 65536)
    b[20:28] = clock_id
    put_be16(b, 28, 1)     # portNumber
    put_be16(b, 30, seq & 0xFFFF)
    b[32] = ctrl
    b[33] = 0
    return b


class Frame:
    __slots__ = ("data", "stamp", "arrival_true", "jitter", "type", "seq", "prio", "serial",
                 "t1_val", "resp_t4", "delivery_tick", "has_stamp")

    def __init__(self, data, arrival_true, jitter, serial):
        self.data = data
        self.arrival_true = arrival_true
        self.jitter = jitter
        self.stamp = 0
        self.type = data[0] & 0x0F
        self.seq = be16(data, 30)
        self.prio = TYPE_PRIO.get(self.type, 9)
        self.serial = serial
        self.t1_val = 0
        self.resp_t4 = 0
        self.delivery_tick = 0
        self.has_stamp = False


class Firmware:
    """Mirror of probe/fw sync_core.c (levels of the spec's PI servo, L2 filters)."""
    def __init__(self, node):
        self.node = node
        self.stepped = False
        self.integ = 0
        self.adj = 0
        self.good = 0
        self.off_h = []
        self.del_h = []
        self.quality = 0       # 0 UNSYNC, 1 LOCKED, 2 HOLDOVER
        self.pending_sync = False
        self.sync_seq = 0
        self.t2 = 0
        self.corr_sync = 0
        self.master_id = PRIMARY_ID
        self.pending_req = False
        self.req_seq = 0
        self.ms = 0
        self.t3 = 0
        self.last_source_phc = 0
        self.source_ok = False
        self.tx_buf = bytearray(64)
        self.tx_len = 0
        self.t3_out = 0
        # counters for diagnostics
        self.samples = 0
        self.steps = 0
        self.adj_writes = 0

    # register-facing helpers provided by the model
    def now_phc(self, model):
        return model.plan.boot_ns + model.tick * TICK_NS + model.err_ns

    def on_timeout(self, model, k):
        if self.last_source_phc == 0:
            return
        now = self.now_phc(model)
        if now - self.last_source_phc > 1_500_000_000:
            if self.source_ok:
                self.source_ok = False
                if self.quality == 1:
                    self.quality = 2
                self.good = 0
                self.off_h = []
                self.del_h = []
            if self.adj != self.integ:
                self.adj = self.integ
                model.write_adj(self.adj)

    def tx_write(self, model, data):
        # called after firmware writes tx frame bytes and length
        if len(data) >= 44 and (data[0] & 0x0F) == TYPE_DELAY_REQ:
            seq = be16(data, 30)
            target = bytes(data[44:52])
            ex = model.plan.exchanges[seq] if seq < len(model.plan.exchanges) else None
            if ex is not None:
                t3 = model.tx_stamp_for(seq)
                self.t3_out = t3
            model.on_delay_req(model.tick, seq, target, ex)
        self.tx_len = 0

    def send_delay_req(self, model, seq):
        b = build_header(TYPE_DELAY_REQ, 52, 0, self.master_id + b"\x00\x00"[:0], seq, ctrl=1)
        # target trailer is the 8-byte clockIdentity
        b[44:52] = self.master_id
        self.tx_write(model, bytes(b))

    def handle_frame(self, model, fr, k):
        d = fr.data
        if len(d) < 34:
            return
        mtype = d[0] & 0x0F
        if d[1] != 0x02 or d[4] != 0:
            return
        if be16(d, 2) != len(d):
            return
        seq = be16(d, 30)
        if self.last_source_phc and fr.stamp - self.last_source_phc > 1_500_000_000:
            # source was lost: enter holdover (clock holds its last rate; spec R8 note)
            if self.quality == 1:
                self.quality = 2
            self.good = 0
            self.off_h = []
            self.del_h = []
            self.source_ok = False
        self.last_source_phc = fr.stamp
        self.source_ok = True
        if mtype == TYPE_SYNC:
            self.master_id = bytes(d[20:28])
            self.pending_sync = True
            self.sync_seq = seq
            self.t2 = fr.stamp
            self.corr_sync = trunc_div(be64s(d, 8), 65536)
        elif mtype == TYPE_FOLLOW_UP:
            if len(d) < 44:
                return
            if not self.pending_sync or seq != self.sync_seq:
                return
            t1 = get_ts(d, 34)
            corr_fu = trunc_div(be64s(d, 8), 65536)
            ms = self.t2 - t1 - self.corr_sync - corr_fu
            self.pending_sync = False
            self.send_delay_req(model, seq)
            self.pending_req = True
            self.req_seq = seq
            self.ms = ms
            self.t3 = self.t3_out
        elif mtype == TYPE_DELAY_RESP:
            if len(d) < 44 or not self.pending_req or seq != self.req_seq:
                return
            t4 = get_ts(d, 34)
            corr = trunc_div(be64s(d, 8), 65536)
            sm = t4 - self.t3 - corr
            self.pending_req = False
            self.sample(model, self.ms, sm)
        elif mtype == TYPE_ANNOUNCE:
            if len(d) >= 64:
                self.master_id = bytes(d[20:28])

    def sample(self, model, ms, sm):
        self.samples += 1
        delay_s = trunc_div(ms + sm, 2)
        self.del_h.append(delay_s)
        if len(self.del_h) > 8:
            self.del_h = self.del_h[-8:]
        delay = min(self.del_h)
        known = model.plan.known_asym_ns
        raw_off = ms - delay - known
        if not self.stepped:
            # first raw pair: step out the epoch
            model.apply_step(-raw_off)
            self.steps += 1
            self.stepped = True
            self.del_h = []
            self.off_h = []
            return
        self.off_h.append(raw_off)
        if len(self.off_h) > 5:
            self.off_h = self.off_h[-5:]
        off = sorted(self.off_h)[len(self.off_h) // 2]
        self.integ = max(-100000, min(100000, self.integ - trunc_div(off, 4)))
        adj = max(-100000, min(100000, self.integ - trunc_div(off * 28, 10)))
        if self.quality != 0:
            adj = max(self.integ - 40000, min(self.integ + 40000, adj))
        self.adj = adj
        model.write_adj(adj)
        self.adj_writes += 1
        if abs(off) < 400:
            self.good += 1
        else:
            self.good = 0
        if self.good >= 8:
            self.quality = 1
        elif abs(off) > 800 and self.quality == 1:
            self.quality = 2


class Model:
    def __init__(self, seed, node, out_dir=None, end_ns=END_NS):
        self.seed = seed
        self.node = node
        self.plan = p = P.Plan(seed, node)
        self.end_ns = min(end_ns, P.END_NS)
        self.err_ns = p.err0_ns
        self.frac_as = 0
        self.osc = p.osc_init_uppb
        self.adj = 0
        self.steps = 0
        self.tick = 0
        self.fw = Firmware(node)
        self.arrivals = {}
        self.deliveries = {}
        self.msg_lines = list(p.plan_lines())
        self.truth_lines = []
        self.serial = 0
        self.delivered_types = {}
        self.max_delay = 0
        self._schedule()

    def _add_arrival(self, tick, fr):
        self.arrivals.setdefault(tick, []).append(fr)

    def _add_delivery(self, tick, fr):
        self.deliveries.setdefault(tick, []).append(fr)

    def _ceil_tick(self, t_ns):
        return (t_ns + TICK_NS - 1) // TICK_NS

    def _schedule(self):
        p = self.plan
        for e in p.exchanges:
            if not e.have:
                continue
            t_dep = e.t_dep
            # Sync
            arr = t_dep + p.d_ms + e.r_ms + e.q_ms
            self.max_delay = max(self.max_delay, p.d_ms + e.r_ms + e.q_ms + e.irq_sync)
            sync = build_header(TYPE_SYNC, 34, e.corr_sync,
                                p.active_identity_at(t_dep), e.i, flags=0x0200)
            fr = Frame(sync, arr, e.j2, self.serial); self.serial += 1
            fr_sync = fr
            at = max(1, arr // TICK_NS)
            self._add_arrival(at, fr)
            dt = max(1, self._ceil_tick(arr + e.irq_sync))
            dt = max(dt, at)
            fr.delivery_tick = dt
            self._add_delivery(dt, fr)
            if not e.loss_fu:
                t1 = p.boot_ns + t_dep + e.src_off + e.j1
                fu = build_header(TYPE_FOLLOW_UP, 44, e.corr_fu,
                                  p.active_identity_at(t_dep), e.i, ctrl=2)
                put_ts(fu, 34, t1)
                ffr = Frame(fu, arr, 0, self.serial); self.serial += 1
                ffr.t1_val = t1
                self._add_arrival(at, ffr)
                fdt = max(dt, self._ceil_tick(arr + e.irq_fu))
                self._add_delivery(fdt, ffr)
        for a in p.announces:
            if not a.have or a.lost:
                continue
            arr = a.t
            ident = p.active_identity_at(a.t)
            if ident is None:
                continue
            an = build_header(TYPE_ANNOUNCE, 64, 0, ident, a.k & 0xFFFF, ctrl=5)
            put_ts(an, 34, p.boot_ns + a.t + a.src_off)
            an[44] = 0; an[45] = 0; an[46] = 0x00; an[47] = 37
            an[48] = 128
            an[49] = 248; an[50] = 0xFE; an[51] = 0x4E; an[52] = 0x5D
            an[53] = 128
            an[54:62] = ident
            an[62:64] = b"\x00\x00"
            fr = Frame(bytes(an), arr, a.jitter, self.serial); self.serial += 1
            at = max(1, arr // TICK_NS)
            self._add_arrival(at, fr)
            dt = max(at, self._ceil_tick(arr + a.irq))
            self._add_delivery(dt, fr)

    def phc_at(self, k, t_elapsed):
        # clock error at t_elapsed evaluated from tick-k state
        base = self.err_ns
        delta = t_elapsed - k * TICK_NS
        return self.plan.boot_ns + t_elapsed + base + trunc_div((self.osc + self.adj) * delta,
                                                               1_000_000_000_000_000)

    def tx_stamp_for(self, seq):
        ex = self.plan.exchanges[seq]
        return (self.plan.boot_ns + self.tick * TICK_NS + self.err_ns + ex.j3)

    def apply_step(self, delta_ns):
        self.err_ns += delta_ns
        self.steps += 1

    def write_adj(self, ppb):
        if ppb > 200000:
            ppb = 200000
        elif ppb < -200000:
            ppb = -200000
        self.adj = ppb * UPPB

    def on_delay_req(self, k, seq, target, ex):
        p = self.plan
        t_true = k * TICK_NS
        active = p.active_identity_at(t_true)
        t3 = p.boot_ns + t_true + self.err_ns + (ex.j3 if ex is not None else 0)
        self.t3_out = t3
        self.msg_lines.append("TX tick=%d t=%d type=DELAY_REQ seq=%d t3=%d target=%s active=%s" % (
            k, t_true, seq, t3, target.hex(), active.hex() if active else "none"))
        if active is None or target != active or ex is None:
            return
        if ex.loss_resp:
            return
        t4_true = t_true + p.d_sm + ex.corr_resp + ex.q_sm
        if t4_true >= self.end_ns + TICK_NS:
            return
        src_off = p.src_off_at(t4_true)
        t4 = p.boot_ns + t4_true + src_off + ex.j4
        resp = build_header(TYPE_DELAY_RESP, 44, ex.corr_resp, active, seq, ctrl=3)
        put_ts(resp, 34, t4)
        fr = Frame(bytes(resp), t4_true, 0, self.serial); self.serial += 1
        fr.resp_t4 = t4
        fr.stamp = self.phc_at(k, t4_true)
        fr.has_stamp = True
        at = max(1, t4_true // TICK_NS)
        dt = max(k + 1, at, self._ceil_tick(t4_true + ex.irq_resp))
        self._add_delivery(dt, fr)

    def log_msg(self, fr, k):
        name = {0: "SYNC", 1: "DELAY_REQ", 8: "FOLLOW_UP", 9: "DELAY_RESP", 11: "ANNOUNCE"}.get(fr.type, "?")
        extra = ""
        if fr.type == TYPE_FOLLOW_UP:
            extra = " t1=%d" % getattr(fr, "t1_val", 0)
        elif fr.type == TYPE_DELAY_RESP:
            extra = " t4=%d" % getattr(fr, "resp_t4", 0)
        self.msg_lines.append("MSG tick=%d t=%d type=%s seq=%d arr_true=%d stamp=%d%s" % (
            k, k * TICK_NS, name, fr.seq, fr.arrival_true, fr.stamp, extra))

    def run(self, out_dir=None):
        p = self.plan
        end_ticks = self.end_ns // TICK_NS
        # segment 0 oscillator update applied before interval [0,1ms)
        self.osc += p.ramp_gauss_at(0)
        fw = self.fw
        for k in range(1, end_ticks + 1):
            self.tick = k
            # advance clock over [(k-1)ms, k ms) at current osc+adj
            self.frac_as += self.osc + self.adj
            while self.frac_as >= 1_000_000_000:
                self.err_ns += 1
                self.frac_as -= 1_000_000_000
            while self.frac_as < 0:
                self.err_ns -= 1
                self.frac_as += 1_000_000_000
            t = k * TICK_NS
            if t % P.DT_NS == 0:
                seg = t // P.DT_NS
                if seg < len(p.rw) + 1:
                    self.osc += p.ramp_gauss_at(seg)
            if k % 10 == 0:
                self.truth_lines.append("%d,%d,%d,%d,%d,%d,%d" % (
                    t, p.boot_ns + t, self.err_ns, self.osc + self.adj,
                    self.osc, self.adj // UPPB, self.steps))
            # arrivals whose floor tick is k: compute model stamps
            alist = self.arrivals.pop(k, None)
            if alist:
                for fr in alist:
                    if not fr.has_stamp:
                        fr.stamp = self.phc_at(k, fr.arrival_true) + fr.jitter
            # deliveries at k
            dlist = self.deliveries.pop(k, None)
            if dlist:
                dlist.sort(key=lambda f: (f.arrival_true, f.prio, f.seq, f.serial))
                # the model logs all frames delivered at this tick before the firmware runs
                for fr in dlist:
                    self.log_msg(fr, k)
                for fr in dlist:
                    self.delivered_types[fr.type] = self.delivered_types.get(fr.type, 0) + 1
                    fw.handle_frame(self, fr, k)
            # (no periodic firmware wakeup: holdover is detected on the next frame)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
            with open(os.path.join(out_dir, "truth-%d.csv" % self.node), "w") as f:
                f.write("\n".join(self.truth_lines) + "\n")
            with open(os.path.join(out_dir, "msg-%d.log" % self.node), "w") as f:
                f.write("\n".join(self.msg_lines) + "\n")
        return self


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--node", type=int, default=-1)
    ap.add_argument("--out", default=None)
    ap.add_argument("--end-ns", type=int, default=END_NS)
    a = ap.parse_args(argv)
    nodes = range(3) if a.node < 0 else [a.node]
    for n in nodes:
        m = Model(a.seed, n, a.out, a.end_ns)
        m.run(a.out)
        if a.out:
            print("replay seed=%d node=%d samples=%d delivered=%s steps=%d" % (
                a.seed, n, len(m.truth_lines), m.delivered_types, m.steps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
