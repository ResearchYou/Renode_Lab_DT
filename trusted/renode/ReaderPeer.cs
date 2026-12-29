// MeterLink: the handheld reader on the meter's USART2, and the register table the firmware
// reads through the harness. The host model's `Sim` (factory/plans/meterlink/link.py) is the
// reference of this behaviour; SPEC section 2 names the simplifications. Nothing here draws:
// the plan is written by trusted/tools/gen_plan.py from the seed.
//
//   machine LoadPlatformDescriptionFromString "reader: Miscellaneous.ReaderPeer @ sysbus 0x50000000"
//   sysbus.reader LogPath "/path/reader.log"
//   sysbus.reader Plan "/path/plan.txt"
//   ... emulation RunFor ...
//   sysbus.reader Finish
//
// Log, one record a line, "<t_us> ..." in virtual time: TX <hex> (a reader byte, at the end of
// its 260 us), RX <hex> (a firmware byte, when the UART hands it over), EV step <i> <kind>,
// EV dropped, EV lostack, EV busy, EV mute, READ <reg> <serial> <len>, STAMP (every 100 ms by
// the model's own clock), END (at the plan's end, after which nothing more happens).
//
// Registers (byte offsets, 0x50000000):
//   0x000 R  own address (the meter's address)
//   0x004 W  ask for a register: the model logs READ, latches the value of the reader's latest
//            request for that register (serial 0, length 4 if none) and its length
//   0x008 R  bit 31 ready, bits 15..0 length of the value just asked for
//   0x100 + 4*i R  bytes 4*i..4*i+3 of the value just asked for, little end first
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
    public class ReaderPeer : IDoubleWordPeripheral, IKnownSize
    {
        private const long ByteUs = 260, StampUs = 100000;
        private const byte FLAG = 0x7E, ESC = 0x7D, XOR = 0x20;
        private const byte CONNECT = 0x93, DISCONNECT = 0x53, ACCEPT = 0x73, REFUSED = 0x1F;
        private const byte RR = 0x01, RNR = 0x05, OP_READ = 0x01;
        private const int BODY_MAX = 68;

        private class Step
        {
            public int Index;
            public string Kind = "", What = "";
            public long Gap, Limit;
            public int Window, Maxi, Reg, N, Serial, Split, Cut, Count;
            public long FGap;
            public bool Quiet;
            public Dictionary<string, long> Faults = new Dictionary<string, long>();
            public long AckNo, FrameNo;
            public bool Over, WasBusy;
            public Step Copy()
            {
                var s = (Step)MemberwiseClone();
                s.Faults = new Dictionary<string, long>(Faults);
                return s;
            }
        }

        public ReaderPeer(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "reader", 1000,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
        }

        public long Size { get { return 0x1000; } }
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
                    Console.WriteLine("ML PLAN ERROR " + e);
                    Environment.Exit(4);
                }
                Console.WriteLine("ML_PEER_READY");
                Arm();
            }
        }

        public void Reset() { }

        public uint ReadDoubleWord(long offset)
        {
            Sync();
            if(offset >= 0x100 && offset < 0x100 + 4 * 256)
            {
                var i = (int)((offset - 0x100) / 4);
                var v = 0u;
                if(latch != null && i * 4 < latch.Length)
                {
                    for(var k = 0; k < 4 && i * 4 + k < latch.Length; k++)
                        v |= (uint)latch[i * 4 + k] << (8 * k);
                }
                return v;
            }
            switch(offset)
            {
            case 0x000: return (uint)addr;
            case 0x008: return latch == null ? 0u : 0x80000000u | (uint)latch.Length;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Sync();
            if(offset == 0x004)
            {
                var reg = (int)(value & 0xffff);
                long serial = 0, n = 4;
                Tuple<long, long> sn;
                if(serials.TryGetValue(reg, out sn))
                {
                    serial = sn.Item1;
                    n = sn.Item2;
                }
                Write(Now() + " READ " + reg.ToString("x4", CultureInfo.InvariantCulture)
                    + " " + serial + " " + n);
                byte[] v;
                if(!values.TryGetValue(Tuple.Create(reg, serial, n), out v))
                    v = new byte[n];
                latch = v;
            }
        }

        public void Finish()
        {
            if(log != null)
            {
                log.Flush();
                log.Close();
                log = null;
            }
            Console.WriteLine(ended ? "ML_PEER_FINISHED" : "ML_PEER_NOT_ENDED");
        }

        // ---- the plan

        private void Attach()
        {
            cpu = machine.SystemBus.GetCPUs().First();
            syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            IUART found;
            if(!machine.TryGetByName("sysbus.usart2", out found)) throw new InvalidDataException("no sysbus.usart2");
            uart = found;
            uart.CharReceived += OnFirmwareByte;
        }

        private void Load(string path)
        {
            var lines = File.ReadAllLines(path);
            if(lines.Length == 0 || lines[0] != "MLPLAN 1") throw new InvalidDataException("not a MeterLink plan");
            foreach(var line in lines.Skip(1))
            {
                var w = line.Split(' ');
                switch(w[0])
                {
                case "": case "level": break;
                case "seed": seed = N(w[1]); break;
                case "addr": addr = (int)N(w[1]); break;
                case "other": other = (int)N(w[1]); break;
                case "ack": ack = N(w[1]); break;
                case "phase": phase = N(w[1]); break;
                case "end": end = N(w[1]); break;
                case "step":
                    var s = new Step { Index = (int)N(w[1]), Kind = w[2] };
                    foreach(var kv in w.Skip(3))
                    {
                        var p = kv.Split('=');
                        if(p[0] == "what") { s.What = p[1]; continue; }
                        var x = N(p[1]);
                        switch(p[0])
                        {
                        case "gap": s.Gap = x; break;
                        case "limit": s.Limit = x; break;
                        case "window": s.Window = (int)x; break;
                        case "maxi": s.Maxi = (int)x; break;
                        case "reg": s.Reg = (int)x; break;
                        case "n": s.N = (int)x; break;
                        case "serial": s.Serial = (int)x; break;
                        case "split": s.Split = (int)x; break;
                        case "cut": s.Cut = (int)x; break;
                        case "quiet": s.Quiet = x != 0; break;
                        case "count": s.Count = (int)x; break;
                        case "fgap": s.FGap = x; break;
                        case "lose_i": case "lose_ack": case "rnr": case "rnr_us": case "mute":
                            s.Faults[p[0]] = x; break;
                        default: throw new InvalidDataException("unknown field: " + line);
                        }
                    }
                    steps.Add(s);
                    break;
                case "value":
                    values[Tuple.Create((int)N(w[1]), N(w[2]), N(w[3]))] = Hex(w[4]);
                    break;
                default: throw new InvalidDataException("unknown plan line: " + line);
                }
            }
        }

        private void Start()
        {
            for(var t = StampUs; t <= end; t += StampUs)
            {
                var at = t;
                At(at, () => { Write(Now() + " STAMP"); log.Flush(); });
            }
            At(200000 + steps[0].Gap, () => StartStep(0));
        }

        private void StartStep(int i)
        {
            var s = steps[i];
            Ev("step " + i + " " + s.Kind);
            step = s.Copy();
            step.AckNo = 0;
            step.FrameNo = 0;
            step.Over = false;
            step.WasBusy = false;
            mute = false;
            var iv = i;
            At(Now() + step.Limit, () => Done(iv));
            var k = s.Kind;
            if(k == "connect")
            {
                vs = 0;
                vr = 0;
                Send(Build(addr, CONNECT, new byte[] { (byte)s.Window, (byte)s.Maxi }));
            }
            else if(k == "disconnect")
            {
                Send(Build(addr, DISCONNECT, new byte[0]));
            }
            else if(k == "read" || k == "probe")
            {
                got = new List<byte>();
                var msg = new byte[] { OP_READ, 2, (byte)(s.Reg >> 8), (byte)(s.Reg & 0xFF) };
                if(k == "read")
                    serials[s.Reg] = Tuple.Create((long)s.Serial, (long)s.N);
                if(s.Split != 0)
                {
                    Send(Build(addr, CtrlI(vs, vr), msg.Take(s.Split).ToArray()));
                    vs++;
                    rest = Tuple.Create(i, msg.Skip(s.Split).ToArray());
                    At(Now() + 200000, () => SecondPart(iv));
                }
                else
                {
                    Request(msg);
                }
            }
            else if(k == "dup")
            {
                if(last_request != null) Send(last_request);
            }
            else if(k == "noise")
            {
                var msg = new byte[] { OP_READ, 2, (byte)(s.Reg >> 8), (byte)(s.Reg & 0xFF) };
                var to = s.What == "foreign" ? other : addr;
                var f = Build(to, CtrlI(vs, vr), msg);
                if(s.What == "badfcs")
                {
                    f = Build(to, CtrlI(vs, vr), msg, 0x1D0F);
                }
                else if(s.What == "cut")
                {
                    var cut = Math.Min(f.Length, 1 + s.Cut);
                    f = f.Take(cut).ToArray();
                }
                Send(f);
            }
            else if(k == "flood")
            {
                var f = Build(addr, CtrlS(RR, vr), new byte[0]);
                var t0 = Now();
                for(var n = 0; n < s.Count; n++)
                {
                    SendAt(f, t0 + n * (f.Length * ByteUs + s.FGap));
                }
            }
        }

        private void Request(byte[] msg)
        {
            last_request = Build(addr, CtrlI(vs, vr), msg);
            vs++;
            Send(last_request);
        }

        private void SecondPart(int i)
        {
            if(step != null && step.Index == i && rest != null && rest.Item1 == i)
            {
                var msg = rest.Item2;
                rest = null;
                Request(msg);
            }
        }

        private void Done(int i)
        {
            if(step == null || step.Index != i || step.Over || i + 1 >= steps.Count()) return;
            step.Over = true;
            var iv = i;
            At(Now() + steps[i + 1].Gap, () => StartStep(iv + 1));
        }

        private void Frame(int a, int ctrl, byte[] info)
        {
            var s = step;
            if(a != addr || s == null || mute) return;
            if(s.Kind == "flood") return;
            if(rest != null && rest.Item1 == s.Index && (IsI(ctrl) || IsS(ctrl))
                && (ctrl >> 5) == vs % 8)
            {
                var iv = s.Index;
                At(Now() + 30000, () => SecondPart(iv));
            }
            if((ctrl == ACCEPT && (s.Kind == "connect" || s.Kind == "disconnect"))
                || (ctrl == REFUSED && s.Kind == "probe"))
            {
                Done(s.Index);
            }
            if(!IsI(ctrl)) return;
            long no = s.FrameNo;
            s.FrameNo = no + 1;
            long v;
            if(s.Faults.TryGetValue("lose_i", out v) && v == no)
            {
                Ev("dropped");
            }
            else if(((ctrl >> 1) & 7) == vr % 8 && s.Kind == "read")
            {
                got.AddRange(info);
                vr++;
            }
            if(!acking)
            {
                acking = true;
                var iv = s.Index;
                At(Now() + ack, () => Ack(iv));
            }
        }

        private void Ack(int i)
        {
            acking = false;
            var s = step;
            if(s.Index != i || (s.Over && s.Kind == "read" && mute)) return;
            long no = s.AckNo;
            s.AckNo = no + 1;
            var complete = got.Count >= 5 && got.Count >= 5 + ((got[3] << 8) | got[4]);
            long v;
            if(s.Faults.ContainsKey("mute"))
            {
                mute = true;
                Ev("mute");
            }
            else if(s.Faults.TryGetValue("lose_ack", out v) && v == no)
            {
                Ev("lostack");
            }
            else if(s.Faults.TryGetValue("rnr", out v) && no >= v - 1 && !complete && !s.WasBusy)
            {
                s.WasBusy = true;
                Ev("busy");
                Send(Build(addr, CtrlS(RNR, vr), new byte[0]));
                var iv = i;
                var wait = s.Faults["rnr_us"];
                At(Now() + wait, () => Ready(iv));
            }
            else
            {
                Send(Build(addr, CtrlS(RR, vr), new byte[0]));
                if(complete) Done(i);
            }
        }

        private void Ready(int i)
        {
            if(step != null && step.Index == i)
                Send(Build(addr, CtrlS(RR, vr), new byte[0]));
        }

        private void Ev(string text)
        {
            Write(Now() + " EV " + text);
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
            var limit = Math.Min(Now(), end);
            while(queue.Count > 0 && queue.Keys.First().Item1 <= limit)
            {
                var key = queue.Keys.First();
                var what = queue[key];
                queue.Remove(key);
                what();
            }
            firing = false;
            if(!ended && Now() >= end)
            {
                ended = true;
                Write(end + " END");
                if(log != null) log.Flush();
                queue.Clear();
            }
            Arm();
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private void Sync()
        {
            if(!cpu.IsHalted) syncTime?.Invoke(cpu, null);
        }

        private void Write(string line)
        {
            if(log == null || (ended && !line.EndsWith(" END"))) return;
            log.Write(line);
            log.Write('\n');
        }

        // ---- check values and frames

        private static ushort Fcs(byte[] data, int len, ushort init)
        {
            int c = init;
            for(var i = 0; i < len; i++)
            {
                c ^= data[i] & 0xFF;
                for(var k = 0; k < 8; k++) c = (c & 1) != 0 ? (c >> 1) ^ 0x8408 : c >> 1;
            }
            return (ushort)(c ^ 0xFFFF);
        }

        private static byte[] Build(int a, int ctrl, byte[] info, ushort init = 0xFFFF)
        {
            var n = info.Length;
            var body = new byte[n + 4];
            body[0] = (byte)a;
            body[1] = (byte)ctrl;
            Array.Copy(info, 0, body, 2, n);
            var c = Fcs(body, n + 2, init);
            body[n + 2] = (byte)(c & 0xFF);
            body[n + 3] = (byte)(c >> 8);
            var o = new List<byte> { FLAG };
            for(var i = 0; i < body.Length; i++)
            {
                var b = body[i];
                if(b == FLAG || b == ESC)
                {
                    o.Add(ESC);
                    o.Add((byte)(b ^ XOR));
                }
                else o.Add(b);
            }
            o.Add(FLAG);
            return o.ToArray();
        }

        private static int CtrlI(int ns, int nr)
        {
            return (nr % 8) << 5 | (ns % 8) << 1;
        }

        private static int CtrlS(int kind, int nr)
        {
            return (nr % 8) << 5 | kind;
        }

        private static bool IsI(int ctrl) { return (ctrl & 1) == 0; }
        private static bool IsS(int ctrl) { var k = ctrl & 0x1F; return k == RR || k == RNR; }

        private class Rx
        {
            public List<byte> Buf = new List<byte>();
            public bool Esc, Open;
            public Tuple<int, int, byte[]> Feed(byte b)
            {
                if(b == FLAG)
                {
                    var raw = Buf.ToArray();
                    var esc = Esc;
                    var opened = Open;
                    Buf.Clear();
                    Esc = false;
                    Open = true;
                    if(!opened || esc || raw.Length < 4 || raw.Length > BODY_MAX) return null;
                    var c = raw[raw.Length - 2] | raw[raw.Length - 1] << 8;
                    if(Fcs(raw, raw.Length - 2, 0xFFFF) != c) return null;
                    var info = new byte[raw.Length - 4];
                    Array.Copy(raw, 2, info, 0, info.Length);
                    return Tuple.Create((int)raw[0], (int)raw[1], info);
                }
                if(!Open) return null;
                if(b == ESC) { Esc = true; return null; }
                if(Esc) { b = (byte)(b ^ XOR); Esc = false; }
                if(Buf.Count <= BODY_MAX) Buf.Add(b);
                return null;
            }
        }

        // ---- bytes on the wire

        private void Send(byte[] data)
        {
            SendAt(data, Now());
        }

        private void SendAt(byte[] data, long t0)
        {
            for(var i = 0; i < data.Length; i++)
            {
                var b = data[i];
                var at = t0 + (i + 1) * ByteUs;
                At(at, () =>
                {
                    Write(Now() + " TX " + b.ToString("x2"));
                    uart.WriteChar(b);
                });
            }
        }

        private void OnFirmwareByte(byte b)
        {
            Sync();
            if(ended) return;
            Write(Now() + " RX " + b.ToString("x2"));
            var f = rx.Feed(b);
            if(f != null) Frame(f.Item1, f.Item2, f.Item3);
        }

        private static long N(string s)
        {
            return long.Parse(s, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture);
        }

        private static byte[] Hex(string s)
        {
            return Enumerable.Range(0, s.Length / 2)
                .Select(i => byte.Parse(s.Substring(2 * i, 2), NumberStyles.HexNumber)).ToArray();
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly SortedDictionary<Tuple<long, long>, Action> queue = new SortedDictionary<Tuple<long, long>, Action>();
        private readonly List<Step> steps = new List<Step>();
        private readonly Dictionary<int, Tuple<long, long>> serials = new Dictionary<int, Tuple<long, long>>();
        private readonly Dictionary<Tuple<int, long, long>, byte[]> values = new Dictionary<Tuple<int, long, long>, byte[]>();
        private readonly Rx rx = new Rx();
        private StreamWriter log;
        private ICPU cpu;
        private IUART uart;
        private MethodInfo syncTime;
        private Step step;
        private List<byte> got = new List<byte>();
        private byte[] latch, last_request;
        private Tuple<int, byte[]> rest;
        private string planPath;
        private long order, end, seed, ack, phase;
        private int addr, other, vs, vr;
        private bool firing, running, ended, acking, mute;
    }
}