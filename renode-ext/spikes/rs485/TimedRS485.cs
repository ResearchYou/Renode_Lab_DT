// An RS-485 pair with time, direction and contention, and an STM32F4 USART that lives on it.
// Loaded at run time into Renode 1.16.1:  include @TimedRS485.cs   (and OwnClock.cs, needed)
//
//   emulation CreateRS485Bus "pair"                every node brings its own bit time (BRR)
//   UART.TimedSTM32UART in the platform file; its GPIO input 0 is the transceiver's DE pin:
//       gpioPortD: 8 -> usart3@0
//   connector Connect sysbus.usart3 pair
//
// The bus knows, for every node, when DE was high and which character was on TX. The line level at any
// moment follows from that. A receiver looks for a falling edge and samples the middle of every bit, as a
// UART does; so a truncated character, a collision or a wrong bit rate gives the bits it would give.
//
// DE may move at any time, so nothing about a character is certain before its last sample. The bus decides
// at a master synchronisation point after that sample, and delivers `Latency` later than the sample. With
// Latency >= quantum every delivery is on time, and the result does not depend on the quantum.
//
// Two enabled drivers with different levels: electrically undefined. Here the driver enabled first wins.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.UART
{
    public static class RS485Extensions
    {
        public static void CreateRS485Bus(this Emulation emulation, string name)
        {
            emulation.ExternalsManager.AddExternal(new RS485Bus(), name);
        }
    }

    public interface IRS485Node : IPeripheral
    {
        ulong BitTime { get; }          // ns
        int FrameBits { get; }          // data bits on the wire, parity included
        bool Listening { get; }
        RS485Bus Pair { get; set; }
        void Received(uint bits, bool framingError);
    }

    public class RS485Bus : IExternal, IConnectable<IRS485Node>, IDisposable
    {
        public RS485Bus()
        {
            time = EmulationManager.Instance.CurrentEmulation.MasterTimeSource;
            time.SyncHook += OnSync;
        }

        public void Dispose()
        {
            time.SyncHook -= OnSync;
            trace?.Dispose();
        }

        public void AttachTo(IRS485Node node)
        {
            lock(sync)
            {
                stations.Add(new Station { Node = node, Name = EmulationManager.Instance.CurrentEmulation[node.GetMachine()] });
                node.Pair = this;
            }
        }

        public void DetachFrom(IRS485Node node)
        {
            lock(sync)
            {
                stations.RemoveAll(s => s.Node == node);
                node.Pair = null;
            }
        }

        // DE node 0|1 time / TX node start end bits / RX node sample-end bits flags(FE, HIT = drivers fought)
        public void TraceTo(string path)
        {
            trace = new StreamWriter(path) { AutoFlush = true };
        }

        public ulong Latency { get; set; } = 100000;    // ns, not below the quantum
        public ulong LateEvents { get; private set; }
        public ulong Contentions { get; private set; }  // characters received while two drivers fought

        public void DriverEnable(IRS485Node node, bool on, ulong when)
        {
            lock(sync)
            {
                stations.First(s => s.Node == node).Enable.Add(new KeyValuePair<ulong, bool>(when, on));
                log.Add(Tuple.Create(when, $"DE {NameOf(node)} {(on ? 1 : 0)} {when}"));
            }
        }

        public void Transmit(IRS485Node node, ulong start, ulong bitTime, uint bits, int count)
        {
            lock(sync)
            {
                // bits: start bit first, stop bit last
                stations.First(s => s.Node == node).Sent.Add(new Character { Start = start, Bit = bitTime, Bits = bits, Count = count });
                log.Add(Tuple.Create(start, $"TX {NameOf(node)} {start} {start + bitTime * (ulong)count} {bits:X3}"));
            }
        }

        private void OnSync(TimeInterval elapsed)
        {
            lock(sync)
            {
                var now = elapsed.Ticks;
                if(stations.All(s => s.Sent.Count == 0 && s.Enable.Count < 2))
                {
                    stations.ForEach(s => s.Position = now);
                    Flush(now);
                    return;
                }
                var edges = new SortedSet<ulong>(stations.SelectMany(s => s.Enable.Select(e => e.Key)
                    .Concat(s.Sent.SelectMany(c => Enumerable.Range(0, c.Count + 1).Select(i => c.Start + (ulong)i * c.Bit)))));
                foreach(var s in stations)
                {
                    while(Decode(s, edges, now)) { }
                }
                var oldest = stations.Min(s => s.Position);
                foreach(var s in stations)
                {
                    s.Sent.RemoveAll(c => c.Start + (ulong)c.Count * c.Bit < oldest);
                    while(s.Enable.Count > 1 && s.Enable[1].Key < oldest) { s.Enable.RemoveAt(0); }
                }
                Flush(now);
            }
        }

        // One character for one receiver; false when nothing more can be decided at `now`
        private bool Decode(Station r, SortedSet<ulong> edges, ulong now)
        {
            var bit = r.Node.BitTime;
            var n = r.Node.FrameBits;
            foreach(var e in edges.GetViewBetween(r.Position, now))
            {
                if(e == 0 || Level(r, e) || !Level(r, e - 1))
                {
                    continue;
                }
                var last = e + bit * (ulong)(n + 1) + bit / 2;
                if(last >= now)
                {
                    r.Position = e;
                    return false;
                }
                if(Level(r, e + bit / 2))
                {
                    continue;       // a glitch, not a start bit
                }
                uint value = 0;
                var fought = false;
                for(var i = 0; i < n; i++)
                {
                    value |= (Level(r, e + bit * (ulong)(i + 1) + bit / 2, out var f) ? 1u : 0) << i;
                    fought |= f;
                }
                var stop = Level(r, last, out var g);
                fought |= g;
                r.Position = last;
                if(r.Node.Listening)
                {
                    Contentions += fought ? 1u : 0;
                    log.Add(Tuple.Create(last, $"RX {r.Name} {last} {value:X2} {(stop ? "-" : "FE")}{(fought ? " HIT" : "")}"));
                    var due = last + Latency;
                    if(due <= now)
                    {
                        LateEvents++;
                        due = now + 1;
                    }
                    var node = r.Node;
                    node.GetMachine().ScheduleAction(TimeInterval.FromTicks(due - now), _ => node.Received(value, !stop), "RS485");
                }
                return true;
            }
            r.Position = now;
            return false;
        }

        private bool Level(Station r, ulong t)
        {
            return Level(r, t, out var ignored);
        }

        // What receiver r sees at time t. A node that drives does not hear (RE is tied to DE).
        private bool Level(Station r, ulong t, out bool fought)
        {
            fought = false;
            if(r.DrivesSince(t).HasValue)
            {
                return true;
            }
            var level = true;
            ulong? first = null;
            bool any0 = false, any1 = false;
            foreach(var s in stations)
            {
                var since = s.DrivesSince(t);
                if(since == null)
                {
                    continue;
                }
                var l = s.Tx(t);
                any0 |= !l;
                any1 |= l;
                if(first == null || since < first)
                {
                    first = since;
                    level = l;
                }
            }
            fought = any0 && any1;
            return level;
        }

        private void Flush(ulong now)
        {
            if(trace != null)
            {
                foreach(var l in log.OrderBy(x => x.Item1).ThenBy(x => x.Item2, StringComparer.Ordinal))
                {
                    trace.WriteLine(l.Item2);
                }
            }
            log.Clear();
        }

        private string NameOf(IRS485Node node) => stations.First(s => s.Node == node).Name;

        private StreamWriter trace;
        private readonly MasterTimeSource time;
        private readonly object sync = new object();
        private readonly List<Station> stations = new List<Station>();
        private readonly List<Tuple<ulong, string>> log = new List<Tuple<ulong, string>>();

        private class Character
        {
            public ulong Start, Bit;
            public uint Bits;
            public int Count;
        }

        private class Station
        {
            public IRS485Node Node;
            public string Name;
            public ulong Position;
            public readonly List<Character> Sent = new List<Character>();
            public readonly List<KeyValuePair<ulong, bool>> Enable = new List<KeyValuePair<ulong, bool>>();

            public ulong? DrivesSince(ulong t)
            {
                ulong? since = null;
                foreach(var e in Enable)
                {
                    if(e.Key > t) { break; }
                    since = e.Value ? (since ?? e.Key) : (ulong?)null;
                }
                return since;
            }

            public bool Tx(ulong t)
            {
                foreach(var c in Sent)
                {
                    if(t >= c.Start && t < c.Start + (ulong)c.Count * c.Bit)
                    {
                        return (c.Bits >> (int)((t - c.Start) / c.Bit) & 1) != 0;
                    }
                }
                return true;
            }
        }
    }

    // STM32F4 USART (RM0090 chapter 30), asynchronous mode, no DMA, no flow control.
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class TimedSTM32UART : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver, IRS485Node
    {
        public TimedSTM32UART(IMachine machine, uint frequency = 42000000)
        {
            this.machine = machine;
            this.frequency = frequency;
            IRQ = new GPIO();
            Reset();
        }

        public void Reset()
        {
            sr = Tc | Txe; brr = cr1 = cr2 = cr3 = gtpr = rdr = 0;
            holding = null; shifting = false; srRead = false; generation++;
            Update();
        }

        public void OnGPIO(int number, bool value)
        {
            if(value != de)
            {
                de = value;
                Pair?.DriverEnable(this, value, Now());
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: srRead = true; return sr;
            case 0x04:
                sr &= ~Rxne;
                if(srRead) { sr &= ~(Pe | Fe | Nf | Ore | Idle); }
                srRead = false;
                Update();
                return rdr;
            case 0x08: return brr;
            case 0x0C: return cr1;
            case 0x10: return cr2;
            case 0x14: return cr3;
            case 0x18: return gtpr;
            default: this.LogUnhandledRead(offset); return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x00: sr &= value | ~(Tc | Rxne); break;       // rc_w0
            case 0x04:
                if((cr1 & (Ue | Te)) != (Ue | Te)) { return; }
                if(srRead) { sr &= ~Tc; srRead = false; }
                if(holding != null) { Overwritten++; }
                holding = value & 0x1FF;
                sr &= ~Txe;
                if(!shifting) { Shift(Now()); }
                break;
            case 0x08: brr = value; break;
            case 0x0C: cr1 = value; break;
            case 0x10: cr2 = value; break;
            case 0x14: cr3 = value; break;
            case 0x18: gtpr = value; break;
            default: this.LogUnhandledWrite(offset, value); break;
            }
            Update();
        }

        public void Received(uint bits, bool framingError)
        {
            if(!Listening)
            {
                return;
            }
            if((sr & Rxne) != 0)
            {
                sr |= Ore;          // the new character is lost
                Overruns++;
            }
            else
            {
                rdr = bits;
                sr |= Rxne | (framingError ? Fe : 0);
                if((cr1 & Pce) != 0 && Parity(bits, FrameBits) != ((cr1 & Ps) != 0)) { sr |= Pe; }
            }
            Update();
        }

        public ulong BitTime => (ulong)Math.Round(1e9 * Divider / frequency);
        public int FrameBits => (cr1 & M) != 0 ? 9 : 8;
        public bool Listening => (cr1 & (Ue | Re)) == (Ue | Re) && brr != 0;
        public RS485Bus Pair { get; set; }
        public GPIO IRQ { get; }
        public ulong Overruns { get; private set; }
        public ulong Overwritten { get; private set; }
        public long Size => 0x400;

        private void Shift(ulong start)
        {
            var n = FrameBits;
            var data = holding.Value & ((1u << n) - 1);
            if((cr1 & Pce) != 0)
            {
                data &= (1u << (n - 1)) - 1;
                if(Parity(data, n) != ((cr1 & Ps) != 0)) { data |= 1u << (n - 1); }
            }
            holding = null;
            shifting = true;
            sr = (sr | Txe) & ~Tc;
            var stops = (cr2 >> 12 & 3) == 2 ? 2 : 1;
            var count = 1 + n + stops;
            Pair?.Transmit(this, start, BitTime, data << 1 | (stops == 2 ? 3u : 1u) << (n + 1), count);
            var end = start + (ulong)count * BitTime;
            var g = generation;
            machine.ScheduleAction(TimeInterval.FromTicks(end - start), _ =>
            {
                if(g != generation) { return; }
                shifting = false;
                if(holding != null) { Shift(end); } else { sr |= Tc; }
                Update();
            }, "USART character");
        }

        private static bool Parity(uint v, int bits)
        {
            var p = false;
            for(var i = 0; i < bits; i++) { p ^= (v >> i & 1) != 0; }
            return p;
        }

        private void Update()
        {
            IRQ.Set(((cr1 & 0x80) != 0 && (sr & Txe) != 0) || ((cr1 & 0x40) != 0 && (sr & Tc) != 0)
                || ((cr1 & 0x20) != 0 && (sr & (Rxne | Ore)) != 0) || ((cr1 & 0x100) != 0 && (sr & Pe) != 0)
                || ((cr3 & 1) != 0 && (sr & (Fe | Ore | Nf)) != 0 && (cr3 & 0x40) != 0));
        }

        private ulong Now()
        {
            if(machine.SystemBus.TryGetCurrentCPU(out var cpu))
            {
                cpu.SyncTime();
            }
            return machine.ElapsedVirtualTime.TimeElapsed.Ticks;
        }

        private double Divider => (cr1 & 0x8000) == 0 ? brr : (brr & 0xFFF0) / 2.0 + (brr & 7);

        private uint sr, brr, cr1, cr2, cr3, gtpr, rdr;
        private uint? holding;
        private bool shifting, srRead, de;
        private int generation;
        private readonly IMachine machine;
        private readonly uint frequency;

        private const uint Pe = 1, Fe = 2, Nf = 4, Ore = 8, Idle = 16, Rxne = 32, Tc = 64, Txe = 128;
        private const uint Re = 4, Te = 8, Ps = 1 << 9, Pce = 1 << 10, M = 1 << 12, Ue = 1 << 13;
    }
}
