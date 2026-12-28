// PumpBench: the trusted bench of StackWatch (SPEC sections 2, 4, 5; docs/TRUSTED.md).
//
//   machine LoadPlatformDescriptionFromString "bench: Miscellaneous.PumpBench @ sysbus 0x50000000
//       { JobIrq -> nvic@61; FaultIrq -> nvic@62; AckIrq -> nvic@63 }"
//   sysbus.bench LogPath / DumpPath / UdfSites / ThreadCaller / IsrCaller / PanicFn / PanicCaller / Plan
//   ... emulation RunFor ...  sysbus.bench Finish
//
// The bench draws nothing: the plan (trusted/tools/gen_plan.py) holds every stimulus. It ends each
// life by resetting the machine; Reset() is where the store is read, before the next boot.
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
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class PumpBench : IDoubleWordPeripheral, IKnownSize
    {
        private const int Workers = 3, StoreWords = 128, Slots = 4, RecordWords = 9;
        private const long StampUs = 100000, QuietUs = 1000;

        // The order of events of one time.
        private enum Kind { Ack, Quiet, Job, Inject, End }

        private class Life
        {
            public string Fault;
            public long TF, W, AckUs = -1;
            public int Site, Worker, Id, Code, Cut = -1, Stretch;
            public readonly List<long[]> Jobs = new List<long[]>();   // t, duration, worker, id
        }

        private class Ev
        {
            public long At;
            public Kind Kind;
            public int Seq;
            public long[] Job;
        }

        private class Dispatch
        {
            public uint Kind, Id, Arg;
            public int Taken;       // one bit a register already read
            public bool Told;       // the second read of this dispatch was logged
        }

        public PumpBench(IMachine machine)
        {
            this.machine = machine;
            timer = NewTimer("life");
            timer.LimitReached += OnTimer;
            stamp = NewTimer("stamp");
            stamp.LimitReached += () => Write(Now() + " STAMP");
        }

        public GPIO JobIrq { get; } = new GPIO();
        public GPIO FaultIrq { get; } = new GPIO();
        public GPIO AckIrq { get; } = new GPIO();

        public long Size => 0x1000;

        public string LogPath { get; set; }
        public string DumpPath { get; set; }
        public string UdfSites { get; set; }      // eight addresses, hex, comma separated
        public string ThreadCaller { get; set; }  // "lo,hi" of the function that calls a site in a thread
        public string IsrCaller { get; set; }     // ... in the interrupt
        public string PanicFn { get; set; }       // ... of the panic function
        public string PanicCaller { get; set; }   // ... of the function that calls it

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    LoadPlan(value);
                    sites = UdfSites.Split(',').Select(Hex).ToArray();
                    if(sites.Length != 8) throw new InvalidDataException("eight udf sites expected");
                }
                catch(Exception e)
                {
                    Console.Error.WriteLine("PUMP PLAN ERROR " + value + ": " + e.Message);
                    Console.Error.Flush();
                    Environment.Exit(4);
                }
                cpu = machine.SystemBus.GetCPUs().First();
                syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
                log = new StreamWriter(LogPath, false, new UTF8Encoding(false)) { AutoFlush = true };
                dump = new StreamWriter(DumpPath, false, new UTF8Encoding(false)) { AutoFlush = true };
                Write("0 MODEL stackwatch 1 level=" + level + " k=" + Slots + " w_us=" + wUs);
                stamp.Limit = StampUs;
                stamp.Enabled = true;
                StartLife(0);
            }
        }

        // Called by the machine reset, the bench's own or one the firmware asked for. The store,
        // the logs and the two timers live through it.
        public void Reset()
        {
            JobIrq.Set(false);
            FaultIrq.Set(false);
            AckIrq.Set(false);
            if(log == null || ended) return;
            busyUntil = 0;
            for(var w = 0; w < Workers; w++) pending[w] = null;
            who = 0;
            fptrArmed = false;
            if(!benchReset)
            {
                Write(Now() + " SELFRESET " + life);
                return;
            }
            benchReset = false;
            Write(Now() + " RESET " + life);
            dump.Write(string.Join(" ", store.Select(w => w.ToString("x8", CultureInfo.InvariantCulture))));
            dump.Write('\n');
            if(life + 1 >= lives.Count)
            {
                Write(Now() + " END lives=" + lives.Count);
                ended = true;
                timer.Enabled = false;
                return;
            }
            StartLife(life + 1);
        }

        // Called by the script after RunFor. The console line is the script's marker.
        public void Finish()
        {
            if(log == null) return;
            log.Close();
            dump.Close();
            log = null;
            Console.WriteLine("PUMP_BENCH_FINISHED lives=" + (life + 1) + " ended=" + ended);
        }

        public uint ReadDoubleWord(long offset)
        {
            var t = Sync();
            if(offset < 4 * StoreWords) return store[offset / 4];
            if(offset == 0x200) return t < busyUntil ? 1u : 0u;
            if(offset == 0x210)
            {
                var mask = who;
                who = 0;
                JobIrq.Set(false);
                return mask;
            }
            if(offset >= 0x220 && offset < 0x220 + 0x10 * Workers) return ReadJob(t, (int)((offset - 0x220) / 16), (int)((offset % 16) / 4));
            if(offset == 0x300)
            {
                FaultIrq.Set(false);
                if(!fptrArmed) return 0;
                if(fptrTaken && once)
                {
                    if(!fptrTold) Write(t + " REREAD fptr");
                    fptrTold = true;
                    return 0;
                }
                if(marks && !fptrTaken) Write(t + " TAKE 0 fptr");
                fptrTaken = true;
                return fptr;
            }
            if(offset == 0x308)
            {
                AckIrq.Set(false);
                return 1;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var t = Sync();
            if(offset < 4 * StoreWords) StoreWrite(t, (int)(offset / 4), value);
            else if(offset == 0x204) Write(t + " PUMP " + value);
            else if(offset == 0x208) Write(t + " FRAME " + (value & 0xFF).ToString("x2", CultureInfo.InvariantCulture));
            else if(offset == 0x20C) Write(t + " DEPTH " + life + " " + value);
            else if(offset == 0x214) Write(t + " BODY " + life + " " + value);
            else if(offset >= 0x400 && offset < 0x500 && marks)
            {
                Write(t + " MARK " + ((offset - 0x400) / 4) + " " + value.ToString("x8", CultureInfo.InvariantCulture));
            }
        }

        private uint ReadJob(long t, int w, int reg)
        {
            var d = pending[w];
            if(d == null || reg > 2) return 0;
            if((d.Taken & (1 << reg)) != 0 && once)
            {
                if(!d.Told) Write(t + " REREAD " + (w + 1));
                d.Told = true;
                return 0;
            }
            if(marks && reg == 2 && (d.Taken & 4) == 0) Write(t + " TAKE " + (w + 1) + " " + d.Kind);
            d.Taken |= 1 << reg;
            return reg == 0 ? d.Kind : reg == 1 ? d.Id : d.Arg;
        }

        private void StoreWrite(long t, int i, uint value)
        {
            var hex = value.ToString("x8", CultureInfo.InvariantCulture);
            if(t < busyUntil)
            {
                Write(t + " BUSYDROP " + i + " " + hex);
                return;
            }
            busyUntil = t + programUs;
            var current = lives[life];
            // only the record words count towards the cut (a mark never moves it); after it, all drop
            if(cutDone || (injected && current.Cut >= 0 && i < Slots * RecordWords))
            {
                if(written >= current.Cut)
                {
                    Write(t + " DROP " + i + " " + hex);
                    if(!cutDone)
                    {
                        cutDone = true;
                        Write(t + " CUT " + life + " words=" + current.Cut);
                        RequestReset();
                    }
                    return;
                }
                written++;
            }
            store[i] = value;
            Write(t + " STORE " + i + " " + hex);
        }

        private void StartLife(int n)
        {
            life = n;
            var l = lives[n];
            injected = cutDone = fptrTaken = fptrTold = false;
            written = 0;
            events = new List<Ev>();
            var end = l.TF + l.W;
            foreach(var j in l.Jobs.Where(j => j[0] < end)) Add(j[0], Kind.Job, j);
            if(l.AckUs >= 0) Add(l.AckUs, Kind.Ack, null);
            if(l.Fault == "none") Add(QuietUs, Kind.Quiet, null);
            else Add(l.TF, Kind.Inject, null);
            Add(end, Kind.End, null);
            events = events.OrderBy(e => e.At).ThenBy(e => e.Kind).ThenBy(e => e.Seq).ToList();
            next = 0;
            t0 = Now();
            Write(t0 + " BOOT " + n);
            armedFor = 0;
            timer.Enabled = false;
            timer.Value = 0;
            Arm();
        }

        private void Add(long at, Kind kind, long[] job)
        {
            events.Add(new Ev { At = at, Kind = kind, Job = job, Seq = events.Count });
        }

        // The timer counts from one plan time to the next, never from the clock read now.
        private void Arm()
        {
            if(next >= events.Count) { timer.Enabled = false; return; }
            var at = events[next].At;
            var delta = at - armedFor;
            armedFor = at;
            timer.Limit = (ulong)Math.Max(1, delta);
            timer.Enabled = true;
        }

        private void OnTimer()
        {
            if(ended) return;
            var owner = life;
            while(next < events.Count && events[next].At <= armedFor && owner == life)
            {
                Fire(events[next++]);
            }
            if(owner == life) Arm();
        }

        private void Fire(Ev e)
        {
            var t = Sync();
            var l = lives[life];
            switch(e.Kind)
            {
            case Kind.Ack:
                Write(t + " ACK " + life);
                AckIrq.Set(true);
                break;
            case Kind.Quiet:
                Write(t + " QUIET " + life);
                break;
            case Kind.Job:
                Send((int)e.Job[2], 1, (uint)e.Job[3], (uint)e.Job[1]);
                break;
            case Kind.Inject:
                Inject(t, l);
                break;
            case Kind.End:
                RequestReset();
                break;
            }
        }

        private void Inject(long t, Life l)
        {
            injected = true;
            var job = l.Fault == "illegal_i" ? 0 : l.Id;
            var text = t + " INJECT " + life + " kind=" + l.Fault + " job=" + job + " code=" + (l.Fault == "panic" ? l.Code : 0);
            var site = sites[l.Site];
            if(l.Fault == "illegal_t") text += " pc=" + X(site) + " " + Range("lr", ThreadCaller);
            if(l.Fault == "illegal_i") text += " pc=" + X(site) + " " + Range("lr", IsrCaller);
            if(l.Fault == "panic") text += " " + Range("pc", PanicFn) + " " + Range("lr", PanicCaller);
            Write(text);
            switch(l.Fault)
            {
            case "illegal_t": Send(l.Worker, 2, (uint)l.Id, site | 1); break;
            case "panic": Send(l.Worker, 3, (uint)l.Id, (uint)l.Code); break;
            case "overflow": Send(l.Worker, 4, (uint)l.Id, 0); break;
            case "hang": Send(l.Worker, 5, (uint)l.Id, 0); break;
            case "silent": Send(l.Worker, 6, (uint)l.Id, (uint)l.Stretch); break;
            case "illegal_i":
                fptr = site | 1;
                fptrArmed = true;
                FaultIrq.Set(true);
                break;
            }
        }

        private void Send(int worker, uint kind, uint id, uint arg)
        {
            pending[worker - 1] = new Dispatch { Kind = kind, Id = id, Arg = arg };
            who |= 1u << (worker - 1);
            JobIrq.Set(true);
        }

        private void RequestReset()
        {
            if(benchReset) return;
            benchReset = true;
            machine.RequestReset();
        }

        private void LoadPlan(string path)
        {
            var text = File.ReadAllLines(path);
            if(text.Length < 4 || text[0] != "PUMPPLAN 1" || text[text.Length - 1] != "END")
            {
                throw new InvalidDataException("not a complete PUMPPLAN 1 plan");
            }
            for(var i = 1; i < text.Length - 1; i++)
            {
                var w = text[i].Split(' ');
                switch(w[0])
                {
                case "level": level = (int)Number(w[1]); break;
                case "w_us": wUs = Number(w[1]); break;
                case "program_us": programUs = Number(w[1]); break;
                case "marks": marks = Number(w[1]) != 0; break;
                case "once": once = Number(w[1]) != 0; break;
                case "life":
                    var kv = w.Skip(2).Select(x => x.Split('=')).ToDictionary(x => x[0], x => x[1]);
                    if(Number(w[1]) != lives.Count) throw new InvalidDataException("lives out of order");
                    lives.Add(new Life
                    {
                        Fault = kv["kind"],
                        TF = Number(kv["t_f"]),
                        W = kv.ContainsKey("w_us") ? Number(kv["w_us"]) : wUs,
                        AckUs = kv.ContainsKey("ack_us") ? Number(kv["ack_us"]) : -1,
                        Site = (int)Number(kv["site"]),
                        Worker = (int)Number(kv["worker"]),
                        Id = (int)Number(kv["id"]),
                        Code = (int)Number(kv["code"]),
                        Cut = kv.ContainsKey("cut") ? (int)Number(kv["cut"]) : -1,
                        Stretch = kv.ContainsKey("stretch") ? (int)Number(kv["stretch"]) : 0,
                    });
                    break;
                case "job":     // job life t duration worker id
                    lives[(int)Number(w[1])].Jobs.Add(new[] { Number(w[2]), Number(w[3]), Number(w[4]), Number(w[5]) });
                    break;
                default: throw new InvalidDataException("line " + (i + 1) + ": " + text[i]);
                }
            }
            if(level <= 0 || wUs <= 0 || programUs <= 0 || lives.Count == 0)
            {
                throw new InvalidDataException("no level, w_us, program_us or life");
            }
        }

        private LimitTimer NewTimer(string name)
        {
            var created = new LimitTimer(machine.ClockSource, 1000000, this, name, 1,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            created.Enabled = false;
            return created;
        }

        private static long Number(string s)
        {
            return long.Parse(s, NumberStyles.None, CultureInfo.InvariantCulture);
        }

        private static uint Hex(string s)
        {
            return uint.Parse(s, NumberStyles.HexNumber, CultureInfo.InvariantCulture);
        }

        private static string X(uint v)
        {
            return v.ToString("x", CultureInfo.InvariantCulture);
        }

        private static string Range(string name, string pair)
        {
            var p = pair.Split(',');
            return name + "_lo=" + X(Hex(p[0])) + " " + name + "_hi=" + X(Hex(p[1]));
        }

        private void Write(string line)
        {
            if(log == null || ended) return;
            log.Write(line);
            log.Write('\n');
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        // Sub-quantum virtual time: SyncTime advances the clock to the executed cycles.
        private long Sync()
        {
            if(!cpu.IsHalted) syncTime?.Invoke(cpu, null);
            return Now();
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer, stamp;
        private readonly uint[] store = new uint[StoreWords];
        private readonly Dispatch[] pending = new Dispatch[Workers];
        private readonly List<Life> lives = new List<Life>();
        private List<Ev> events = new List<Ev>();
        private StreamWriter log, dump;
        private ICPU cpu;
        private MethodInfo syncTime;
        private string planPath;
        private uint[] sites;
        private uint who, fptr;
        private int level, life, next, written;
        private long wUs, programUs = 500, armedFor, busyUntil, t0;
        private bool marks, ended, benchReset, injected, cutDone, fptrArmed, fptrTaken, fptrTold;
        private bool once = true;
    }
}
