// A CAN bus with time, arbitration and errors, and an STM32 bxCAN controller that lives on it.
// Loaded at run time into Renode 1.16.1:  include @TimedCAN.cs
//
//   emulation CreateTimedCANHub "bus"          instead of   emulation CreateCANHub "bus"
//   emulation CreateMachineWithClock "n0"      instead of   mach create "n0"      (OwnClock.cs, needed)
//   CAN.TimedSTMCAN in the platform file       instead of   CAN.STMCAN
//
// Written from RM0090 chapter 32 (bxCAN), ISO 11898-1 as summarised in public material, and the
// Zephyr driver can_stm32_bxcan.c, which is the oracle of the register side (see README.md).
//
// Why the result does not depend on the quantum: the hub decides a bus start only at a master
// synchronisation point at or after that start, when every machine has reported its requests. The
// earliest effect of a start is the end of the frame (44 bit times or more, 32 for a frame that is
// destroyed early). As long as the quantum is shorter than that, every effect still lies in the future
// and is put into each machine's own clock at its exact time. `LateEvents` counts violations.
using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.IO;
using System.Linq;

using Antmicro.Renode.Core;
using Antmicro.Renode.Core.CAN;
using Antmicro.Renode.Exceptions;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.CAN
{
    public static class TimedCANHubExtensions
    {
        public static void CreateTimedCANHub(this Emulation emulation, string name)
        {
            emulation.ExternalsManager.AddExternal(new TimedCANHub(), name);
        }
    }

    // Last error codes as in CAN_ESR.LEC
    public enum CANError { None = 0, Stuff = 1, Form = 2, Ack = 3, BitRecessive = 4, BitDominant = 5, Crc = 6 }

    public class TxRequest
    {
        public ITimedCANNode Node;
        public int Mailbox;
        public CANMessageFrame Frame;
        public CANBits Bits;
        public ulong Requested;
        public ulong Order;
        public bool InFlight;
        public ulong? Abort;
    }

    public interface ITimedCANNode : ICAN
    {
        ulong BitTime { get; }              // ns
        bool OnBus { get; }                 // normal mode and not bus-off
        ulong OnBusSince { get; }           // ns; start of the time this node may transmit
        bool Silent { get; }
        bool ErrorActive { get; }
        bool FifoPriority { get; }          // mailboxes in order of request instead of identifier
        TimedCANHub Hub { get; set; }

        // all of these are called on the node's machine, at the exact virtual time
        void Received(CANMessageFrame frame, ulong startOfFrame);
        void ReceiveFailed(CANError error);
        void TransmitDone(TxRequest request);
        void TransmitFailed(TxRequest request, CANError error, bool countError);
        void ArbitrationLost(TxRequest request);
        void Aborted(TxRequest request);
    }

    // The bits of a classical frame on the wire
    public class CANBits
    {
        public CANBits(CANMessageFrame f)
        {
            var raw = new List<bool> { false };
            var baseId = f.StandardIdPart;
            Put(raw, baseId, 11);
            if(f.ExtendedFormat)
            {
                raw.Add(true); raw.Add(true);
                Put(raw, f.ExtendedIdPart, 18);
                raw.Add(f.RemoteFrame); raw.Add(false); raw.Add(false);
            }
            else
            {
                raw.Add(f.RemoteFrame); raw.Add(false); raw.Add(false);
            }
            Put(raw, (uint)f.Data.Length, 4);
            if(!f.RemoteFrame)
            {
                foreach(var b in f.Data)
                {
                    Put(raw, b, 8);
                }
            }
            var crc = 0u;
            foreach(var bit in raw)
            {
                var next = bit ^ ((crc & 0x4000) != 0);
                crc = (crc << 1) & 0x7FFF;
                if(next)
                {
                    crc ^= 0x4599;
                }
            }
            Put(raw, crc, 15);
            Crc = crc;

            Stuffed = new List<bool>();
            var run = 0;
            var last = true;
            foreach(var bit in raw)
            {
                Append(bit, ref run, ref last);
                if(run == 5)
                {
                    Append(!last, ref run, ref last);
                }
            }
            // arbitration field as one number: the smaller one wins
            Key = f.ExtendedFormat
                ? (baseId << 21) | (3u << 19) | (f.ExtendedIdPart << 1) | (f.RemoteFrame ? 1u : 0)
                : (baseId << 21) | ((f.RemoteFrame ? 1u : 0) << 20);
        }

        public int Length => Stuffed.Count + 10;    // CRC delimiter, ACK slot, ACK delimiter, 7 EOF
        public int AckSlot => Stuffed.Count + 1;

        public readonly List<bool> Stuffed;
        public readonly uint Key;
        public readonly uint Crc;

        private void Append(bool bit, ref int run, ref bool last)
        {
            run = (Stuffed.Count > 0 && bit == last) ? run + 1 : 1;
            last = bit;
            Stuffed.Add(bit);
        }

        private static void Put(List<bool> to, uint value, int bits)
        {
            for(var i = bits - 1; i >= 0; i--)
            {
                to.Add(((value >> i) & 1) != 0);
            }
        }
    }

    public class TimedCANHub : IExternal, IConnectable<ITimedCANNode>, IDisposable
    {
        public TimedCANHub()
        {
            time = EmulationManager.Instance.CurrentEmulation.MasterTimeSource;
            time.SyncHook += OnSync;
        }

        public void Dispose()
        {
            time.SyncHook -= OnSync;
            trace?.Dispose();
        }

        public void AttachTo(ITimedCANNode node)
        {
            lock(sync)
            {
                if(nodes.Contains(node))
                {
                    throw new RecoverableException("This CAN controller is already on the bus.");
                }
                nodes.Add(node);
                node.Hub = this;
            }
        }

        public void DetachFrom(ITimedCANNode node)
        {
            lock(sync)
            {
                nodes.Remove(node);
                node.Hub = null;
                pending.RemoveAll(p => p.Node == node);
            }
        }

        // One line per bus event: start_ns end_ns bits result sender(s) id flags dlc losers
        public void TraceTo(string path)
        {
            trace = new StreamWriter(path) { AutoFlush = true };
        }

        // Destroy the next `count` frames with this identifier (any with 0xFFFFFFFF) at the given bit
        public void InjectError(uint id, int count, int atBit = 30)
        {
            lock(sync)
            {
                faults.Add(new Fault { Id = id, Left = count, Bit = atBit });
            }
        }

        public void Request(TxRequest r)
        {
            lock(sync)
            {
                r.Order = ++order;
                pending.Add(r);
            }
        }

        public double BitErrorRate { get; set; }
        public ulong Frames { get; private set; }
        public ulong ErrorFrames { get; private set; }
        public ulong BusyTime { get; private set; }     // ns
        public ulong LateEvents { get; private set; }
        public ulong WorstDeliveryError { get; private set; }   // ns between the due time and the machine's clock

        private void OnSync(TimeInterval elapsed)
        {
            lock(sync)
            {
                now = elapsed.Ticks;
                while(TryStart()) { }
                foreach(var p in pending.Where(x => x.Abort.HasValue && !x.InFlight).ToList())
                {
                    pending.Remove(p);
                    At(p.Node, now, () => p.Node.Aborted(p));
                }
            }
        }

        private ulong Eligible(TxRequest p)
        {
            suspended.TryGetValue(p.Node, out var until);
            return Math.Max(Math.Max(p.Requested, p.Node.OnBusSince), until);
        }

        private bool TryStart()
        {
            var ready = pending.Where(p => !p.InFlight && p.Node.OnBus && !p.Node.Silent).ToList();
            if(ready.Count == 0)
            {
                return false;
            }
            var start = Math.Max(busFree, ready.Min(p => Eligible(p)));
            if(start > now)
            {
                return false;
            }
            var contenders = ready.Where(p => Eligible(p) <= start && !(p.Abort <= start))
                .GroupBy(p => p.Node)
                .Select(g => g.Key.FifoPriority ? g.OrderBy(p => p.Order).First()
                                                : g.OrderBy(p => p.Bits.Key).ThenBy(p => p.Mailbox).First())
                .ToList();
            if(contenders.Count == 0)
            {
                // only aborted requests were ready
                foreach(var p in ready.Where(p => p.Abort <= start))
                {
                    pending.Remove(p);
                    At(p.Node, now, () => p.Node.Aborted(p));
                }
                return true;
            }

            var key = contenders.Min(p => p.Bits.Key);
            var senders = contenders.Where(p => p.Bits.Key == key).ToList();
            var losers = contenders.Where(p => p.Bits.Key != key).ToList();
            var bit = senders[0].Node.BitTime;
            var id = senders[0].Frame;
            var result = "ok";
            var bitsOnBus = 0;
            var error = CANError.None;
            var destroyed = false;
            var beaten = new List<TxRequest>();       // error-passive senders that met a dominant bit

            // Two senders with one identifier: the first bit in which they differ
            while(senders.Count > 1)
            {
                var diff = FirstDifference(senders);
                if(diff < 0)
                {
                    break;
                }
                var wrong = senders.Where(p => p.Bits.Stuffed[diff]).ToList();
                if(wrong.Any(p => p.Node.ErrorActive))
                {
                    destroyed = true;
                    error = CANError.BitRecessive;
                    bitsOnBus = diff + 1 + ErrorFrameBits;
                    result = "bit-error";
                    break;
                }
                beaten.AddRange(wrong);
                senders.RemoveAll(p => wrong.Contains(p));
            }

            var talking = senders.Concat(beaten).Select(p => p.Node).ToList();
            var others = nodes.Where(n => n.OnBus && n.OnBusSince <= start && !talking.Contains(n)).ToList();
            var foreign = others.Where(n => Differs(n.BitTime, bit)).ToList();
            var length = senders[0].Bits.Length;

            if(!destroyed && foreign.Any(n => n.ErrorActive && !n.Silent))
            {
                // a node with another bit rate sees no valid bit stream and raises an error flag
                destroyed = true;
                error = CANError.BitRecessive;
                bitsOnBus = 12 + ErrorFrameBits;
                result = "bit-rate";
            }
            if(!destroyed)
            {
                var fault = faults.FirstOrDefault(f => f.Left > 0 && (f.Id == uint.MaxValue || f.Id == id.Id));
                var at = fault?.Bit ?? -1;
                if(fault != null)
                {
                    fault.Left--;
                }
                else if(BitErrorRate > 0)
                {
                    var rng = EmulationManager.Instance.CurrentEmulation.RandomGenerator;
                    if(rng.NextDouble() < 1 - Math.Pow(1 - BitErrorRate, length))
                    {
                        at = rng.Next(length);
                    }
                }
                if(at >= 0)
                {
                    destroyed = true;
                    error = CANError.BitRecessive;
                    bitsOnBus = Math.Min(Math.Max(at, 12), length - 1) + 1 + ErrorFrameBits;
                    result = "injected";
                }
            }
            var matching = others.Except(foreign).ToList();
            if(!destroyed && !matching.Any(n => !n.Silent))
            {
                destroyed = true;
                error = CANError.Ack;
                bitsOnBus = senders[0].Bits.AckSlot + 1 + ErrorFrameBits;
                result = "no-ack";
            }

            if(!destroyed)
            {
                bitsOnBus = length;
            }
            var end = start + (ulong)bitsOnBus * bit;
            if(end < now)
            {
                LateEvents++;
            }
            busFree = end + 3 * bit;
            BusyTime += end - start;
            if(destroyed) { ErrorFrames++; } else { Frames++; }

            trace?.WriteLine("{0} {1} {2} {3} {4} 0x{5:X} {6}{7} {8} {9}", start, end, bitsOnBus, result,
                string.Join("+", senders.Concat(beaten).Select(p => NameOf(p.Node)).OrderBy(x => x)), id.Id,
                id.ExtendedFormat ? "x" : "s", id.RemoteFrame ? "r" : "d", id.Data.Length,
                losers.Count == 0 ? "-" : string.Join("+", losers.Select(p => NameOf(p.Node) + ":" + p.Frame.Id.ToString("X")).OrderBy(x => x)));

            foreach(var p in losers)
            {
                p.InFlight = false;
                At(p.Node, start + 33 * bit < end ? start + 33 * bit : end, () => p.Node.ArbitrationLost(p));
            }
            foreach(var p in beaten)
            {
                p.InFlight = true;
                At(p.Node, end, () => Failed(p, CANError.BitRecessive, true, end, bit));
            }
            foreach(var p in senders)
            {
                p.InFlight = true;
                if(destroyed)
                {
                    // ISO 11898-1 exception: an error-passive sender that gets no ACK does not count
                    var count = !(error == CANError.Ack && !p.Node.ErrorActive);
                    At(p.Node, end, () => Failed(p, error, count, end, bit));
                }
                else
                {
                    At(p.Node, end, () =>
                    {
                        lock(sync) { pending.Remove(p); Suspend(p.Node, end, bit); }
                        p.Node.TransmitDone(p);
                    });
                }
            }
            foreach(var n in foreign)
            {
                At(n, end, () => n.ReceiveFailed(CANError.Stuff));
            }
            foreach(var n in matching)
            {
                if(destroyed)
                {
                    if(error != CANError.Ack)
                    {
                        At(n, end, () => n.ReceiveFailed(CANError.Stuff));
                    }
                }
                else
                {
                    var copy = id;
                    At(n, end - bit, () => n.Received(copy, start));    // valid at the last but one EOF bit
                }
            }
            return true;
        }

        private void Failed(TxRequest p, CANError error, bool count, ulong end, ulong bit)
        {
            p.Node.TransmitFailed(p, error, count);
            lock(sync)
            {
                p.InFlight = false;
                Suspend(p.Node, end, bit);
            }
        }

        // An error-passive node waits 8 more bits after it was a sender
        private void Suspend(ITimedCANNode node, ulong end, ulong bit)
        {
            suspended[node] = node.ErrorActive ? 0 : end + 11 * bit;
        }

        public void Withdraw(TxRequest p)
        {
            lock(sync)
            {
                pending.Remove(p);
            }
        }

        private void At(ITimedCANNode node, ulong when, Action what)
        {
            var delay = when > now ? when - now : 1;
            var due = Math.Max(when, now + 1);
            var machine = node.GetMachine();
            machine.ScheduleAction(TimeInterval.FromTicks(delay), _ =>
            {
                var error = Math.Abs((long)machine.ElapsedVirtualTime.TimeElapsed.Ticks - (long)due);
                WorstDeliveryError = Math.Max(WorstDeliveryError, (ulong)error);
                if(error != 0)
                {
                    trace?.WriteLine("LATE {0} due {1} at {2} scheduled {3}", NameOf(node), due, machine.ElapsedVirtualTime.TimeElapsed.Ticks, due - delay);
                }
                what();
            }, "TimedCAN");
        }

        private static int FirstDifference(List<TxRequest> list)
        {
            var shortest = list.Min(p => p.Bits.Stuffed.Count);
            for(var i = 0; i < shortest; i++)
            {
                if(list.Any(p => p.Bits.Stuffed[i] != list[0].Bits.Stuffed[i]))
                {
                    return i;
                }
            }
            return -1;
        }

        private static bool Differs(ulong a, ulong b)
        {
            return Math.Abs((double)a - b) > 0.02 * b;
        }

        private static string NameOf(ITimedCANNode node)
        {
            return EmulationManager.Instance.CurrentEmulation[node.GetMachine()];
        }

        private const int ErrorFrameBits = 6 + 6 + 8;   // flag, echo flag, delimiter

        private ulong now;
        private ulong busFree;
        private ulong order;
        private StreamWriter trace;
        private readonly MasterTimeSource time;
        private readonly object sync = new object();
        private readonly List<ITimedCANNode> nodes = new List<ITimedCANNode>();
        private readonly List<TxRequest> pending = new List<TxRequest>();
        private readonly List<Fault> faults = new List<Fault>();
        private readonly Dictionary<ITimedCANNode, ulong> suspended = new Dictionary<ITimedCANNode, ulong>();

        private class Fault
        {
            public uint Id;
            public int Left;
            public int Bit;
        }
    }

    // STM32 bxCAN. Interrupt lines: 0 TX, 1 RX0, 2 RX1, 3 SCE (as CAN.STMCAN).
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public class TimedSTMCAN : IDoubleWordPeripheral, IKnownSize, ITimedCANNode, INumberedGPIOOutput
    {
        public TimedSTMCAN(IMachine machine, TimedSTMCAN master = null, uint frequency = 42000000)
        {
            this.machine = machine;
            this.master = master;
            this.frequency = frequency;
            Connections = new ReadOnlyDictionary<int, IGPIO>(
                Enumerable.Range(0, 4).ToDictionary(i => i, i => (IGPIO)new GPIO()));
            Reset();
        }

        public void Reset()
        {
            mcr = 0x00010002; ier = 0; btr = 0x01230000; ttsr = TmeAll; lec = 0; tec = 0; rec = 0;
            busOff = false; erri = false; localBusy = false; generation++;
            for(var i = 0; i < 3; i++)
            {
                if(active[i] != null)
                {
                    Hub?.Withdraw(active[i]);
                }
                active[i] = null;
                ti[i] = tdt[i] = tdl[i] = tdh[i] = 0;
            }
            foreach(var f in fifo)
            {
                f.Queue.Clear();
                f.Overrun = f.Full = false;
            }
            if(master == null)
            {
                fmr = 0x2A1C0E01; fm1r = fs1r = ffa1r = fa1r = 0;
                Array.Clear(bank, 0, bank.Length);
            }
            OnBusSince = ulong.MaxValue;
            UpdateInterrupts();
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset >= 0x180 && offset < 0x1B0)
            {
                var m = (int)(offset - 0x180) / 16;
                switch(offset & 0xF)
                {
                case 0: return ti[m] | (active[m] != null ? 1u : 0);
                case 4: return tdt[m];
                case 8: return tdl[m];
                default: return tdh[m];
                }
            }
            if(offset >= 0x1B0 && offset < 0x1D0)
            {
                var f = fifo[(int)(offset - 0x1B0) / 16];
                if(f.Queue.Count == 0)
                {
                    return 0;
                }
                var e = f.Queue.Peek();
                switch(offset & 0xF)
                {
                case 0: return e.Rir;
                case 4: return e.Rdtr;
                case 8: return e.Low;
                default: return e.High;
                }
            }
            if(offset >= 0x240 && offset < 0x320)
            {
                return Filters.bank[(int)(offset - 0x240) / 4];
            }
            switch(offset)
            {
            case 0x00: return mcr;
            case 0x04: return (InInit ? 1u : 0) | (Asleep ? 2u : 0) | (erri ? 4u : 0) | 0xC00;
            case 0x08: return ttsr | NextMailbox() << 24;
            case 0x0C: return FifoStatus(0);
            case 0x10: return FifoStatus(1);
            case 0x14: return ier;
            case 0x18: return Flags() | (uint)lec << 4 | (uint)Math.Min(tec, 255) << 16 | (uint)Math.Min(rec, 255) << 24;
            case 0x1C: return btr;
            case 0x200: return Filters.fmr;
            case 0x204: return Filters.fm1r;
            case 0x20C: return Filters.fs1r;
            case 0x214: return Filters.ffa1r;
            case 0x21C: return Filters.fa1r;
            default:
                this.LogUnhandledRead(offset);
                return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x180 && offset < 0x1B0)
            {
                WriteMailbox((int)(offset - 0x180) / 16, (int)(offset & 0xF), value);
                return;
            }
            if(offset >= 0x240 && offset < 0x320)
            {
                var index = (int)(offset - 0x240) / 4;
                if((Filters.fmr & 1) != 0 || (Filters.fa1r >> (index / 2) & 1) == 0)
                {
                    Filters.bank[index] = value;
                }
                return;
            }
            var filterInit = (Filters.fmr & 1) != 0;
            switch(offset)
            {
            case 0x00:
                WriteControl(value);
                break;
            case 0x04:
                if((value & 4) != 0)
                {
                    erri = false;
                }
                break;
            case 0x08:
                for(var m = 0; m < 3; m++)
                {
                    var bits = value >> (8 * m);
                    if((bits & 1) != 0)
                    {
                        ttsr &= ~(0xFu << (8 * m));
                    }
                    ttsr &= ~((bits & 0xE) << (8 * m));
                    if((bits & 0x80) != 0 && active[m] != null && !active[m].Abort.HasValue)
                    {
                        active[m].Abort = Now();
                        if(Hub == null || Loopback)
                        {
                            Aborted(active[m]);
                        }
                    }
                }
                break;
            case 0x0C:
            case 0x10:
                var f = fifo[offset == 0x0C ? 0 : 1];
                if((value & 0x08) != 0) { f.Full = false; }
                if((value & 0x10) != 0) { f.Overrun = false; }
                if((value & 0x20) != 0 && f.Queue.Count > 0) { f.Queue.Dequeue(); }
                break;
            case 0x14:
                ier = value;
                break;
            case 0x18:
                lec = (CANError)((value >> 4) & 7);
                break;
            case 0x1C:
                if(InInit)
                {
                    btr = value;
                }
                break;
            case 0x200: Filters.fmr = value; break;
            case 0x204: if(filterInit) { Filters.fm1r = value; } break;
            case 0x20C: if(filterInit) { Filters.fs1r = value; } break;
            case 0x214: if(filterInit) { Filters.ffa1r = value; } break;
            case 0x21C: Filters.fa1r = value; break;
            default:
                this.LogUnhandledWrite(offset, value);
                break;
            }
            UpdateInterrupts();
        }

        // ---- what the bus tells the controller

        public void Received(CANMessageFrame frame, ulong startOfFrame)
        {
            if(!OnBus)
            {
                return;
            }
            rec = rec > 127 ? 120 : Math.Max(rec - 1, 0);
            if(!Loopback)
            {
                Store(frame, startOfFrame);
            }
            UpdateInterrupts();
        }

        public void ReceiveFailed(CANError error)
        {
            if(!OnBus)
            {
                return;
            }
            Count(() => rec = Math.Min(rec + 1, 255), error);
        }

        public void TransmitDone(TxRequest r)
        {
            tec = Math.Max(tec - 1, 0);
            Complete(r, Txok);
        }

        public void TransmitFailed(TxRequest r, CANError error, bool countError)
        {
            if(countError)
            {
                Count(() => tec += 8, error);
            }
            else
            {
                Count(() => { }, error);
            }
            if(active[r.Mailbox] == r && (OneShot || r.Abort.HasValue))
            {
                Hub?.Withdraw(r);
                Complete(r, r.Abort.HasValue ? 0 : Terr);
            }
        }

        public void ArbitrationLost(TxRequest r)
        {
            if(active[r.Mailbox] == r)
            {
                if(OneShot)
                {
                    Hub?.Withdraw(r);
                    Complete(r, Alst);
                }
                else
                {
                    ttsr |= Alst << (8 * r.Mailbox);
                }
            }
        }

        public void Aborted(TxRequest r)
        {
            Complete(r, 0);
        }

        public ulong BitTime
        {
            get
            {
                var quanta = 3 + ((btr >> 16) & 0xF) + ((btr >> 20) & 7);
                return (ulong)Math.Round(1e9 * ((btr & 0x3FF) + 1) * quanta / frequency);
            }
        }

        public void OnFrameReceived(CANMessageFrame message)
        {
            throw new RecoverableException("TimedSTMCAN works on a TimedCANHub only.");
        }

        public bool OnBus => !InInit && !Asleep && !busOff;
        public ulong OnBusSince { get; private set; }
        public bool Silent => (btr & 1u << 31) != 0;
        public bool Loopback => (btr & 1u << 30) != 0;
        public bool ErrorActive => tec <= 127 && rec <= 127;
        public bool FifoPriority => (mcr & 4) != 0;
        public TimedCANHub Hub { get; set; }
        public int Tec => tec;
        public int Rec => rec;
        public long Size => 0x400;
        public IReadOnlyDictionary<int, IGPIO> Connections { get; }

#pragma warning disable 67
        public event Action<CANMessageFrame> FrameSent;
#pragma warning restore 67

        private void WriteControl(uint value)
        {
            if((value & 0x8000) != 0)
            {
                Reset();
                return;
            }
            var wasInit = InInit;
            mcr = value & 0x100FF;
            if(wasInit && !InInit)
            {
                OnBusSince = Now() + 11 * BitTime;
                if(busOff)
                {
                    Recover();
                }
            }
        }

        private void WriteMailbox(int m, int register, uint value)
        {
            if(active[m] != null)
            {
                return;     // write-protected while the mailbox is not empty
            }
            switch(register)
            {
            case 4: tdt[m] = value; return;
            case 8: tdl[m] = value; return;
            case 12: tdh[m] = value; return;
            }
            ti[m] = value & ~1u;
            if((value & 1) == 0)
            {
                return;
            }
            var dlc = Math.Min(tdt[m] & 0xF, 8);
            var rtr = (value & 2) != 0;
            var ide = (value & 4) != 0;
            var data = new byte[dlc];
            for(var i = 0; i < dlc; i++)
            {
                data[i] = (byte)((i < 4 ? tdl[m] : tdh[m]) >> (8 * (i & 3)));
            }
            var frame = new CANMessageFrame(ide ? value >> 3 : value >> 21, data, ide, rtr);
            var r = new TxRequest { Node = this, Mailbox = m, Frame = frame, Bits = new CANBits(frame), Requested = Now() };
            active[m] = r;
            ttsr &= ~((Tme0 << m) | (0xFu << (8 * m)));
            if(Loopback)
            {
                StartLocal();
            }
            else
            {
                Hub?.Request(r);
            }
            UpdateInterrupts();
        }

        // Loopback mode: the frame takes its time but no other node is needed
        private void StartLocal()
        {
            var next = active.Where(r => r != null)
                .OrderBy(r => FifoPriority ? r.Order : r.Bits.Key).ThenBy(r => r.Mailbox).FirstOrDefault();
            if(localBusy || next == null)
            {
                return;
            }
            localBusy = true;
            var g = generation;
            var start = Now();
            machine.ScheduleAction(TimeInterval.FromTicks((ulong)next.Bits.Length * BitTime), _ =>
            {
                if(g != generation)
                {
                    return;
                }
                localBusy = false;
                if(active[next.Mailbox] == next && OnBus)
                {
                    Store(next.Frame, start);
                    Complete(next, Txok);
                }
                StartLocal();
            }, "bxCAN loopback");
        }

        private void Complete(TxRequest r, uint status)
        {
            if(active[r.Mailbox] != r)
            {
                return;
            }
            active[r.Mailbox] = null;
            ttsr |= (Tme0 << r.Mailbox) | ((Rqcp | status) << (8 * r.Mailbox));
            UpdateInterrupts();
        }

        private void Count(Action change, CANError error)
        {
            var before = Flags();
            change();
            lec = error;
            if(tec > 255 && !busOff)
            {
                busOff = true;
                if((mcr & 0x40) != 0)       // ABOM
                {
                    Recover();
                }
            }
            var raised = Flags() & ~before;
            if((raised & (ier >> 8) & 7) != 0 || (ier & 1u << 11) != 0)
            {
                erri = true;
            }
            UpdateInterrupts();
        }

        // 128 times 11 recessive bits; an idle bus is assumed
        private void Recover()
        {
            var g = ++generation;
            machine.ScheduleAction(TimeInterval.FromTicks(128 * 11 * BitTime), _ =>
            {
                if(g == generation)
                {
                    busOff = false;
                    tec = rec = 0;
                    OnBusSince = Now();
                }
            }, "bxCAN bus-off recovery");
        }

        private void Store(CANMessageFrame frame, ulong startOfFrame)
        {
            var rir = (frame.ExtendedFormat ? frame.Id << 3 | 4 : frame.Id << 21) | (frame.RemoteFrame ? 2u : 0);
            for(var i = 0; i < 2; i++)
            {
                var match = Match(rir, i);
                if(match < 0)
                {
                    continue;
                }
                var e = new Entry { Rir = rir };
                e.Rdtr = (uint)frame.Data.Length | (uint)(match & 0xFF) << 8 | (uint)(startOfFrame / BitTime & 0xFFFF) << 16;
                for(var k = 0; k < frame.Data.Length; k++)
                {
                    if(k < 4) { e.Low |= (uint)frame.Data[k] << (8 * k); } else { e.High |= (uint)frame.Data[k] << (8 * (k - 4)); }
                }
                var f = fifo[i];
                if(f.Queue.Count == 3)
                {
                    f.Overrun = true;
                    Overruns++;
                    if((mcr & 8) == 0)      // not locked: the last message is overwritten
                    {
                        var keep = f.Queue.Take(2).ToList();
                        f.Queue.Clear();
                        keep.ForEach(f.Queue.Enqueue);
                        f.Queue.Enqueue(e);
                    }
                }
                else
                {
                    f.Queue.Enqueue(e);
                    f.Full = f.Queue.Count == 3;
                }
                break;
            }
        }

        public ulong Overruns { get; private set; }

        // The filter match index of the best matching filter, or -1
        private int Match(uint rir, int fifoIndex)
        {
            var f = Filters;
            var split = (int)(f.fmr >> 8 & 0x3F);
            int from = master == null ? 0 : split, to = master == null ? Math.Min(split, 28) : 28;
            var half = rir >> 21 << 5 | (rir & 2) << 3 | (rir & 4) << 1 | (((rir & 4) != 0) ? rir >> 18 & 7 : 0);
            int number = 0, best = -1, bestRank = int.MaxValue;
            for(var b = from; b < to; b++)
            {
                bool wide = (f.fs1r >> b & 1) != 0, list = (f.fm1r >> b & 1) != 0;
                if((f.ffa1r >> b & 1) != fifoIndex)
                {
                    continue;
                }
                uint r1 = f.bank[2 * b], r2 = f.bank[2 * b + 1];
                var hits = wide
                    ? (list ? new[] { r1 >> 1 == rir >> 1, r2 >> 1 == rir >> 1 } : new[] { ((r1 ^ rir) & r2 & ~1u) == 0 })
                    : (list ? new[] { (r1 & 0xFFFF) == half, r1 >> 16 == half, (r2 & 0xFFFF) == half, r2 >> 16 == half }
                            : new[] { ((r1 ^ half) & r1 >> 16 & 0xFFFF) == 0, ((r2 ^ half) & r2 >> 16 & 0xFFFF) == 0 });
                for(var k = 0; k < hits.Length; k++, number++)
                {
                    var rank = (wide ? 0 : 2) + (list ? 0 : 1);
                    if(hits[k] && (f.fa1r >> b & 1) != 0 && rank < bestRank)
                    {
                        best = number;
                        bestRank = rank;
                    }
                }
            }
            return best;
        }

        private uint FifoStatus(int i)
        {
            return (uint)fifo[i].Queue.Count | (fifo[i].Full ? 8u : 0) | (fifo[i].Overrun ? 16u : 0);
        }

        private uint NextMailbox()
        {
            return (uint)Math.Max(Array.FindIndex(active, r => r == null), 0);
        }

        private uint Flags()
        {
            return (tec >= 96 || rec >= 96 ? 1u : 0) | (ErrorActive ? 0 : 2u) | (busOff ? 4u : 0);
        }

        private void UpdateInterrupts()
        {
            Connections[0].Set((ier & 1) != 0 && (ttsr & 0x010101) != 0);
            for(var i = 0; i < 2; i++)
            {
                var e = ier >> (1 + 3 * i);
                Connections[1 + i].Set(((e & 1) != 0 && fifo[i].Queue.Count > 0) || ((e & 2) != 0 && fifo[i].Full)
                    || ((e & 4) != 0 && fifo[i].Overrun));
            }
            Connections[3].Set((ier & 1 << 15) != 0 && erri);
        }

        private ulong Now()
        {
            if(machine.SystemBus.TryGetCurrentCPU(out var cpu))
            {
                cpu.SyncTime();
            }
            return machine.ElapsedVirtualTime.TimeElapsed.Ticks;
        }

        private bool InInit => (mcr & 1) != 0;                  // INRQ also wakes a sleeping controller
        private bool Asleep => (mcr & 3) == 2;
        private bool OneShot => (mcr & 0x10) != 0;
        private TimedSTMCAN Filters => master ?? this;

        private uint mcr, ier, btr, ttsr, fmr, fm1r, fs1r, ffa1r, fa1r;
        private int tec, rec;
        private CANError lec;
        private bool busOff, erri, localBusy;
        private int generation;
        private readonly uint[] ti = new uint[3], tdt = new uint[3], tdl = new uint[3], tdh = new uint[3];
        private readonly uint[] bank = new uint[56];
        private readonly TxRequest[] active = new TxRequest[3];
        private readonly Fifo[] fifo = { new Fifo(), new Fifo() };
        private readonly IMachine machine;
        private readonly TimedSTMCAN master;
        private readonly uint frequency;

        private const uint Rqcp = 1, Txok = 2, Alst = 4, Terr = 8, Tme0 = 1u << 26, TmeAll = 7u << 26;

        private class Entry { public uint Rir, Rdtr, Low, High; }

        private class Fifo
        {
            public readonly Queue<Entry> Queue = new Queue<Entry>();
            public bool Full, Overrun;
        }
    }
}
