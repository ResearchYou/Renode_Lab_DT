// BusPeer (bn01 spike): every other station of a token-passing RS-485 bus, played on the one UART
// of the firmware under test. Written from MSTP-FACTS.md.
//
//   machine LoadPlatformDescriptionFromString "bus: Miscellaneous.BusPeer @ sysbus 0x50000000"
//   sysbus.bus LogPath "/path/bus.log"
//   sysbus.bus Mode 0                 (probe firmware switch, read at register 0x00)
//   sysbus.bus Plan "/path/plan.txt"  (gen_plan.py)
//
// The model draws nothing. Its own frames take byte_us per byte (a byte is delivered at the end
// of its time). The firmware's bytes are logged when the UART model hands them over.
// Log: "<t_us> TX <station> <hex>" model byte, "<t_us> RX <hex> [busy]" firmware byte,
// "<t_us> EV ...", "<t_us> MARK b=<hex> cyc=<n>", "<t_us> SAMPLE instr=<n>".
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
        private const long UsageUs = 25000, NoTokenUs = 500000, SlotUs = 10000, ReplyWaitUs = 250000;
        private const int Npoll = 50;

        private class Station
        {
            public int Addr, Ns, Ps, Tokens, Epoch;
            public long ThinkUs, DropAt = -1;
            public bool Alive, Drop, Retried;
        }

        private class Req { public int Addr; public long At; public string Kind; public long Number; public bool Done; }

        private class Ev { public long At; public long Seq; public Action Do; }

        public BusPeer(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "bus", 1000,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
        }

        public long Size => 0x100;
        public string LogPath { get; set; }
        public uint Mode { get; set; }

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

        public void Reset() { }

        public uint ReadDoubleWord(long offset)
        {
            return offset == 0 ? Mode : 0u;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x04) markByte = value;
            else if(offset == 0x08) Write(Sync() + " MARK b=" + markByte.ToString("x2") + " cyc=" + value);
        }

        public void Finish()
        {
            if(log == null) return;
            Write(Now() + " END instr=" + Count());
            log.Close();
            log = null;
            Console.WriteLine("BUS_PEER_FINISHED");
        }

        private void Attach()
        {
            cpu = machine.SystemBus.GetCPUs().First();
            syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            instructions = cpu.GetType().GetProperty("ExecutedInstructions");
            IUART found;
            if(!machine.TryGetByName("sysbus.usart2", out found)) throw new InvalidDataException("no sysbus.usart2");
            uart = found;
            uart.CharReceived += OnFirmwareByte;
        }

        private void Load(string path)
        {
            foreach(var line in File.ReadAllLines(path))
            {
                var w = line.Split(' ');
                switch(w[0])
                {
                case "MSTPPLAN": case "seed": case "#": case "": break;
                case "ts": ts = (int)N(w[1]); break;
                case "max_master": maxMaster = (int)N(w[1]); break;
                case "byte_us": byteUs = N(w[1]); break;
                case "end_us":
                    for(var t = 100000L; t <= N(w[1]); t += 100000) At(t, () => Write(Now() + " SAMPLE instr=" + Count()));
                    break;
                case "master":   // master addr think_us alive ns ps tokens
                    var s = new Station { Addr = (int)N(w[1]), ThinkUs = N(w[2]), Alive = w[3] == "1",
                        Ns = (int)N(w[4]), Ps = (int)N(w[5]), Tokens = (int)N(w[6]) };
                    stations.Add(s);
                    break;
                case "drop": Find(N(w[1])).Drop = true; break;
                case "start":    // start addr t
                    var first = Find(N(w[1]));
                    At(N(w[2]), () => TakeToken(first));
                    break;
                case "stop":
                    var dead = Find(N(w[1]));
                    At(N(w[2]), () => { dead.Alive = false; dead.Epoch++; Write(Now() + " EV stop " + dead.Addr); });
                    break;
                case "join":
                    var born = Find(N(w[1]));
                    At(N(w[2]), () => { born.Alive = true; born.Ns = born.Addr; Write(Now() + " EV join " + born.Addr); Watch(born); });
                    break;
                case "lose": Find(N(w[1])).DropAt = N(w[2]); break;
                case "req":      // req addr t kind number
                case "noise":    // noise addr t kind
                    reqs.Add(new Req { Addr = (int)N(w[1]), At = N(w[2]), Kind = w[3],
                        Number = w.Length > 4 ? N(w[4]) : 0 });
                    break;
                case "frame":    // frame t type dst src [hex]
                    var f = Frame((int)N(w[2]), (int)N(w[3]), (int)N(w[4]), w.Length > 5 ? Hex(w[5]) : new byte[0]);
                    At(N(w[1]), () => Send((int)N(w[4]), f, null));
                    break;
                case "raw":      // raw t hex
                    var raw = Hex(w[2]);
                    At(N(w[1]), () => Send(0, raw, null));
                    break;
                case "noregen": noRegen = true; break;
                default: throw new InvalidDataException("unknown plan line: " + line);
                }
            }
            foreach(var s in stations.Where(x => x.Alive)) Watch(s);
        }

        // ---- the clock and the queue of things to do

        private void At(long at, Action what)
        {
            var e = new Ev { At = at, Seq = seq++, Do = what };
            queue.Add(Tuple.Create(e.At, e.Seq), e);
        }

        private void Arm()
        {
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
                var e = queue[key];
                queue.Remove(key);
                e.Do();
            }
            firing = false;
            Arm();
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private long Sync()
        {
            if(!cpu.IsHalted) syncTime?.Invoke(cpu, null);
            return Now();
        }

        private ulong Count()
        {
            return Convert.ToUInt64(instructions.GetValue(cpu, null), CultureInfo.InvariantCulture);
        }

        private void Write(string line)
        {
            if(log == null) return;
            log.Write(line);
            log.Write('\n');
        }

        // ---- bytes and frames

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

        private static byte[] Frame(int type, int dst, int src, byte[] data)
        {
            var o = new List<byte> { 0x55, 0xFF, (byte)type, (byte)dst, (byte)src, (byte)(data.Length >> 8), (byte)data.Length };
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

        private void Send(int station, byte[] bytes, Action after)
        {
            var t0 = Now();
            sending = true;
            var stamp = ++sendStamp;
            for(var i = 0; i < bytes.Length; i++)
            {
                var b = bytes[i];
                var last = i == bytes.Length - 1;
                At(t0 + (i + 1) * byteUs, () =>
                {
                    lastByte = Now();
                    Write(lastByte + " TX " + station + " " + b.ToString("x2"));
                    uart.WriteChar(b);
                    if(!last) return;
                    if(stamp == sendStamp) sending = false;
                    Deliver(bytes);
                    after?.Invoke();
                });
            }
        }

        private void OnFirmwareByte(byte b)
        {
            var t = Sync();
            Write(t + " RX " + b.ToString("x2") + (sending ? " busy" : ""));
            if(t - lastByte > 95000) rx.Clear();
            lastByte = t;
            if(rx.Count == 0 && b != 0x55) return;
            if(rx.Count == 1 && b != 0xFF) { rx.Clear(); if(b == 0x55) rx.Add(b); return; }
            rx.Add(b);
            if(rx.Count < 8) return;
            var len = rx[5] * 256 + rx[6];
            byte h = 0xFF;
            for(var i = 2; i < 8; i++) h = HeaderStep(h, rx[i]);
            if(h != 0x55 || len > 501) { rx.Clear(); return; }
            if(rx.Count < (len > 0 ? 10 + len : 8)) return;
            var frame = rx.ToArray();
            rx.Clear();
            Deliver(frame);
            Arm();
        }

        // A complete frame is on the bus: every live station that did not send it looks at it.
        private void Deliver(byte[] f)
        {
            if(f.Length < 8 || f[0] != 0x55 || f[1] != 0xFF) return;
            byte h = 0xFF;
            for(var i = 2; i < 8; i++) h = HeaderStep(h, f[i]);
            if(h != 0x55) return;
            int type = f[2], dst = f[3], src = f[4];
            foreach(var s in stations.Where(x => x.Alive && x.Addr == dst && x.Addr != src))
            {
                if(type == 0) After(s, s.ThinkUs, () => TakeToken(s));
                else if(type == 1) After(s, s.ThinkUs, () => Send(s.Addr, Frame(2, src, s.Addr, new byte[0]), null));
                else if(type == 2 && s.Ps == src)
                {
                    s.Ns = src;
                    s.Epoch++;
                    After(s, s.ThinkUs, () => Pass(s));
                }
                else if(type == 6 && waiting == s) { waiting = null; After(s, s.ThinkUs, () => Finish(s)); }
                else if(type == 7 && waiting == s) { waiting = null; After(s, s.ThinkUs, () => Finish(s)); }
            }
        }

        // ---- the master stations

        private void After(Station s, long us, Action what)
        {
            var epoch = s.Epoch;
            At(Now() + us, () => { if(s.Alive && s.Epoch == epoch) what(); });
        }

        private void Watch(Station s)   // the lost-token timer of one station
        {
            if(noRegen || s.Drop) return;
            var due = lastByte + NoTokenUs + SlotUs * s.Addr;
            At(Math.Max(due, Now() + 1000), () =>
            {
                if(!s.Alive) return;
                if(Now() - lastByte >= NoTokenUs + SlotUs * s.Addr && !sending)
                {
                    Write(Now() + " EV regen " + s.Addr);
                    s.Epoch++;
                    s.Ns = s.Addr;
                    s.Tokens = 0;
                    Poll(s, (s.Addr + 1) % (maxMaster + 1));
                }
                Watch(s);
            });
        }

        private void TakeToken(Station s)
        {
            s.Epoch++;
            if(s.Drop || (s.DropAt >= 0 && Now() >= s.DropAt))
            {
                // Uses the token once and then loses it: nobody gets it.
                var keep = s.Drop;
                Send(s.Addr, Frame(6, 255, s.Addr, new byte[] { 0x20, 0, 0, 0, 0, 0 }), () =>
                {
                    Write(Now() + " EV drop " + s.Addr);
                    s.Epoch++;
                    if(!keep) s.Alive = false;
                });
                return;
            }
            var r = reqs.FirstOrDefault(x => !x.Done && x.Addr == s.Addr && Now() >= x.At);
            if(r == null) { Finish(s); return; }
            r.Done = true;
            if(r.Kind == "now" || r.Kind == "later")
            {
                var data = new byte[] { 0x01, (byte)(r.Kind == "now" ? 0 : 1), (byte)(r.Number >> 24),
                    (byte)(r.Number >> 16), (byte)(r.Number >> 8), (byte)r.Number };
                Write(Now() + " EV req " + r.Kind + " " + r.Number);
                Send(s.Addr, Frame(5, ts, s.Addr, data), () =>
                {
                    waiting = s;
                    After(s, ReplyWaitUs, () => { if(waiting == s) { waiting = null; Finish(s); } });
                });
                return;
            }
            var bad = Frame(0, ts, s.Addr, new byte[0]);
            if(r.Kind == "badcrc") bad[7] ^= 0x5A;
            else bad = Frame(1, ts + 40, s.Addr, new byte[0]);
            Write(Now() + " EV noise " + r.Kind);
            Send(s.Addr, bad, () => After(s, 12000, () => Finish(s)));
        }

        // Done with the token: find a successor, poll the gap now and then, or pass.
        private void Finish(Station s)
        {
            s.Tokens++;
            if(s.Ns == s.Addr) { Poll(s, (s.Addr + 1) % (maxMaster + 1)); return; }
            if(s.Tokens >= Npoll)
            {
                var next = (s.Ps + 1) % (maxMaster + 1);
                s.Tokens = 0;
                var gap = (s.Ns - s.Addr + maxMaster + 1) % (maxMaster + 1);
                var at = (next - s.Addr + maxMaster + 1) % (maxMaster + 1);
                if(at == 0 || at >= gap) next = (s.Addr + 1) % (maxMaster + 1);
                if(next != s.Ns) { Poll(s, next); return; }
            }
            Pass(s);
        }

        private void Poll(Station s, int who)
        {
            s.Ps = who;
            s.Epoch++;
            Send(s.Addr, Frame(1, who, s.Addr, new byte[0]), () => After(s, UsageUs, () =>
            {
                if(s.Ns != s.Addr) { Pass(s); return; }
                var next = (s.Ps + 1) % (maxMaster + 1);
                if(next != s.Addr) Poll(s, next);
                else After(s, 100000, () => Poll(s, (s.Addr + 1) % (maxMaster + 1)));
            }));
        }

        private void Pass(Station s)
        {
            s.Retried = false;
            PassOnce(s);
        }

        private void PassOnce(Station s)
        {
            s.Epoch++;
            Send(s.Addr, Frame(0, s.Ns, s.Addr, new byte[0]), () =>
            {
                var sent = lastByte;
                var epoch = ++s.Epoch;
                At(Now() + UsageUs, () =>
                {
                    if(!s.Alive || s.Epoch != epoch || lastByte > sent) return;
                    if(!s.Retried) { s.Retried = true; PassOnce(s); return; }
                    Write(Now() + " EV lostsucc " + s.Addr + " " + s.Ns);
                    var next = (s.Ns + 1) % (maxMaster + 1);
                    s.Ns = s.Addr;
                    s.Tokens = 0;
                    Poll(s, next);
                });
            });
        }

        private Station Find(long addr)
        {
            return stations.First(x => x.Addr == (int)addr);
        }

        private static long N(string s)
        {
            return long.Parse(s, NumberStyles.None, CultureInfo.InvariantCulture);
        }

        private static byte[] Hex(string s)
        {
            return Enumerable.Range(0, s.Length / 2).Select(i => byte.Parse(s.Substring(2 * i, 2), NumberStyles.HexNumber)).ToArray();
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly SortedDictionary<Tuple<long, long>, Ev> queue = new SortedDictionary<Tuple<long, long>, Ev>();
        private readonly List<Station> stations = new List<Station>();
        private readonly List<Req> reqs = new List<Req>();
        private readonly List<byte> rx = new List<byte>();
        private StreamWriter log;
        private ICPU cpu;
        private IUART uart;
        private MethodInfo syncTime;
        private PropertyInfo instructions;
        private Station waiting;
        private string planPath;
        private long seq, lastByte, byteUs = 260, sendStamp;
        private int ts = 5, maxMaster = 31;
        private uint markByte;
        private bool firing, sending, noRegen;
    }
}
