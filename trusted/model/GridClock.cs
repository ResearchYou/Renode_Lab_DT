// The trusted clock of one GridSync node: crystal and hardware clock (PHC), time stamps, the path to
// the grandmasters, the grandmasters, and the evidence logs.
//
// It draws nothing: gs_plan.py wrote every message and every fault into the plan file. gs_twin.py is
// this file in Python, line for line, and the validator replays each run with it: change both.
// All arithmetic is in integers: ns, and rates in 1e-6 ppb ("uppb"). A double has 256 ns of
// resolution at today's epoch.
//
// The firmware reaches the model only through the registers below. The two logs are written here, in the
// simulator's process; no register shows true time, and ticks are off from milliseconds by a drawn amount.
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
    public class GridClock : IDoubleWordPeripheral, IKnownSize
    {
        public GridClock(IMachine machine)
        {
            // A tick lasts exactly 1 ms of the simulator's time, in which instructions and every other peripheral
            // run, while the model counts tick_ns of true time for it. So nothing on the chip shows true time.
            timer = new LimitTimer(machine.ClockSource, 1000000000, this, "tick", 1000000, Direction.Ascending,
                false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTick;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x300;

        // Where truth.csv and events.log go; set it before Plan.
        public string Logs { get; set; }

        public string Plan
        {
            get { return planPath; }
            set { planPath = value; Load(value); }
        }

        public void Reset()
        {
            // The clock and the network do not stop when the firmware resets its chip.
            IRQ.Set(false);
            if (k > 0 && !ended) Event("RESET " + N(k));
        }

        private const long Frac = 1000000000000000L;    // one ns in uppb x ns
        private const long Uppb = 1000000L;
        private const long Dt = 125000000L;
        private const long TruthEvery = 10;
        private const long Heartbeat = 100;
        private const int MaxPpb = 200000;
        private const long MaxStep = 10000000000000L;
        private const long PortOff = 60000L;

        private class Frame
        {
            public long Arrival, Jitter, Stamp;
            public string What;
            public byte[] Data;
        }

        private class Exchange
        {
            public long T, Q, Corr, Irq, J3, J4;
            public bool Lost;
            public string Kind;
        }

        private class Master
        {
            public byte[] Source;
            public long Start, End, Off;
        }

        // --- the plan ---------------------------------------------------------------------------

        private void Load(string path)
        {
            foreach (var line in File.ReadAllLines(path))
            {
                var w = line.Split(' ');
                switch (w[0])
                {
                    case "K":
                        if (w[1] == "own") own = Bytes(w[2]);
                        else if (w[1] == "master") told = Bytes(w[2]);
                        else keys[w[1]] = L(w[2]);
                        break;
                    case "O": crystal.Add(L(w[1])); break;
                    case "M": masters.Add(new Master { Source = Bytes(w[1]), Start = L(w[2]), End = L(w[3]), Off = L(w[4]) }); break;
                    case "R":
                        exchanges.Add(new Exchange { T = L(w[1]), Lost = w[2] == "1", Q = L(w[3]), Corr = L(w[4]),
                            Irq = L(w[5]), J3 = L(w[6]), J4 = L(w[7]), Kind = w[8] });
                        break;
                    case "F":
                        if (tickNs == 0) tickNs = keys["tick_ns"];
                        Schedule(new Frame { Arrival = L(w[1]), Jitter = L(w[3]), What = w[4], Data = Bytes(w[5]) }, L(w[2]));
                        break;
                }
            }
            boot = keys["boot"];
            err = keys["err0"];
            dMs = keys["d_ms"];
            dSm = keys["d_sm"];
            ticks = keys["end"] / tickNs;
            osc = crystal[0];
            truth = new StreamWriter(Path.Combine(Logs, "truth.csv"), false) { AutoFlush = true };
            events = new StreamWriter(Path.Combine(Logs, "events.log"), false) { AutoFlush = true };
            truth.Write("t_ns,err_ns,osc_uppb,adj_ppb,steps,quality\n");
            timer.Enabled = true;
        }

        private static long L(string text) { return long.Parse(text, CultureInfo.InvariantCulture); }
        private static string N(long value) { return value.ToString(CultureInfo.InvariantCulture); }

        private static byte[] Bytes(string hex)
        {
            var b = new byte[hex.Length / 2];
            for (int i = 0; i < b.Length; i++) b[i] = Convert.ToByte(hex.Substring(2 * i, 2), 16);
            return b;
        }

        private static string Hex(byte[] b) { return BitConverter.ToString(b).Replace("-", "").ToLowerInvariant(); }

        private void Event(string line) { if (events != null) events.Write(line + "\n"); }

        // --- time -------------------------------------------------------------------------------

        private static long Floor(long a, long b)
        {
            long q = a / b;
            return a % b != 0 && (a < 0) != (b < 0) ? q - 1 : q;
        }

        private void Schedule(Frame f, long deliver)
        {
            long tick = f.Arrival / tickNs + 1;
            Add(arrivals, tick, f);
            Add(deliveries, Math.Max(tick, Math.Max((deliver + tickNs - 1) / tickNs, k + 1)), f);
        }

        private static void Add(Dictionary<long, List<Frame>> where, long tick, Frame f)
        {
            List<Frame> list;
            if (!where.TryGetValue(tick, out list)) where[tick] = list = new List<Frame>();
            list.Add(f);
        }

        private void OnTick()
        {
            if (ended) return;
            List<Frame> list;
            long rate = osc + adj * Uppb;
            if (arrivals.TryGetValue(k + 1, out list))
            {
                foreach (var f in list)
                    f.Stamp = boot + f.Arrival + err + Floor(frac + rate * (f.Arrival - k * tickNs), Frac) + f.Jitter;
                arrivals.Remove(k + 1);
            }
            frac += rate * tickNs;
            long whole = Floor(frac, Frac);
            err += whole;
            frac -= whole * Frac;
            k++;
            while ((seg + 1) * Dt <= k * tickNs) osc = crystal[(int)++seg];
            if (k % TruthEvery == 0)
                truth.Write(N(k * tickNs) + "," + N(err) + "," + N(osc) + "," + N(adj) + "," + N(steps) + "," + N(quality) + "\n");
            bool raise = k % Heartbeat == 0;
            if (deliveries.TryGetValue(k, out list))
            {
                foreach (var f in list)
                {
                    queue.Enqueue(f);
                    Event("RX " + N(k) + " " + f.What + " " + N(f.Stamp) + " " + Hex(f.Data));
                }
                deliveries.Remove(k);
                raise = true;
            }
            if (k >= ticks)
            {
                // The firmware's answer to the last tick is not part of the run.
                ended = true;
                truth.Write("END " + N(k) + "\n");
                Event("END " + N(k));
                return;
            }
            if (raise) IRQ.Set(true);
        }

        // --- the masters' answer to a Delay_Req -------------------------------------------------

        private long Now() { return boot + k * tickNs + err; }

        private void Send(byte[] data)
        {
            if (ended) return;
            long t = k * tickNs;
            long index = Math.Min(Math.Max(Floor(t - exchanges[0].T, Dt), 0), exchanges.Count - 1);
            var e = exchanges[(int)index];
            t3 = Now() + e.J3;
            Event("TX " + N(k) + " " + N(t3) + " " + Hex(data));
            if (data.Length < 54 || (data[0] & 0x0F) != 1 || (data[1] & 0x0F) != 2 || data[4] != 0) return;
            var target = Part(data, 44);
            var master = masters.Find(m => Same(m.Source, target) && m.Start <= t && t < m.End);
            if (master == null) return;
            var me = Part(data, 20);
            int seq = data[30] << 8 | data[31];
            long there = t + dSm + e.Corr / 65536 + e.Q;
            long t4 = boot + there + master.Off + e.J4;
            long arrival = there + dMs;
            if (e.Kind == "resp-port")
            {
                var other = (byte[])me.Clone();
                int port = (other[8] << 8 | other[9]) + 1;
                other[8] = (byte)(port >> 8);
                other[9] = (byte)port;
                Schedule(Answer(arrival, target, other, seq, t4 + PortOff, e.Corr, "other-port"), arrival + e.Irq);
            }
            else if (e.Kind == "resp-seq" && hasLastT4)
            {
                Schedule(Answer(arrival, target, me, seq - 1, lastT4, e.Corr, "old-answer"), arrival + e.Irq);
            }
            lastT4 = t4;
            hasLastT4 = true;
            if (!e.Lost) Schedule(Answer(arrival, target, me, seq, t4, e.Corr, "answer"), arrival + e.Irq);
        }

        private static Frame Answer(long arrival, byte[] source, byte[] requester, int seq, long t4, long corr, string what)
        {
            var b = new byte[54];
            b[0] = 9;
            b[1] = 2;
            b[3] = 54;
            Put(b, 8, 8, corr);
            Array.Copy(source, 0, b, 20, 10);
            Put(b, 30, 2, seq & 0xFFFF);
            Put(b, 34, 6, t4 / 1000000000L);
            Put(b, 40, 4, t4 % 1000000000L);
            Array.Copy(requester, 0, b, 44, 10);
            return new Frame { Arrival = arrival, What = what, Data = b };
        }

        private static void Put(byte[] b, int at, int size, long value)
        {
            for (int i = 0; i < size; i++) b[at + size - 1 - i] = (byte)(value >> (8 * i));
        }

        private static byte[] Part(byte[] b, int at)
        {
            var part = new byte[10];
            Array.Copy(b, at, part, 0, 10);
            return part;
        }

        private static bool Same(byte[] a, byte[] b)
        {
            for (int i = 0; i < 10; i++) if (a[i] != b[i]) return false;
            return true;
        }

        // --- the registers (include/gridclock.h) -------------------------------------------------

        private static uint Word(byte[] b, long at)
        {
            uint word = 0;
            for (int i = 0; i < 4 && at + i < b.Length; i++) word |= (uint)b[at + i] << (8 * i);
            return word;
        }

        public uint ReadDoubleWord(long offset)
        {
            if (offset >= 0x100 && offset < 0x180) return queue.Count > 0 ? Word(queue.Peek().Data, offset - 0x100) : 0;
            if (offset >= 0x50 && offset < 0x5C) return Word(own, offset - 0x50);
            if (offset >= 0x60 && offset < 0x6C) return Word(told, offset - 0x60);
            switch (offset)
            {
                case 0x00: IRQ.Set(false); return (uint)queue.Count;
                case 0x04: latched = Now(); return unchecked((uint)latched);
                case 0x08: return unchecked((uint)(latched >> 32));
                case 0x0C: return unchecked((uint)keys["asymmetry"]);
                case 0x10: return queue.Count > 0 ? (uint)queue.Peek().Data.Length : 0;
                case 0x14: return queue.Count > 0 ? unchecked((uint)queue.Peek().Stamp) : 0;
                case 0x18: return queue.Count > 0 ? unchecked((uint)(queue.Peek().Stamp >> 32)) : 0;
                case 0x24: return unchecked((uint)t3);
                case 0x28: return unchecked((uint)(t3 >> 32));
                case 0x40: return (uint)k;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if (offset >= 0x200 && offset < 0x280)
            {
                for (int i = 0; i < 4 && offset - 0x200 + i < outgoing.Length; i++)
                    outgoing[offset - 0x200 + i] = (byte)(value >> (8 * i));
                return;
            }
            if (ended) return;
            switch (offset)
            {
                case 0x1C: if (queue.Count > 0) queue.Dequeue(); break;
                case 0x20:
                    var data = new byte[Math.Min(value, (uint)outgoing.Length)];
                    Array.Copy(outgoing, data, data.Length);
                    Send(data);
                    break;
                case 0x30:
                    long ppb = Math.Max(-MaxPpb, Math.Min(MaxPpb, unchecked((int)value)));
                    if (ppb != adj)
                    {
                        adj = ppb;
                        Event("ADJ " + N(k) + " " + N(adj));
                    }
                    break;
                case 0x34: stepLow = value; break;
                case 0x38:
                    long delta = unchecked((long)((ulong)value << 32 | stepLow));
                    delta = Math.Max(-MaxStep, Math.Min(MaxStep, delta));
                    err += delta;
                    steps++;
                    Event("STEP " + N(k) + " " + N(delta));
                    break;
                case 0x3C:
                    if ((value & 0xFF) != quality)
                    {
                        quality = value & 0xFF;
                        Event("QUAL " + N(k) + " " + N(quality));
                    }
                    break;
            }
        }

        private readonly LimitTimer timer;
        private readonly Dictionary<string, long> keys = new Dictionary<string, long>();
        private readonly List<long> crystal = new List<long>();
        private readonly List<Master> masters = new List<Master>();
        private readonly List<Exchange> exchanges = new List<Exchange>();
        private readonly Dictionary<long, List<Frame>> arrivals = new Dictionary<long, List<Frame>>();
        private readonly Dictionary<long, List<Frame>> deliveries = new Dictionary<long, List<Frame>>();
        private readonly Queue<Frame> queue = new Queue<Frame>();
        private readonly byte[] outgoing = new byte[96];
        private string planPath;
        private byte[] own = new byte[10], told = new byte[10];
        private StreamWriter truth, events;
        private long tickNs, ticks, boot, dMs, dSm;
        private long k, seg, err, frac, osc, adj, steps, quality, t3, lastT4, latched;
        private bool hasLastT4, ended;
        private uint stepLow;
    }
}
