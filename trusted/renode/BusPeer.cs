// TurnKeeper: every other station of the token-passing bus, on the one UART of the firmware.
// The host model's `Sim` (factory/plans/turnkeeper/bus.py) is the reference of this behaviour;
// SPEC section 2 names the simplifications. Nothing here draws: the plan is written by
// trusted/tools/gen_plan.py from the seed.
//
//   machine LoadPlatformDescriptionFromString "bus: Miscellaneous.BusPeer @ sysbus 0x50000000"
//   sysbus.bus LogPath "/path/bus.log"
//   sysbus.bus Plan "/path/plan.txt"
//   ... emulation RunFor ...
//   sysbus.bus Finish
//
// Log, one record a line, "<t_us> ..." in virtual time: TX <station> <hex> (a model byte, at the
// end of its time), RX <hex> [busy] (a firmware byte, when the UART hands it over; busy: inside a
// model frame), EV <name> ... (planned event), READ <point> <value>, STAMP (every 100 ms), END
// (at the plan's end, after which nothing more happens), and after each STAMP
// LOAD <instructions the processor has executed> <its PerformanceInMips>: the processor sleeps in
// no instructions, so their share of MIPS * virtual time is how busy the firmware keeps it. A reset
// sets the processor's own count to zero: a stamp interval with a reset in it is added as busy from
// end to end. A measurement plan (`measure 1`) also has MARK <value> instr=<n>.
//
// Registers (byte offsets):
//   0x000 R  own address          0x004 R  successor at the start
//   0x008 R  take the next report: bit 31 valid, bits 15..8 length, 7..0 destination; the data
//            is then in 0x00C (bytes 0..3) and 0x010 (bytes 4..7), little end first. 0: nothing due
//   0x014 W  MARK, only in a measurement plan
//   0x400 + 4 * point   W  start a read of the point; R  bit 31 ready, bits 15..0 value
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Peripherals.UART;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class BusPeer : IDoubleWordPeripheral, IKnownSize
    {
        private const long ByteUs = 260, NoTokenUs = 500000, SlotUs = 10000, UsageUs = 25000;
        private const long ReplyUs = 250000, SlowReadUs = 300000, StampUs = 100000, FrameGapUs = 50000;
        private const int MaxMaster = 15;
        private const int Token = 0, Pfm = 1, PfmReply = 2, Der = 5, Data = 6, Postponed = 7;

        private class Planned
        {
            public long T;
            public string Kind, What = "";
            public int Point, Seq, Cut, Who, Chain = -1, Dst;
            public long Gap;
            public byte[] Bytes;
        }

        public BusPeer(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "bus", 1000,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
        }

        public long Size => 0x800;
        public string LogPath { get; set; }

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    log = new StreamWriter(LogPath, false, new UTF8Encoding(false));
                    Attach();
                    Load(value);
                    Start();
                }
                catch(Exception e)
                {
                    Console.WriteLine("BUS PLAN ERROR " + e);
                    Environment.Exit(4);
                }
                Console.WriteLine("BUS_PEER_READY");
                Arm();
            }
        }

        // The stations and their bus live on when the node's processor is reset.
        public void Reset() { resets++; }

        public uint ReadDoubleWord(long offset)
        {
            Sync();
            if(offset >= 0x400)
            {
                var point = (int)((offset - 0x400) / 4);
                Queue<long> due;
                if(!pointDue.TryGetValue(point, out due) || due.Count == 0 || Now() < due.Peek()) return 0;
                due.Dequeue();
                reads++;
                var value = (uint)((point * 977 + reads * 7919 + seed * 131) & 0x7FFF);
                Write(Now() + " READ " + point + " " + value);
                return 0x80000000u | value;
            }
            switch(offset)
            {
            case 0x000: return (uint)ts;
            case 0x004: return (uint)ns;
            case 0x008: return TakeReport();
            case 0x00C: return Latched(0);
            case 0x010: return Latched(4);
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Sync();
            if(offset >= 0x400)
            {
                var point = (int)((offset - 0x400) / 4);
                Queue<long> due;
                if(!pointDue.TryGetValue(point, out due)) pointDue[point] = due = new Queue<long>();
                due.Enqueue(Now() + (point >= 0x80 ? SlowReadUs : 0));
            }
            else if(offset == 0x014 && measure)
            {
                Write(Now() + " MARK " + value + " instr=" + Count());
            }
        }

        public void Finish()
        {
            if(log != null)
            {
                log.Close();
                log = null;
            }
            Console.WriteLine(ended ? "BUS_PEER_FINISHED" : "BUS_PEER_NOT_ENDED");
        }

        // ---- the plan

        private void Attach()
        {
            cpu = machine.SystemBus.GetCPUs().First();
            syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            instructions = cpu.GetType().GetProperty("ExecutedInstructions");
            var rate = cpu.GetType().GetProperty("PerformanceInMips");
            if(instructions == null || rate == null) throw new InvalidDataException("the processor model counts no instructions");
            mips = Convert.ToUInt64(rate.GetValue(cpu, null), CultureInfo.InvariantCulture);
            resetsSeen = resets;
            IUART found;
            if(!machine.TryGetByName("sysbus.usart2", out found)) throw new InvalidDataException("no sysbus.usart2");
            uart = found;
            uart.CharReceived += OnFirmwareByte;
        }

        private void Load(string path)
        {
            var lines = File.ReadAllLines(path);
            if(lines.Length == 0 || lines[0] != "TKPLAN 1") throw new InvalidDataException("not a TurnKeeper plan");
            foreach(var line in lines.Skip(1))
            {
                var w = line.Split(' ');
                switch(w[0])
                {
                case "": case "level": break;
                case "seed": seed = N(w[1]); break;
                case "ts": ts = (int)N(w[1]); break;
                case "ns": ns = (int)N(w[1]); break;
                case "end": end = N(w[1]); break;
                case "measure": measure = N(w[1]) != 0; break;
                case "masters": foreach(var m in w.Skip(1)) masters.Add((int)N(m)); break;
                case "think": think[(int)N(w[1])] = N(w[2]); break;
                case "ev":
                    var e = new Planned { T = N(w[1]), Kind = w[2] };
                    foreach(var kv in w.Skip(3))
                    {
                        var p = kv.Split('=');
                        switch(p[0])
                        {
                        case "point": e.Point = (int)N(p[1]); break;
                        case "seq": e.Seq = (int)N(p[1]); break;
                        case "cut": e.Cut = (int)N(p[1]); break;
                        case "who": e.Who = (int)N(p[1]); break;
                        case "chain": e.Chain = (int)N(p[1]); break;
                        case "dst": e.Dst = (int)N(p[1]); break;
                        case "gap": e.Gap = N(p[1]); break;
                        case "what": e.What = p[1]; break;
                        case "data": e.Bytes = Hex(p[1]); break;
                        default: throw new InvalidDataException("unknown field: " + line);
                        }
                    }
                    events.Add(e);
                    break;
                default: throw new InvalidDataException("unknown plan line: " + line);
                }
            }
        }

        private void Start()
        {
            foreach(var e in events)
            {
                var ev = e;
                switch(ev.Kind)
                {
                case "die": case "lose": case "join": case "killall": At(ev.T, () => Happen(ev)); break;
                case "req": case "keep": case "cut": case "noise": case "pollme": pending.Add(ev); break;
                case "out": outbox.Enqueue(ev); break;
                case "raw": At(ev.T, () => Send(ev.Who, ev.Bytes, null)); break;
                default: throw new InvalidDataException("unknown event " + ev.Kind);
                }
            }
            for(var t = StampUs; t <= end; t += StampUs) At(t, () => { Write(Now() + " STAMP"); Write(Now() + " LOAD " + Load() + " " + mips); log.Flush(); });
            At(SlotUs * 1 + NoTokenUs, CheckLost);
            if(masters.Count > 0)
            {
                var first = masters.Min();
                At(StampUs, () => Take(first));
            }
            // last of all the things at `end`, as the host model ends after them
            At(end, () => At(end, () =>
            {
                ended = true;
                Write(end + " END");
                log.Flush();
                queue.Clear();
            }));
        }

        // ---- the clock and the queue of things to do (ordered by time, then by insertion)

        private void At(long at, Action what)
        {
            if(ended) return;
            queue.Add(Tuple.Create(at, order++), what);
            if(!firing && running) Arm();
        }

        private void Arm()
        {
            running = true;
            if(queue.Count == 0 || firing) return;
            var next = queue.Keys.First().Item1;
            timer.Enabled = false;
            timer.Limit = (ulong)Math.Max(1, next - Now());
            timer.Value = 0;
            timer.Enabled = true;
        }

        private void OnTimer()
        {
            firing = true;
            while(queue.Count > 0 && queue.Keys.First().Item1 <= Now())
            {
                var key = queue.Keys.First();
                var what = queue[key];
                queue.Remove(key);
                what();
            }
            firing = false;
            Arm();
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private void Sync()
        {
            // only from the CPU's thread: register accesses and the UART's transmit
            if(!cpu.IsHalted) syncTime?.Invoke(cpu, null);
        }

        private ulong Count()
        {
            return Convert.ToUInt64(instructions.GetValue(cpu, null), CultureInfo.InvariantCulture);
        }

        // The processor's own count starts again at zero at a reset, and what it had executed since the last
        // stamp is lost. A stamp interval with a reset in it counts as busy from end to end, so that a
        // firmware cannot hide a loop behind a reset.
        private ulong Load()
        {
            var now = Count();
            loaded += resets != resetsSeen || now < counted ? (ulong)(StampUs * mips) : now - counted;
            counted = now;
            resetsSeen = resets;
            return loaded;
        }

        private void Write(string line)
        {
            if(log == null || ended && !line.EndsWith(" END")) return;
            log.Write(line);
            log.Write('\n');
        }

        private void Ev(string text)
        {
            Write(Now() + " EV " + text);
        }

        // ---- check values and frames

        private static byte HeaderStep(byte crc, byte b)
        {
            int c = crc ^ b;
            for(var i = 0; i < 8; i++) c = (c & 1) != 0 ? (c >> 1) ^ 0x81 : c >> 1;
            return (byte)c;
        }

        private static ushort DataStep(ushort crc, byte b)
        {
            int c = crc ^ b;
            for(var i = 0; i < 8; i++) c = (c & 1) != 0 ? (c >> 1) ^ 0x8408 : c >> 1;
            return (ushort)c;
        }

        private static byte[] Frame(int type, int dst, int src, params byte[] data)
        {
            var o = new List<byte> { 0x55, 0xFF, (byte)type, (byte)dst, (byte)src,
                (byte)(data.Length >> 8), (byte)data.Length };
            byte h = 0xFF;
            for(var i = 2; i < 7; i++) h = HeaderStep(h, o[i]);
            o.Add((byte)~h);
            if(data.Length > 0)
            {
                ushort c = 0xFFFF;
                foreach(var b in data) { o.Add(b); c = DataStep(c, b); }
                c = (ushort)~c;
                o.Add((byte)c);
                o.Add((byte)(c >> 8));
            }
            return o.ToArray();
        }

        private static bool HeaderGood(IList<byte> f)
        {
            byte h = 0xFF;
            for(var i = 2; i < 8; i++) h = HeaderStep(h, f[i]);
            return h == 0x55;
        }

        // ---- bytes on the bus

        private void Send(int station, byte[] bytes, Action after)
        {
            var t0 = Now();
            epoch++;
            sending++;
            for(var i = 0; i < bytes.Length; i++)
            {
                var b = bytes[i];
                var last = i == bytes.Length - 1;
                At(t0 + (i + 1) * ByteUs, () =>
                {
                    lastByte = Now();
                    Write(lastByte + " TX " + station + " " + b.ToString("x2"));
                    uart.WriteChar(b);
                    if(!last) return;
                    sending--;
                    Arrived(bytes);
                    after?.Invoke();
                });
            }
        }

        // a model frame is complete: a token from one model master to another
        private void Arrived(byte[] f)
        {
            if(f.Length >= 8 && f[2] == Token && f[3] != ts && HeaderGood(f))
            {
                int dst = f[3];
                if(masters.Contains(dst)) After(Think(dst), () => Take(dst));
            }
        }

        private void OnFirmwareByte(byte b)
        {
            Sync();
            var t = Now();
            if(ended) return;
            Write(t + " RX " + b.ToString("x2") + (sending > 0 ? " busy" : ""));
            if(rx.Count > 0 && t - lastFirmwareByte > FrameGapUs) rx.Clear();
            lastFirmwareByte = t;
            lastByte = t;
            epoch++;
            if(rx.Count == 0 && b != 0x55) return;
            if(rx.Count == 1 && b != 0xFF) { rx.Clear(); if(b == 0x55) rx.Add(b); return; }
            rx.Add(b);
            if(rx.Count < 8) return;
            var len = rx[5] * 256 + rx[6];
            if(!HeaderGood(rx) || len > 501) { rx.Clear(); return; }
            if(rx.Count < (len > 0 ? 10 + len : 8)) return;
            var f = rx.ToArray();
            rx.Clear();
            if(len > 0)
            {
                ushort c = 0xFFFF;
                for(var i = 8; i < f.Length; i++) c = DataStep(c, f[i]);
                if(c != 0xF0B8) return;
            }
            FromFirmware(f[2], f[3], f[4]);
        }

        private void FromFirmware(int type, int dst, int src)
        {
            if(!masters.Contains(dst) && !present.Contains(dst)) return;
            var us = Think(dst);
            if(type == Pfm) After(us, () => Send(dst, Frame(PfmReply, src, dst), null));
            else if(type == Token)
            {
                present.Remove(dst);
                masters.Add(dst);
                After(us, () => Take(dst));
            }
            else if((type == Data || type == Postponed) && waiting == dst)
            {
                waiting = -1;
                if(chain)
                {
                    chain = false;
                    After(us, () => Take(dst));
                }
                else if(keepToken)      // both reads finish while nobody else has the token
                {
                    keepToken = false;
                    At(Now() + 340000, () => HandOn(dst));
                }
                else After(us, () => HandOn(dst));
            }
        }

        // ---- the master stations

        private long Think(int station)
        {
            long us;
            return think.TryGetValue(station, out us) ? us : 4000;
        }

        // what a master planned is cancelled by any later frame
        private void After(long us, Action what)
        {
            var mine = epoch;
            At(Now() + us, () => { if(epoch == mine) what(); });
        }

        private int Successor(int a)
        {
            var ring = masters.Union(new[] { ts }).OrderBy(x => x).ToList();
            foreach(var x in ring) if(x > a) return x;
            return ring[0];
        }

        private void Happen(Planned e)
        {
            switch(e.Kind)
            {
            case "die": dieAfter.Add(e.Who); break;
            case "lose": lose.Add(e.Who); break;
            case "join": present.Add(e.Who); Ev("join " + e.Who); break;
            default:
                doomedAll = true;
                At(Now() + 1000000, KillAll);
                break;
            }
        }

        private void KillAll()
        {
            if(!doomedAll) return;
            doomedAll = false;
            masters.Clear();
            present.Clear();
            dieAfter.Clear();
            lose.Clear();
            epoch++;
            Ev("killall");
        }

        private void Gone(int s, string why)
        {
            masters.Remove(s);
            Ev(why + " " + s);
        }

        private void Take(int s)
        {
            if(!masters.Contains(s)) return;
            if(lose.Remove(s))
            {
                Send(s, Frame(Data, 255, s, 0x20, 0x00), () => Gone(s, "lost"));
                return;
            }
            var e = pending.FirstOrDefault(x => x.T <= Now());
            if(e == null) { HandOn(s); return; }
            pending.Remove(e);
            switch(e.Kind)
            {
            case "req": Request(s, e); break;
            case "keep": Keep(s, e); break;
            case "cut": Cut(s, e); break;
            case "pollme": Send(s, Frame(Pfm, ts, s), () => At(Now() + 30000, () => HandOn(s))); break;
            default: Noise(s, e); break;
            }
        }

        private void HandOn(int s)
        {
            if(!masters.Contains(s)) return;
            PassToken(s, Successor(s), false);
        }

        private void PassToken(int s, int next, bool retried)
        {
            if(next == s)
            {
                At(Now() + 20000, () => HandOn(s));
                return;
            }
            Send(s, Frame(Token, next, s), () =>
            {
                var sent = Now();
                var mine = epoch;
                At(Now() + UsageUs, () =>
                {
                    if(!masters.Contains(s) || epoch != mine || lastByte > sent) return;
                    if(!retried) PassToken(s, next, true);
                    else PassToken(s, Successor(next), false);
                });
                if(next == ts && doomedAll)
                {
                    Ev("killall-token");
                    KillAll();
                }
            });
            if(dieAfter.Remove(s)) Gone(s, "die");
        }

        // the lost-token timer: the lowest living master makes the token, by a poll
        private void CheckLost()
        {
            if(masters.Count == 0) { At(Now() + 100000, CheckLost); return; }
            var s = masters.Min();
            var slot = NoTokenUs + SlotUs * s;
            if(Now() - lastByte >= slot)
            {
                Ev("regen " + s);
                var next = Successor(s);
                Send(s, Frame(Pfm, (s + 1) % (MaxMaster + 1), s),
                    () => At(Now() + UsageUs, () => PassToken(s, next, false)));
                At(Now() + slot, CheckLost);
                return;
            }
            At(Math.Max(lastByte + slot, Now() + 1000), CheckLost);
        }

        // ---- what a master does with its token

        private byte[] RequestFrame(int s, Planned e)
        {
            return Frame(Der, ts, s, 0x01, (byte)e.Point, (byte)e.Seq);
        }

        private void WaitReply(int s)
        {
            waiting = s;
            var mine = epoch;
            At(Now() + ReplyUs + 20000, () =>
            {
                if(waiting != s || epoch != mine) return;
                waiting = -1;
                HandOn(s);
            });
        }

        private void Request(int s, Planned e)
        {
            chain = e.Chain == 1;
            if(e.Chain == 0) keepToken = true;
            Ev("req " + e.Seq + " " + e.Point + " " + s);
            Send(s, RequestFrame(s, e), () => WaitReply(s));
        }

        private void Keep(int s, Planned e)
        {
            var f = RequestFrame(s, e);
            var k = Math.Min(e.Cut, f.Length - 1);
            Ev("keep " + e.Seq + " " + e.Point + " " + s);
            Send(s, f.Take(k).ToArray(),
                () => At(Now() + e.Gap - ByteUs, () => Send(s, f.Skip(k).ToArray(), () => WaitReply(s))));
        }

        private void Cut(int s, Planned e)
        {
            var f = Frame(Der, ts, s, 0x01, 1, 0);
            Ev("cut");
            Send(s, f.Take(e.Cut).ToArray(), () => At(Now() + e.Gap - ByteUs, () =>
            {
                Ev("cutpoll");
                Send(s, Frame(Pfm, ts, s), () => At(Now() + 30000, () => HandOn(s)));
            }));
        }

        private void Noise(int s, Planned e)
        {
            var other = s != 15 ? 15 : 14;
            byte[] f;
            switch(e.What)
            {
            case "badhdr": f = Frame(Token, ts, s); f[7] ^= 0x5A; break;
            case "badpoll": f = Frame(Pfm, ts, s); f[7] ^= 0x5A; break;
            case "baddata": f = Frame(Der, ts, s, 0x01, 2, 0); f[f.Length - 1] ^= 0x5A; break;
            case "broadcast": f = Frame(Der, 255, s, 0x01, 3, 0); break;
            case "other": f = Frame(Der, other, s, 0x01, 4, 0); break;
            case "embedded":
                var body = new byte[60].Concat(Frame(Token, ts, s)).Concat(new byte[232]).ToArray();
                f = Frame(Data, other, s, body);
                break;
            default: f = Frame(Pfm, other, s); break;
            }
            Ev("noise " + e.What);
            Send(s, f, () => At(Now() + 40000, () => HandOn(s)));
        }

        // ---- the report queue

        private uint TakeReport()
        {
            if(outbox.Count == 0 || outbox.Peek().T > Now()) return 0;
            var e = outbox.Dequeue();
            latch = new byte[8];
            Array.Copy(e.Bytes, latch, Math.Min(8, e.Bytes.Length));
            return 0x80000000u | (uint)(Math.Min(8, e.Bytes.Length) << 8) | (uint)e.Dst;
        }

        private uint Latched(int at)
        {
            return (uint)(latch[at] | latch[at + 1] << 8 | latch[at + 2] << 16 | latch[at + 3] << 24);
        }

        private static long N(string s)
        {
            return long.Parse(s, NumberStyles.None, CultureInfo.InvariantCulture);
        }

        private static byte[] Hex(string s)
        {
            return Enumerable.Range(0, s.Length / 2)
                .Select(i => byte.Parse(s.Substring(2 * i, 2), NumberStyles.HexNumber)).ToArray();
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly SortedDictionary<Tuple<long, long>, Action> queue = new SortedDictionary<Tuple<long, long>, Action>();
        private readonly List<Planned> events = new List<Planned>();
        private readonly List<Planned> pending = new List<Planned>();
        private readonly Queue<Planned> outbox = new Queue<Planned>();
        private readonly HashSet<int> masters = new HashSet<int>();
        private readonly HashSet<int> present = new HashSet<int>();
        private readonly HashSet<int> dieAfter = new HashSet<int>();
        private readonly HashSet<int> lose = new HashSet<int>();
        private readonly Dictionary<int, long> think = new Dictionary<int, long>();
        // one entry a read started and not yet fetched: two threads may read one point at once
        private readonly Dictionary<int, Queue<long>> pointDue = new Dictionary<int, Queue<long>>();
        private readonly List<byte> rx = new List<byte>();
        private byte[] latch = new byte[8];
        private StreamWriter log;
        private ICPU cpu;
        private IUART uart;
        private MethodInfo syncTime;
        private PropertyInfo instructions;
        private ulong loaded, counted;
        private int resets, resetsSeen;
        private ulong mips;
        private string planPath;
        private long order, lastByte, lastFirmwareByte, epoch, end, seed, reads;
        private int ts, ns, sending, waiting = -1;
        private bool firing, running, ended, doomedAll, chain, keepToken, measure;
    }
}
