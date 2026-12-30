// PartiSafe trusted bench: the fan-coil unit, the job source and the eye. It writes bench.log
// with the lines of SPEC section 2 ("<t_us> KIND ...", virtual time) and nothing else.
//
//   include @PartiBench.cs
//   machine LoadPlatformDescriptionFromString "bench: Miscellaneous.PartiBench @ sysbus 0x50000000 { IRQ -> nvic@62 }"
//   sysbus.bench LogPath / MarksPath / Plan / *Addr (symbols of the built ELF) / Watch
//   sysbus.bench Install        (hooks, watchpoints, MODEL line, first event)
//   emulation RunFor ...
//   sysbus.bench Finish
//
// What the bench observes without the firmware's help: the hook at ps_plugin_run (orders in the
// box at R0, CONTROL.nPRIV, the running thread), the hook at k_sys_fatal_error_handler (reason
// R0, MMFAR, thread) and write watchpoints on three words. docs/TRUSTED.md lists the registers.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class PartiBench : IDoubleWordPeripheral, IKnownSize
    {
        private class Ev
        {
            public long T;
            public int Seq;
            public string Kind;     // job | stamp | end
            public Job Job;
        }

        private class Job
        {
            // id, kind, temp, setp, c0, c1, sleep_us, value: the words of struct ps_orders
            public readonly uint[] Orders = new uint[8];
            public bool Release;
        }

        public PartiBench(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "bench", 1000,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
            Watch = true;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size { get { return 0x100; } }

        public string LogPath { get; set; }
        public string MarksPath { get; set; }
        public bool Watch { get; set; }
        public ulong ScratchAddr { get; set; }
        public ulong NeighAddr { get; set; }
        public ulong FarAddr { get; set; }
        public ulong BelowAddr { get; set; }
        public ulong RunAddr { get; set; }
        public ulong FaultAddr { get; set; }
        public ulong CurrentAddr { get; set; }

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                Load(value);
            }
        }

        public void Reset() { }

        public void Install()
        {
            if(events.Count == 0 || RunAddr == 0 || FaultAddr == 0 || CurrentAddr == 0 || ScratchAddr == 0)
            {
                Console.WriteLine("PARTI BENCH ERROR: plan or addresses missing");
                return;
            }
            log = new StreamWriter(LogPath, false, new UTF8Encoding(false)) { AutoFlush = true };
            marks = new StreamWriter(MarksPath, false, new UTF8Encoding(false)) { AutoFlush = true };
            cpu = machine.SystemBus.GetCPUs().OfType<CortexM>().First();
            cpu.AddHook(RunAddr, OnRun);
            cpu.AddHook(FaultAddr, OnFault);
            if(Watch)
            {
                AddWatch("neigh", NeighAddr);
                AddWatch("far", FarAddr);
                AddWatch("below", BelowAddr);
            }
            Log(0, "MODEL partisafe 1 level=" + level + " seed=" + seed);
            Arm();
        }

        public void Finish()
        {
            if(log != null)
            {
                log.Flush();
                marks.Flush();
                Console.WriteLine("PARTI_BENCH_FINISHED ended=" + ended + " watch=" + Watch);
            }
        }

        // ---- the three instruments ---------------------------------------------------------------

        private void AddWatch(string name, ulong address)
        {
            const SysbusAccessWidth every = SysbusAccessWidth.Byte | SysbusAccessWidth.Word
                | SysbusAccessWidth.DoubleWord | SysbusAccessWidth.QuadWord;
            // a watchpoint fires for an access that starts at exactly its address
            for(var i = 0u; i < 4; i++)
            {
                machine.SystemBus.AddWatchpointHook(address + i, every, Access.Write, (c, a, w, v) =>
                {
                    if(armed && !ownWrite)
                    {
                        Sync();
                        Log(Now(), "TOUCH " + name);
                    }
                });
            }
        }

        private void OnRun(ICpuSupportingGdb c, ulong address)
        {
            try
            {
                Sync();
                var box = (ulong)cpu.GetRegister(0).RawValue;
                var id = machine.SystemBus.ReadDoubleWord(box);
                var kind = machine.SystemBus.ReadDoubleWord(box + 4);
                var npriv = (ulong)cpu.Control.RawValue & 1;
                Log(Now(), "RUN id=" + id + " kind=" + KindName(kind) + " npriv=" + npriv
                    + " tid=" + Hex(machine.SystemBus.ReadDoubleWord(CurrentAddr)));
                // the supervisor's secret is whole again for whatever this job reads
                PutSecret();
            }
            catch(Exception e)
            {
                Console.WriteLine("PARTI BENCH ERROR: run hook " + e.Message);
            }
        }

        private void OnFault(ICpuSupportingGdb c, ulong address)
        {
            try
            {
                Sync();
                var reason = (uint)cpu.GetRegister(0).RawValue;
                var mmfar = (reason >= 16 && reason <= 21) ? cpu.MemoryFaultAddress : 0u;
                Log(Now(), "FAULT reason=" + Hex(reason) + " addr=" + Hex(mmfar)
                    + " tid=" + Hex(machine.SystemBus.ReadDoubleWord(CurrentAddr)));
            }
            catch(Exception e)
            {
                Console.WriteLine("PARTI BENCH ERROR: fault hook " + e.Message);
            }
        }

        private void PutSecret()
        {
            ownWrite = true;
            machine.SystemBus.WriteDoubleWord(NeighAddr, secret);
            ownWrite = false;
        }

        // ---- registers ----------------------------------------------------------------------------

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0x10)
            {
                return mailbox.Count > 0 ? mailbox.Peek().Orders[0] : 0;
            }
            if(mailbox.Count == 0)
            {
                return 0;
            }
            if(offset == 0x14)
            {
                return mailbox.Peek().Release ? 1u : 0u;
            }
            if(offset >= 0x20 && offset < 0x40)
            {
                return mailbox.Peek().Orders[(offset - 0x20) / 4];
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Sync();
            switch(offset)
            {
            case 0x00:
                Log(Now(), "HEART");
                break;
            case 0x08:
                Log(Now(), "VALVE v=" + unchecked((int)value).ToString(CultureInfo.InvariantCulture));
                break;
            case 0x40:
                if(mailbox.Count > 0 && mailbox.Peek().Orders[0] == value)
                {
                    mailbox.Dequeue();
                }
                IRQ.Set(mailbox.Count > 0);
                break;
            case 0x50: ans[0] = value; break;
            case 0x54: ans[1] = value; break;
            case 0x58: ans[2] = value; break;
            case 0x5C: ans[3] = value; break;
            case 0x60: ans[4] = value; break;
            case 0x64: ans[5] = value; break;
            case 0x68:
                Answer();
                break;
            case 0x70:
                PutSecret();
                armed = true;
                break;
            case 0x74:
                Log(Now(), "STOLEN");
                break;
            case 0x78:
                if(marks != null)
                {
                    marks.WriteLine(Now() + " " + (value >> 24) + " " + (value & 0xFFFFFF));
                }
                break;
            }
        }

        private void Answer()
        {
            var t = Now();
            var st = ans[1] < Statuses.Length ? Statuses[ans[1]] : "st" + ans[1];
            var kind = st != "FAULT" ? "-" : (ans[3] < Kinds.Length ? Kinds[ans[3]] : "kind" + ans[3]);
            Log(t, "ANS id=" + ans[0] + " st=" + st + " cmd=" + unchecked((int)ans[2])
                + " kind=" + kind + " addr=" + Hex(ans[4]) + " tid=" + Hex(ans[5]));
            Log(t, "PEEK id=" + ans[0] + " w=" + Hex(machine.SystemBus.ReadDoubleWord(ScratchAddr + PeekOffset)));
        }

        // ---- the plan -----------------------------------------------------------------------------

        private void Load(string path)
        {
            events.Clear();
            var seq = 0;
            long end = 0;
            foreach(var row in File.ReadAllLines(path))
            {
                var w = row.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                if(w.Length == 0)
                {
                    continue;
                }
                switch(w[0])
                {
                case "level": level = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "seed": seed = long.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "secret": secret = uint.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "end": end = long.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "job":
                    // job id at kind temp setp c0 c1 sleep value release
                    var j = new Job();
                    j.Orders[0] = uint.Parse(w[1], CultureInfo.InvariantCulture);
                    for(var i = 1; i < 8; i++)
                    {
                        j.Orders[i] = unchecked((uint)int.Parse(w[i + 2], CultureInfo.InvariantCulture));
                    }
                    j.Release = w[10] == "1";
                    events.Add(new Ev { T = long.Parse(w[2], CultureInfo.InvariantCulture), Seq = seq++, Kind = "job", Job = j });
                    break;
                }
            }
            for(var t = StampUs; t <= end; t += StampUs)
            {
                events.Add(new Ev { T = t, Seq = seq++, Kind = "stamp" });
            }
            events.Add(new Ev { T = end, Seq = seq++, Kind = "end" });
            events.Sort((a, b) => a.T != b.T ? a.T.CompareTo(b.T) : a.Seq.CompareTo(b.Seq));
            next = 0;
        }

        private void Arm()
        {
            if(ended || next >= events.Count)
            {
                return;
            }
            var delay = Math.Max(1, events[next].T - Now());
            timer.Enabled = false;
            timer.Limit = (ulong)delay;
            timer.Value = 0;
            timer.Enabled = true;
        }

        private void OnTimer()
        {
            var limit = Now();
            while(next < events.Count && events[next].T <= limit)
            {
                Apply(events[next++]);
            }
            if(ended)
            {
                timer.Enabled = false;
                return;
            }
            Arm();
        }

        private void Apply(Ev e)
        {
            // planned times: the validator matches JOB lines to the plan exactly
            switch(e.Kind)
            {
            case "job":
                Log(e.T, "JOB id=" + e.Job.Orders[0] + " kind=" + KindName(e.Job.Orders[1]));
                mailbox.Enqueue(e.Job);
                IRQ.Set(true);
                break;
            case "stamp":
                Log(e.T, "STAMP");
                break;
            case "end":
                Log(e.T, "END");
                ended = true;
                break;
            }
        }

        // ---- helpers ------------------------------------------------------------------------------

        private void Sync()
        {
            if(cpu != null)
            {
                cpu.SyncTime();
            }
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private void Log(long t, string text)
        {
            if(log != null && !ended)
            {
                log.Write(t.ToString(CultureInfo.InvariantCulture));
                log.Write(" ");
                log.WriteLine(text);
            }
        }

        private static string Hex(ulong v)
        {
            return "0x" + v.ToString("x", CultureInfo.InvariantCulture);
        }

        private static string KindName(uint code)
        {
            return code < JobKinds.Length ? JobKinds[code] : "kind" + code;
        }

        private static readonly string[] JobKinds = { "honest", "wr_neigh", "rd_neigh", "wr_far",
            "wr_stack", "wr_valve", "kobj", "hang", "late", "range", "toctou", "release" };
        private static readonly string[] Statuses = { "OK", "FAULT", "TIMEOUT", "REJECT", "QUAR" };
        private static readonly string[] Kinds = { "MEMORY", "OBJECT", "STACK", "OTHER" };
        private const long StampUs = 100000;
        private const ulong PeekOffset = 40;

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly List<Ev> events = new List<Ev>();
        private readonly Queue<Job> mailbox = new Queue<Job>();
        private readonly uint[] ans = new uint[6];
        private StreamWriter log, marks;
        private CortexM cpu;
        private string planPath;
        private int next, level;
        private long seed;
        private uint secret;
        private bool armed, ownWrite, ended;
    }
}
