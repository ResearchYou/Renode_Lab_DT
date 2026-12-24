#!/usr/bin/env python3
"""Deterministic GridSync spike stimulus plan (shared by ClkProbe.cs and replay.py).

All arithmetic is integer (ns, and rate in units of 1e-6 ppb = "uppb") and all
draws come from SplitMix64, so the C# model and the Python replay can generate
bit-identical plans from the same seed without a floating-point dependency.
"""
MASK = (1 << 64) - 1
BASE_EPOCH_S = 1767225600          # 2026-01-01T00:00:00Z
TICK_NS = 1_000_000
DT_NS = 125_000_000
END_NS = 85_000_000_000
UPPB = 1_000_000                   # rate units per ppb
LOSS_T_NS = 5_000_000_000
CONGEST_START_NS = 18_000_000_000
CONGEST_END_NS = 43_000_000_000
RAMP_START_NS = 18_000_000_000
RAMP_END_NS = 28_000_000_000
PRIMARY_ID = bytes([0x00, 0x80, 0x63, 0xFF, 0xFE, 0x00, 0x00, 0x01])
BACKUP_ID = bytes([0x00, 0x80, 0x63, 0xFF, 0xFE, 0x00, 0x00, 0x02])


class Rng:
    def __init__(self, seed):
        self.s = seed & MASK

    def next(self):
        self.s = (self.s + 0x9E3779B97F4A7C15) & MASK
        z = self.s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
        return (z ^ (z >> 31)) & MASK

    def below(self, n):
        return self.next() % n

    def rng(self, lo, hi):
        """Integer in [lo, hi] inclusive."""
        return lo + self.below(hi - lo + 1)


def node_seed(seed, node):
    return (seed * 0x9E3779B97F4A7C15 + (node + 1) * 0xD1B54A32D192ED03) & MASK


def floor_div(a, b):
    return a // b


def trunc_div(a, b):
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q


def draw_jitter(r):
    u = r.rng(-50, 50)
    return floor_div(u + 4, 8) * 8


def queue_step(r, hits, ordinal, active):
    """Return queueing delay in ns; at most two of any eight consecutive messages."""
    hits[:] = [h for h in hits if ordinal - h < 8]
    if active and len(hits) < 2:
        chance = r.below(100)
        cand = r.rng(20000, 200000)
        if chance < 40:
            hits.append(ordinal)
            return cand
        return 0
    # still consume the same two draws to keep the draw sequence unconditional
    r.below(100)
    r.rng(20000, 200000)
    return 0


class Exchange:
    __slots__ = ("i", "t_dep", "have", "loss_fu", "loss_resp", "r_ms", "corr_sync",
                 "corr_fu", "corr_resp", "j1", "j2", "j3", "j4", "irq_sync",
                 "irq_fu", "irq_resp", "q_ms", "q_sm", "src_off", "chance_loss",
                 "chance_loss_kind", "chance_qm", "cand_qm", "chance_qs", "cand_qs")


class Announce:
    __slots__ = ("k", "t", "have", "lost", "irq", "jitter", "src_off", "chance")


class Plan:
    def __init__(self, seed, node):
        self.seed = seed
        self.node = node
        r = Rng(node_seed(seed, node))
        self.node_seed = node_seed(seed, node)
        self.boot_whole_s = BASE_EPOCH_S + r.rng(0, 365 * 86400 - 1)
        self.boot_frac_ns = r.rng(0, 999_999_999)
        self.boot_ns = self.boot_whole_s * 1_000_000_000 + self.boot_frac_ns
        self.err0_ns = r.rng(-1_000_000_000, 1_000_000_000)
        osc_sign = -1 if r.below(2) else 1
        self.osc_init_uppb = osc_sign * r.rng(10_000_000_000, 50_000_000_000)
        ramp_sign = -1 if r.below(2) else 1
        # 2 ppm in 10 s = 25 ppb per 125 ms
        self.ramp_delta_uppb = ramp_sign * 25 * UPPB
        self.nvic_ppm = r.rng(-100, 100)
        self.nvic_hz = (168_000_000 * (1_000_000 + self.nvic_ppm)) // 1_000_000
        self.mean_d_ns = r.rng(6000, 20000)
        asym_sign = -1 if r.below(2) else 1
        self.asym_ns = asym_sign * (r.rng(3000, 8000) & ~1)
        self.d_ms = self.mean_d_ns + self.asym_ns // 2
        self.d_sm = self.mean_d_ns - self.asym_ns // 2
        self.known_asym_ns = self.asym_ns // 2
        self.lost_ns = r.rng(44_000_000_000, 46_000_000_000)
        self.back_ns = self.lost_ns + 20_000_000_000
        self.prim_ns = self.back_ns + 10_000_000_000
        self.b_off_ns = r.rng(-200, 200)
        self.sync_phase_ns = r.rng(0, 125_000_000)
        self.ann_phase_ns = r.rng(0, 500_000_000)
        self.rw = []
        # exchanges: fixed loop condition on t_dep < END_NS
        self.exchanges = []
        i = 0
        ms_ord = 0
        sm_ord = 0
        ms_hits = []
        sm_hits = []
        prev_loss = False
        while True:
            t = self.sync_phase_ns + i * DT_NS
            if t >= END_NS:
                break
            e = Exchange()
            e.i = i
            e.t_dep = t
            e.have = t < self.lost_ns or t >= self.back_ns
            e.src_off = self.b_off_ns if (self.back_ns <= t < self.prim_ns) else 0
            e.r_ms = r.rng(5000, 300000)
            split = r.rng(2000, e.r_ms - 2000)
            e.corr_sync = split
            e.corr_fu = e.r_ms - split
            e.corr_resp = r.rng(5000, 300000)
            e.j1 = draw_jitter(r)
            e.j2 = draw_jitter(r)
            e.j3 = draw_jitter(r)
            e.j4 = draw_jitter(r)
            e.irq_sync = r.rng(50000, 500000)
            e.irq_fu = r.rng(50000, 500000)
            e.irq_resp = r.rng(50000, 500000)
            e.chance_loss = r.below(20)
            e.chance_loss_kind = r.below(2)
            loss_fu = loss_resp = False
            if e.have and t >= LOSS_T_NS and not prev_loss and e.chance_loss == 0:
                if e.chance_loss_kind == 0:
                    loss_fu = True
                else:
                    loss_resp = True
                prev_loss = True
            else:
                prev_loss = False
            e.loss_fu, e.loss_resp = loss_fu, loss_resp
            active = CONGEST_START_NS <= t < CONGEST_END_NS
            if e.have:
                ms_ord += 1
            e.q_ms = queue_step(r, ms_hits, ms_ord, active and e.have)
            e.chance_qm = None
            e.cand_qm = None
            if e.have and not loss_fu:
                sm_ord += 1
            e.q_sm = queue_step(r, sm_hits, sm_ord, active and e.have and not loss_fu)
            self.exchanges.append(e)
            i += 1
        self.announces = []
        k = 0
        prev_ann_lost = False
        while True:
            t = self.ann_phase_ns + k * 500_000_000
            if t >= END_NS:
                break
            a = Announce()
            a.k = k
            a.t = t
            a.have = t < self.lost_ns or t >= self.back_ns
            a.src_off = self.b_off_ns if (self.back_ns <= t < self.prim_ns) else 0
            a.irq = r.rng(50000, 500000)
            a.jitter = draw_jitter(r)
            a.chance = r.below(4)
            in_win = CONGEST_START_NS <= t < CONGEST_END_NS
            lost = False
            if in_win and not prev_ann_lost and a.chance == 0:
                lost = True
                prev_ann_lost = True
            else:
                prev_ann_lost = False
            a.lost = lost
            self.announces.append(a)
            k += 1
        # random walk draws: one per 125 ms segment, for the whole run
        for _ in range(END_NS // DT_NS + 2):
            # sum of 12 uniforms in [-2^31,2^31): variance 1, then scale to 5*sqrt(0.125) ppb
            s = 0
            for _j in range(12):
                s += r.below(1 << 32) - (1 << 31)
            # 1 sigma = 5 ppb * sqrt(0.125) = 1.76776695 ppb
            # integer uppb per unit: 1.76776695e6 ~ 1767767; use trunc division by 2^31
            self.rw.append(trunc_div(s * 1_767_767, 1 << 31))

    @staticmethod
    def seg_index(t_ns):
        return t_ns // DT_NS

    def ramp_gauss_at(self, seg):
        """Oscillator change applied at the 125 ms boundary of segment seg."""
        d = 0
        t = seg * DT_NS
        if RAMP_START_NS <= t < RAMP_END_NS:
            d += self.ramp_delta_uppb
        d += self.rw[seg]
        return d

    def src_off_at(self, t_ns):
        if self.back_ns <= t_ns < self.prim_ns:
            return self.b_off_ns
        return 0

    def active_identity_at(self, t_ns):
        if t_ns < self.lost_ns or t_ns >= self.prim_ns:
            return PRIMARY_ID
        if t_ns < self.back_ns:
            return None
        return BACKUP_ID

    def plan_lines(self):
        L = []
        L.append("PLAN node=%d seed=%d node_seed=%016x boot_ns=%d err0_ns=%d osc_init_uppb=%d ramp_delta_uppb=%d nvic_ppm=%d nvic_hz=%d mean_d_ns=%d asym_ns=%d known_asym_ns=%d lost_ns=%d back_ns=%d prim_ns=%d b_off_ns=%d sync_phase_ns=%d ann_phase_ns=%d" % (
            self.node, self.seed, self.node_seed, self.boot_ns, self.err0_ns,
            self.osc_init_uppb, self.ramp_delta_uppb, self.nvic_ppm, self.nvic_hz,
            self.mean_d_ns, self.asym_ns, self.known_asym_ns, self.lost_ns,
            self.back_ns, self.prim_ns, self.b_off_ns, self.sync_phase_ns,
            self.ann_phase_ns))
        for e in self.exchanges:
            L.append("EXCH i=%d t=%d have=%d lfu=%d lresp=%d r=%d cs=%d cf=%d cr=%d j=%d,%d,%d,%d irq=%d,%d,%d cl=%d ck=%d qm=%d qs=%d" % (
                e.i, e.t_dep, int(e.have), int(e.loss_fu), int(e.loss_resp),
                e.r_ms, e.corr_sync, e.corr_fu, e.corr_resp,
                e.j1, e.j2, e.j3, e.j4, e.irq_sync, e.irq_fu, e.irq_resp,
                e.chance_loss, e.chance_loss_kind, e.q_ms, e.q_sm))
        for a in self.announces:
            L.append("ANN k=%d t=%d have=%d lost=%d irq=%d j=%d ch=%d" % (
                a.k, a.t, int(a.have), int(a.lost), a.irq, a.jitter, a.chance))
        for idx, v in enumerate(self.rw):
            L.append("RW seg=%d v=%d" % (idx, v))
        return L
