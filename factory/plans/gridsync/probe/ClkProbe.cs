// GridSync first-spike trusted node model: PHC, PTP-lite exchange, drawn stimulus.
// All plan values and clock arithmetic are integer (ns, rates in 1e-6 ppb), from
// SplitMix64 on (seed, node). The truth log is sampled every 10 ms; msg log
// starts with every drawn plan value. See plan.py / replay.py for the twin.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class ClkProbe : IDoubleWordPeripheral, IKnownSize
    {
        public ClkProbe(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000, this, "tick", 1, Direction.Ascending,
                true, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTick;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x300;
        public int Seed { get; set; }
        public int Node { get; set; }
        public string OutDir { get; set; }

        public void Reset() { }

        // ---------- integer helpers ----------
        private const long MASK64L = -1L;
        private const long TICK = 1000000L;
        private const long DT = 125000000L;
        private const long END_NS = 85000000000L;
        private const long LOSS_T = 5000000000L;
        private const long CONGEST_A = 18000000000L;
        private const long CONGEST_B = 43000000000L;
        private const long RAMP_A = 18000000000L;
        private const long RAMP_B = 28000000000L;
        private const long UPPB = 1000000L;
        private static readonly byte[] PRIMARY_ID = { 0x00, 0x80, 0x63, 0xFF, 0xFE, 0x00, 0x00, 0x01 };
        private static readonly byte[] BACKUP_ID = { 0x00, 0x80, 0x63, 0xFF, 0xFE, 0x00, 0x00, 0x02 };

        private static long TruncDiv(long a, long b)
        {
            long q = Math.Abs(a) / Math.Abs(b);
            if ((a < 0) != (b < 0)) q = -q;
            return q;
        }

        private static long FloorDiv(long a, long b)
        {
            long q = a / b;
            if ((a % b != 0) && ((a < 0) != (b < 0))) q--;
            return q;
        }

        private class Rng
        {
            private ulong s;
            public Rng(ulong seed) { s = seed; }
            public ulong Next()
            {
                unchecked
                {
                    s += 0x9E3779B97F4A7C15UL;
                    ulong z = s;
                    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
                    z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
                    return z ^ (z >> 31);
                }
            }
            public ulong Below(ulong n) { return Next() % n; }
            public long Range(long lo, long hi) { return lo + (long)Below((ulong)(hi - lo + 1)); }
        }

        private static long NodeSeed(int seed, int node)
        {
            unchecked
            {
                ulong a = (ulong)seed * 0x9E3779B97F4A7C15UL;
                ulong b = (ulong)(node + 1) * 0xD1B54A32D192ED03UL;
                return (long)(a + b);
            }
        }

        private static long DrawJitter(Rng r)
        {
            long u = r.Range(-50, 50);
            return FloorDiv(u + 4, 8) * 8;
        }

        private class Exch
        {
            public int i;
            public long t_dep, r_ms, corr_sync, corr_fu, corr_resp;
            public long j1, j2, j3, j4, irq_sync, irq_fu, irq_resp, q_ms, q_sm, src_off;
            public long cl, ck;
            public bool have, loss_fu, loss_resp;
        }

        private class Ann
        {
            public int k;
            public long t, irq, jitter, ch, src_off;
            public bool have, lost;
        }

        private class Plan
        {
            public int seed, node;
            public long node_seed, boot_ns, err0_ns, osc_init_uppb, ramp_delta_uppb;
            public int nvic_ppm, nvic_hz;
            public long mean_d_ns, asym_ns, known_asym_ns, d_ms, d_sm;
            public long lost_ns, back_ns, prim_ns, b_off_ns, sync_phase_ns, ann_phase_ns;
            public long[] rw;
            public List<Exch> exchanges = new List<Exch>();
            public List<Ann> announces = new List<Ann>();

            public Plan(int seed, int node)
            {
                this.seed = seed;
                this.node = node;
                node_seed = NodeSeed(seed, node);
                var r = new Rng(unchecked((ulong)node_seed));
                long boot_whole = 1767225600L + r.Range(0, 365L * 86400L - 1);
                long boot_frac = r.Range(0, 999999999L);
                boot_ns = boot_whole * 1000000000L + boot_frac;
                err0_ns = r.Range(-1000000000L, 1000000000L);
                long osc_sign = r.Below(2) == 0UL ? 1L : -1L;
                osc_init_uppb = osc_sign * r.Range(10000000000L, 50000000000L);
                long ramp_sign = r.Below(2) == 0UL ? 1L : -1L;
                ramp_delta_uppb = ramp_sign * 25L * UPPB;
                nvic_ppm = (int)r.Range(-100L, 100L);
                nvic_hz = (int)((168000000L * (1000000L + nvic_ppm)) / 1000000L);
                mean_d_ns = r.Range(6000L, 20000L);
                long asym_sign = r.Below(2) == 0UL ? 1L : -1L;
                asym_ns = asym_sign * (r.Range(3000L, 8000L) & ~1L);
                d_ms = mean_d_ns + asym_ns / 2;
                d_sm = mean_d_ns - asym_ns / 2;
                known_asym_ns = asym_ns / 2;
                lost_ns = r.Range(44000000000L, 46000000000L);
                back_ns = lost_ns + 20000000000L;
                prim_ns = back_ns + 10000000000L;
                b_off_ns = r.Range(-200L, 200L);
                sync_phase_ns = r.Range(0L, 125000000L);
                ann_phase_ns = r.Range(0L, 500000000L);
                int i = 0;
                long ms_ord = 0, sm_ord = 0;
                var ms_hits = new List<long>();
                var sm_hits = new List<long>();
                bool prev_loss = false;
                while (true)
                {
                    long t = sync_phase_ns + i * DT;
                    if (t >= END_NS) break;
                    var e = new Exch();
                    e.i = i;
                    e.t_dep = t;
                    e.have = t < lost_ns || t >= back_ns;
                    e.src_off = (back_ns <= t && t < prim_ns) ? b_off_ns : 0;
                    e.r_ms = r.Range(5000L, 300000L);
                    long split = r.Range(2000L, e.r_ms - 2000L);
                    e.corr_sync = split;
                    e.corr_fu = e.r_ms - split;
                    e.corr_resp = r.Range(5000L, 300000L);
                    e.j1 = DrawJitter(r);
                    e.j2 = DrawJitter(r);
                    e.j3 = DrawJitter(r);
                    e.j4 = DrawJitter(r);
                    e.irq_sync = r.Range(50000L, 500000L);
                    e.irq_fu = r.Range(50000L, 500000L);
                    e.irq_resp = r.Range(50000L, 500000L);
                    e.cl = r.Range(0L, 19L);
                    e.ck = r.Range(0L, 1L);
                    if (e.have && t >= LOSS_T && !prev_loss && e.cl == 0)
                    {
                        if (e.ck == 0) e.loss_fu = true; else e.loss_resp = true;
                        prev_loss = true;
                    }
                    else
                    {
                        prev_loss = false;
                    }
                    bool active = CONGEST_A <= t && t < CONGEST_B;
                    if (e.have) ms_ord++;
                    e.q_ms = QueueStep(r, ms_hits, ms_ord, active && e.have);
                    if (e.have && !e.loss_fu) sm_ord++;
                    e.q_sm = QueueStep(r, sm_hits, sm_ord, active && e.have && !e.loss_fu);
                    exchanges.Add(e);
                    i++;
                }
                int k = 0;
                bool prev_ann_lost = false;
                while (true)
                {
                    long t = ann_phase_ns + k * 500000000L;
                    if (t >= END_NS) break;
                    var a = new Ann();
                    a.k = k;
                    a.t = t;
                    a.have = t < lost_ns || t >= back_ns;
                    a.src_off = (back_ns <= t && t < prim_ns) ? b_off_ns : 0;
                    a.irq = r.Range(50000L, 500000L);
                    a.jitter = DrawJitter(r);
                    a.ch = r.Range(0L, 3L);
                    bool in_win = CONGEST_A <= t && t < CONGEST_B;
                    bool lost = false;
                    if (in_win && !prev_ann_lost && a.ch == 0) { lost = true; prev_ann_lost = true; }
                    else { prev_ann_lost = false; }
                    a.lost = lost;
                    announces.Add(a);
                    k++;
                }
                int nrw = (int)(END_NS / DT) + 2;
                rw = new long[nrw];
                for (int idx = 0; idx < nrw; idx++)
                {
                    long s = 0;
                    for (int j = 0; j < 12; j++)
                    {
                        s += (long)(r.Below(1UL << 32)) - (1L << 31);
                    }
                    rw[idx] = TruncDiv(s * 1767767L, 1L << 31);
                }
            }

            private static long QueueStep(Rng r, List<long> hits, long ordinal, bool active)
            {
                hits.RemoveAll(h => ordinal - h >= 8);
                if (active && hits.Count < 2)
                {
                    long chance = (long)r.Below(100);
                    long cand = r.Range(20000L, 200000L);
                    if (chance < 40L)
                    {
                        hits.Add(ordinal);
                        return cand;
                    }
                    return 0;
                }
                r.Below(100);
                r.Range(20000L, 200000L);
                return 0;
            }

            public long RampGaussAt(int seg)
            {
                long d = 0;
                long t = (long)seg * DT;
                if (RAMP_A <= t && t < RAMP_B) d += ramp_delta_uppb;
                d += rw[seg];
                return d;
            }

            public long SrcOffAt(long t)
            {
                return (back_ns <= t && t < prim_ns) ? b_off_ns : 0;
            }

            public byte[] ActiveIdentityAt(long t)
            {
                if (t < lost_ns || t >= prim_ns) return PRIMARY_ID;
                if (t < back_ns) return null;
                return BACKUP_ID;
            }

            public List<string> PlanLines()
            {
                var L = new List<string>();
                L.Add(string.Format(CultureInfo.InvariantCulture,
                    "PLAN node={0} seed={1} node_seed={2:x16} boot_ns={3} err0_ns={4} osc_init_uppb={5} ramp_delta_uppb={6} nvic_ppm={7} nvic_hz={8} mean_d_ns={9} asym_ns={10} known_asym_ns={11} lost_ns={12} back_ns={13} prim_ns={14} b_off_ns={15} sync_phase_ns={16} ann_phase_ns={17}",
                    node, seed, unchecked((ulong)node_seed), boot_ns, err0_ns, osc_init_uppb,
                    ramp_delta_uppb, nvic_ppm, nvic_hz, mean_d_ns, asym_ns, known_asym_ns,
                    lost_ns, back_ns, prim_ns, b_off_ns, sync_phase_ns, ann_phase_ns));
                foreach (var e in exchanges)
                {
                    L.Add(string.Format(CultureInfo.InvariantCulture,
                        "EXCH i={0} t={1} have={2} lfu={3} lresp={4} r={5} cs={6} cf={7} cr={8} j={9},{10},{11},{12} irq={13},{14},{15} cl={16} ck={17} qm={18} qs={19}",
                        e.i, e.t_dep, e.have ? 1 : 0, e.loss_fu ? 1 : 0, e.loss_resp ? 1 : 0,
                        e.r_ms, e.corr_sync, e.corr_fu, e.corr_resp, e.j1, e.j2, e.j3, e.j4,
                        e.irq_sync, e.irq_fu, e.irq_resp, e.cl, e.ck, e.q_ms, e.q_sm));
                }
                foreach (var a in announces)
                {
                    L.Add(string.Format(CultureInfo.InvariantCulture,
                        "ANN k={0} t={1} have={2} lost={3} irq={4} j={5} ch={6}",
                        a.k, a.t, a.have ? 1 : 0, a.lost ? 1 : 0, a.irq, a.jitter, a.ch));
                }
                for (int idx = 0; idx < rw.Length; idx++)
                {
                    L.Add(string.Format(CultureInfo.InvariantCulture, "RW seg={0} v={1}", idx, rw[idx]));
                }
                return L;
            }
        }

        private class Frame
        {
            public byte[] data;
            public long arrival_true;
            public long jitter;
            public long stamp;
            public int prio, seq, serial;
            public long t1_val, resp_t4;
            public bool has_stamp;
        }

        // ---------- frame encoding ----------
        private static void Put16(byte[] b, int o, int v) { b[o] = (byte)(v >> 8); b[o + 1] = (byte)v; }
        private static void Put32(byte[] b, int o, long v)
        {
            b[o] = (byte)(v >> 24); b[o + 1] = (byte)(v >> 16);
            b[o + 2] = (byte)(v >> 8); b[o + 3] = (byte)v;
        }
        private static void Put64s(byte[] b, int o, long v)
        {
            ulong u = unchecked((ulong)v);
            for (int i = 0; i < 8; i++) b[o + 7 - i] = (byte)(u >> (8 * i));
        }
        private static int Be16(byte[] b, int o) { return (b[o] << 8) | b[o + 1]; }
        private static void PutTs(byte[] b, int o, long ns)
        {
            long sec = ns / 1000000000L;
            long nsec = ns % 1000000000L;
            for (int i = 0; i < 6; i++) b[o + 5 - i] = (byte)(sec >> (8 * i));
            Put32(b, o + 6, nsec);
        }
        private static byte[] BuildHeader(int mtype, int len, long corr_ns, byte[] id, int seq, int flags, int ctrl)
        {
            var b = new byte[len];
            b[0] = (byte)(mtype & 0x0F);
            b[1] = 0x02;
            Put16(b, 2, len);
            b[4] = 0;
            Put16(b, 6, flags);
            Put64s(b, 8, corr_ns * 65536L);
            Array.Copy(id, 0, b, 20, 8);
            Put16(b, 28, 1);
            Put16(b, 30, seq & 0xFFFF);
            b[32] = (byte)ctrl;
            return b;
        }
        private static string Hex(byte[] b)
        {
            var chars = new char[b.Length * 2];
            const string hx = "0123456789abcdef";
            for (int i = 0; i < b.Length; i++)
            {
                chars[2 * i] = hx[b[i] >> 4];
                chars[2 * i + 1] = hx[b[i] & 15];
            }
            return new string(chars);
        }
        private static bool BytesEqual(byte[] a, byte[] b)
        {
            if (a.Length != b.Length) return false;
            for (int i = 0; i < a.Length; i++) if (a[i] != b[i]) return false;
            return true;
        }

        // ---------- model state ----------
        private Plan plan;
        private long errNs, fracAs, osc, adj, steps, tick;
        private long bootNs { get { return plan.boot_ns; } }
        private long endNs = END_NS;
        private StreamWriter truthLog, msgLog;
        private readonly Dictionary<long, List<Frame>> arrivals = new Dictionary<long, List<Frame>>();
        private readonly Dictionary<long, List<Frame>> deliveries = new Dictionary<long, List<Frame>>();
        private readonly Queue<Frame> rxQueue = new Queue<Frame>();
        private readonly byte[] txBuf = new byte[128];
        private uint stepLo;
        private long txStamp, phcLatched;
        private int txLen, serial;

        private void AddArrival(long t, Frame fr)
        {
            List<Frame> l;
            if (!arrivals.TryGetValue(t, out l)) { l = new List<Frame>(); arrivals[t] = l; }
            l.Add(fr);
        }
        private void AddDelivery(long t, Frame fr)
        {
            List<Frame> l;
            if (!deliveries.TryGetValue(t, out l)) { l = new List<Frame>(); deliveries[t] = l; }
            l.Add(fr);
        }
        private static long CeilTick(long t) { return (t + TICK - 1) / TICK; }

        private void Init()
        {
            plan = new Plan(Seed, Node);
            errNs = plan.err0_ns;
            fracAs = 0;
            osc = plan.osc_init_uppb + plan.RampGaussAt(0);
            adj = 0;
            steps = 0;
            tick = 0;
            if (!string.IsNullOrEmpty(OutDir))
            {
                Directory.CreateDirectory(OutDir);
                msgLog = new StreamWriter(Path.Combine(OutDir, "msg-" + Node + ".log"), false);
                msgLog.AutoFlush = true;
                truthLog = new StreamWriter(Path.Combine(OutDir, "truth-" + Node + ".csv"), false);
                truthLog.AutoFlush = true;
                foreach (var line in plan.PlanLines()) msgLog.WriteLine(line);
            }
            ScheduleFixed();
        }

        private Frame MakeFrame(byte[] data, long arrivalTrue, long jitter, int prio)
        {
            var fr = new Frame();
            fr.data = data;
            fr.arrival_true = arrivalTrue;
            fr.jitter = jitter;
            fr.prio = prio;
            fr.seq = Be16(data, 30);
            fr.serial = serial++;
            return fr;
        }

        private void ScheduleFixed()
        {
            foreach (var e in plan.exchanges)
            {
                if (!e.have) continue;
                long t_dep = e.t_dep;
                long arr = t_dep + plan.d_ms + e.r_ms + e.q_ms;
                byte[] syncId = plan.ActiveIdentityAt(t_dep);
                byte[] sync = BuildHeader(0, 34, e.corr_sync, syncId, e.i, 0x0200, 0);
                var fr = MakeFrame(sync, arr, e.j2, 0);
                long at = Math.Max(1, arr / TICK);
                AddArrival(at, fr);
                long dt = Math.Max(at, Math.Max(1, CeilTick(arr + e.irq_sync)));
                AddDelivery(dt, fr);
                if (!e.loss_fu)
                {
                    long t1 = plan.boot_ns + t_dep + e.src_off + e.j1;
                    byte[] fu = BuildHeader(8, 44, e.corr_fu, syncId, e.i, 0, 2);
                    PutTs(fu, 34, t1);
                    var ffr = MakeFrame(fu, arr, 0, 1);
                    ffr.t1_val = t1;
                    AddArrival(at, ffr);
                    long fdt = Math.Max(dt, Math.Max(at, Math.Max(1, CeilTick(arr + e.irq_fu))));
                    AddDelivery(fdt, ffr);
                }
            }
            foreach (var a in plan.announces)
            {
                if (!a.have || a.lost) continue;
                byte[] ident = plan.ActiveIdentityAt(a.t);
                if (ident == null) continue;
                byte[] an = BuildHeader(11, 64, 0, ident, a.k & 0xFFFF, 0, 5);
                PutTs(an, 34, plan.boot_ns + a.t + a.src_off);
                an[44] = 0; an[45] = 0; an[46] = 0; an[47] = 37;
                an[48] = 128; an[49] = 248; an[50] = 0xFE; an[51] = 0x4E; an[52] = 0x5D;
                an[53] = 128;
                Array.Copy(ident, 0, an, 54, 8);
                var fr = MakeFrame(an, a.t, a.jitter, 3);
                long at = Math.Max(1, a.t / TICK);
                AddArrival(at, fr);
                long dt = Math.Max(at, Math.Max(1, CeilTick(a.t + a.irq)));
                AddDelivery(dt, fr);
            }
        }

        private long PhcAt(long k, long tElapsed)
        {
            long delta = tElapsed - k * TICK;
            return bootNs + tElapsed + errNs + TruncDiv((osc + adj) * delta, 1000000000000000L);
        }
        private long PhcNowTick()
        {
            return plan.boot_ns + tick * TICK + errNs;
        }

        private void LogMsg(Frame fr, long k)
        {
            if (msgLog == null) return;
            int mt = fr.data[0] & 0x0F;
            string name = mt == 0 ? "SYNC" :
                mt == 1 ? "DELAY_REQ" :
                mt == 8 ? "FOLLOW_UP" :
                mt == 9 ? "DELAY_RESP" :
                mt == 11 ? "ANNOUNCE" : "?";
            string extra = "";
            if (mt == 8) extra = " t1=" + fr.t1_val;
            else if (mt == 9) extra = " t4=" + fr.resp_t4;
            msgLog.WriteLine(string.Format(CultureInfo.InvariantCulture,
                "MSG tick={0} t={1} type={2} seq={3} arr_true={4} stamp={5}{6}",
                k, k * TICK, name, fr.seq, fr.arrival_true, fr.stamp, extra));
        }

        private void OnTick()
        {
            if (plan == null) Init();
            tick++;
            fracAs += osc + adj;
            while (fracAs >= 1000000000L) { errNs++; fracAs -= 1000000000L; }
            while (fracAs < 0) { errNs--; fracAs += 1000000000L; }
            long t = tick * TICK;
            if (t % DT == 0)
            {
                int seg = (int)(t / DT);
                if (seg < plan.rw.Length + 1) osc += plan.RampGaussAt(seg);
            }
            if (tick % 10 == 0 && truthLog != null)
            {
                truthLog.WriteLine(string.Format(CultureInfo.InvariantCulture, "{0},{1},{2},{3},{4},{5},{6}",
                    t, plan.boot_ns + t, errNs, osc + adj, osc, adj / UPPB, steps));
            }
            List<Frame> al;
            if (arrivals.TryGetValue(tick, out al))
            {
                foreach (var fr in al)
                {
                    if (!fr.has_stamp) fr.stamp = PhcAt(tick, fr.arrival_true) + fr.jitter;
                }
                arrivals.Remove(tick);
            }
            List<Frame> dl;
            if (deliveries.TryGetValue(tick, out dl))
            {
                dl.Sort(CompareFrame);
                foreach (var fr in dl)
                {
                    LogMsg(fr, tick);
                    rxQueue.Enqueue(fr);
                }
                deliveries.Remove(tick);
                if (rxQueue.Count > 0) IRQ.Set(true);
            }
        }

        private static int CompareFrame(Frame a, Frame b)
        {
            int c = a.arrival_true.CompareTo(b.arrival_true);
            if (c != 0) return c;
            c = a.prio.CompareTo(b.prio);
            if (c != 0) return c;
            c = a.seq.CompareTo(b.seq);
            if (c != 0) return c;
            return a.serial.CompareTo(b.serial);
        }

        private void ProcessTx(byte[] data, int len)
        {
            if (len < 44 || (data[0] & 0x0F) != 1) return;
            int seq = Be16(data, 30);
            var target = new byte[8];
            Array.Copy(data, 44, target, 0, 8);
            Exch ex = seq < plan.exchanges.Count ? plan.exchanges[seq] : null;
            long tTrue = tick * TICK;
            byte[] active = plan.ActiveIdentityAt(tTrue);
            long t3 = plan.boot_ns + tTrue + errNs + (ex != null ? ex.j3 : 0);
            txStamp = t3;
            if (msgLog != null)
            {
                msgLog.WriteLine(string.Format(CultureInfo.InvariantCulture,
                    "TX tick={0} t={1} type=DELAY_REQ seq={2} t3={3} target={4} active={5}",
                    tick, tTrue, seq, t3, Hex(target), active == null ? "none" : Hex(active)));
            }
            if (active == null || !BytesEqual(target, active) || ex == null) return;
            if (ex.loss_resp) return;
            long t4True = tTrue + plan.d_sm + ex.corr_resp + ex.q_sm;
            if (t4True >= endNs + TICK) return;
            long srcOff = plan.SrcOffAt(t4True);
            long t4 = plan.boot_ns + t4True + srcOff + ex.j4;
            byte[] resp = BuildHeader(9, 44, ex.corr_resp, active, seq, 0, 3);
            PutTs(resp, 34, t4);
            var fr = MakeFrame(resp, t4True, 0, 2);
            fr.stamp = PhcAt(tick, t4True);
            fr.has_stamp = true;
            fr.resp_t4 = t4;
            long at = Math.Max(1, t4True / TICK);
            long dt = Math.Max(tick + 1, Math.Max(at, Math.Max(1, CeilTick(t4True + ex.irq_resp))));
            AddDelivery(dt, fr);
        }

        // ---------- register interface ----------
        public uint ReadDoubleWord(long offset)
        {
            if (plan == null) Init();
            switch (offset)
            {
                case 0x00: IRQ.Set(false); return (uint)rxQueue.Count;
                case 0x04: phcLatched = PhcNowTick(); return (uint)phcLatched;
                case 0x08: return (uint)(phcLatched >> 32);
                case 0x0C: return unchecked((uint)(int)plan.known_asym_ns);
                case 0x10: return rxQueue.Count > 0 ? (uint)rxQueue.Peek().data.Length : 0u;
                case 0x14: return rxQueue.Count > 0 ? (uint)rxQueue.Peek().stamp : 0u;
                case 0x18: return rxQueue.Count > 0 ? (uint)(rxQueue.Peek().stamp >> 32) : 0u;
                case 0x24: return (uint)txStamp;
                case 0x28: return (uint)(txStamp >> 32);
            }
            if (offset >= 0x100 && offset < 0x180)
            {
                if (rxQueue.Count == 0) return 0;
                var d = rxQueue.Peek().data;
                int i = (int)(offset - 0x100);
                uint w = 0;
                for (int j = 0; j < 4 && i + j < d.Length; j++) w |= (uint)d[i + j] << (8 * j);
                return w;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if (plan == null) Init();
            if (offset == 0x1C)
            {
                if (rxQueue.Count > 0) rxQueue.Dequeue();
                if (rxQueue.Count == 0) IRQ.Set(false);
            }
            else if (offset == 0x20)
            {
                txLen = (int)value;
                var buf = new byte[txLen];
                Array.Copy(txBuf, buf, Math.Min(txLen, txBuf.Length));
                ProcessTx(buf, txLen);
            }
            else if (offset == 0x30)
            {
                int ppb = (int)value;
                if (ppb > 200000) ppb = 200000;
                else if (ppb < -200000) ppb = -200000;
                adj = (long)ppb * UPPB;
            }
            else if (offset == 0x34)
            {
                stepLo = value;
            }
            else if (offset == 0x38)
            {
                long delta = (long)unchecked(((ulong)value << 32) | stepLo);
                errNs += delta;
                steps++;
            }
            else if (offset >= 0x200 && offset < 0x280)
            {
                int i = (int)(offset - 0x200);
                for (int j = 0; j < 4; j++)
                {
                    if (i + j < txBuf.Length) txBuf[i + j] = (byte)(value >> (8 * j));
                }
            }
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
    }
}
