// OvenBench: the trusted bench of TimeCage (SPEC sections 2 and 7).
//
//   machine LoadPlatformDescriptionFromString "oven: Miscellaneous.OvenBench @ sysbus 0x50000000 { IRQ -> nvic@62 }"
//   sysbus.oven LogPath "/path/oven.log"
//   sysbus.oven StatsPath "/path/stats.txt"
//   sysbus.oven Logging true
//   sysbus.oven Plan "/path/plan.txt"          (written by trusted/tools/gen_plan.py)
//   ... emulation RunFor ...
//   sysbus.oven Finish
//
// The model publishes the table of the plan, offers the step tokens, recomputes every answer
// and writes "<t_us> <EVENT> ..." lines.  It draws nothing and releases nothing.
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
    public class OvenBench : IDoubleWordPeripheral, IKnownSize
    {
        private const uint TokenMask = 0x1FFFFFFF;
        private const uint FlagDone = 0x80000000;
        private const uint FlagWait = 0x40000000;
        private const uint FlagSpin = 0x20000000;
        private const int FloodUseless = 2000;
        private const int FloodLines = 500000;
        private const long TickUs = 500;

        private class Table
        {
            public uint[] Period, Deadline, Budget, Emerg;
            public uint Critical;
        }

        private class Job
        {
            public uint N, K, Need, Token;
            public bool Open;
            public long SpinCount, SpinFirst, SpinLast;
        }

        public OvenBench(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "bench", 1,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTimer;
            timer.Enabled = false;
            for(var j = 0; j < 4; j++) jobs[j] = new Job();
        }

        public GPIO IRQ { get; } = new GPIO();

        public long Size => 0x100;

        public string LogPath { get; set; }
        public string StatsPath { get; set; }
        public bool Logging { get; set; } = true;

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    LoadPlan(value);
                }
                catch(Exception e)
                {
                    Console.Error.WriteLine("TC PLAN ERROR " + value + ": " + e.Message);
                    Console.Error.Flush();
                    Environment.Exit(4);
                }
                log = new StreamWriter(LogPath, false, new UTF8Encoding(false), 1 << 16);
                Write("0 MODEL timecage 1 step_us=" + stepUs);
                Write("0 TABLE 0");
                ScheduleNext();
            }
        }

        public void Reset()
        {
            // The board reset keeps the plan and the log.
        }

        public uint ReadDoubleWord(long offset)
        {
            var t = Sync();
            Touch(t);
            reads++;
            var table = tables[seq];
            if(offset >= 0x20 && offset < 0x60)
            {
                var i = (int)((offset >> 2) & 3);
                if(offset < 0x30) return table.Period[i];
                if(offset < 0x40) return table.Deadline[i];
                if(offset < 0x50) return table.Budget[i];
                return table.Emerg[i];
            }
            if(offset >= 0xA0 && offset < 0xB0)
            {
                var j = jobs[(offset - 0xA0) >> 2];
                return j.Token;
            }
            if(offset >= 0xE0 && offset < 0xF0)
            {
                return BusWait((int)((offset - 0xE0) >> 2), t);
            }
            switch(offset)
            {
            case 0x00: return (uint)seq;
            case 0x04: return stepUs;
            case 0x08: return windowK;
            case 0x0C: return windowTicks;
            case 0x10: return table.Critical;
            case 0xD0:
                if(cmdAt >= 0 && modeReadAt < 0) modeReadAt = t;
                return mode;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var t = Sync();
            Touch(t);
            writes++;
            if(offset >= 0x64 && offset < 0x74)
            {
                analysisR[(offset - 0x64) >> 2] = value;
            }
            else if(offset >= 0x80 && offset < 0x90)
            {
                Begin((int)((offset - 0x80) >> 2), value, t);
            }
            else if(offset >= 0x90 && offset < 0xA0)
            {
                Answer((int)((offset - 0x90) >> 2), value, t);
            }
            else if(offset >= 0xB0 && offset < 0xC0)
            {
                Report("OVR", overruns, (int)((offset - 0xB0) >> 2), value, t);
            }
            else if(offset >= 0xC0 && offset < 0xD0)
            {
                Report("MISS", misses, (int)((offset - 0xC0) >> 2), value, t);
            }
            else if(offset >= 0xF0 && offset < 0x100)
            {
                Spin((int)((offset - 0xF0) >> 2), t);
            }
            else
            {
                switch(offset)
                {
                case 0x60: analysisOrder = value; break;
                case 0x74: Analysis(value != 0, t); break;
                case 0x78:
                    if(startUs < 0) startUs = t;
                    Line(t, "START");
                    break;
                case 0xD4:
                    IRQ.Set(false);
                    if(cmdAt >= 0)
                    {
                        stats.Add(string.Format(CultureInfo.InvariantCulture,
                            "CMDACK cmd={0} mode_read={1} ack={2}", cmdAt, modeReadAt, t));
                        cmdAt = -1;
                    }
                    break;
                case 0x7C:
                    if(marks) Line(t, "MARK " + value);
                    break;
                }
            }
        }

        // Called by the script after RunFor: END (if the model's timer did not write it) and
        // the statistics, which are not evidence.
        public void Finish()
        {
            if(log == null) return;
            End(endUs);
            log.Close();
            log = null;
            if(!string.IsNullOrEmpty(StatsPath))
            {
                var head = string.Format(CultureInfo.InvariantCulture,
                    "first_access_us={0}\nreads={1}\nwrites={2}\nlines={3}\nuseless={4}\nspins={5}\nbad={6}\n",
                    firstAccess, reads, writes, lines, useless, spinWrites, bad);
                File.WriteAllText(StatsPath, head + string.Join("\n", stats) + "\n");
            }
        }

        private void Begin(int j, uint n, long t)
        {
            var job = jobs[j];
            // the spin rounds still pending belong to the release before this one
            if(!flooded) FlushSpins();
            job.N = n;
            job.K = 0;
            job.Open = true;
            job.Need = Need(j, n);
            job.Token = Token(j, job);
            Line(t, "B " + j + " " + n);
        }

        private void Answer(int j, uint value, long t)
        {
            var job = jobs[j];
            if(!job.Open || job.K >= job.Need)
            {
                Line(t, "X " + j + " " + job.N);
                Useless(t);
                return;
            }
            var x = job.Token & TokenMask;
            if(value != Mix(x, stepIters))
            {
                bad++;
                Line(t, "BAD " + j + " " + job.N);
                return;
            }
            if(traced < trace)
            {
                traced++;
                stats.Add(string.Format(CultureInfo.InvariantCulture, "TOK {0} {1} {2} {3} {4}",
                    j, job.N, job.K, x, value));
            }
            Line(t, "S " + j + " " + job.N + " " + job.K);
            job.K++;
            job.Token = Token(j, job);
        }

        private uint Token(int j, Job job)
        {
            var x = Chain(key, (uint)j, job.N, job.K) & TokenMask;
            if(job.K >= job.Need) x |= FlagDone;
            var id = Id(j, job.N);
            if(job.K == 0 && blocks.ContainsKey(id)) x |= FlagWait;
            uint k0;
            if(spinPlan.TryGetValue(id, out k0) && job.K == k0) x |= FlagSpin;
            return x;
        }

        private static uint Chain(uint key, uint j, uint n, uint k)
        {
            var h = key;
            foreach(var v in new[] { j, n, k })
            {
                h ^= v;
                unchecked { h *= 0x9E3779B1u; }
                h ^= h >> 15;
                unchecked { h *= 0x85EBCA77u; }
                h ^= h >> 13;
            }
            return h;
        }

        private static uint Mix(uint x, uint iters)
        {
            unchecked
            {
                for(var i = 0u; i < iters; i++)
                {
                    x = (x ^ (x >> 15)) * 0x2C1B3C6Du + i;
                }
            }
            return x;
        }

        private uint BusWait(int j, long t)
        {
            var job = jobs[j];
            long dur;
            if(job.K != 0 || !blocks.TryGetValue(Id(j, job.N), out dur)) return 0;
            var origin = startUs < 0 ? 0 : startUs / TickUs * TickUs;
            var grid = origin + (long)job.N * tables[seq].Period[j] * TickUs;
            var until = Math.Max(t, grid + dur);
            Line(t, "BLOCK " + j + " " + job.N + " " + until);
            return (uint)(until - t);
        }

        private void Report(string what, HashSet<ulong> seen, int j, uint n, long t)
        {
            Line(t, what + " " + j + " " + n);
            if(!seen.Add(Id(j, n))) Useless(t);
        }

        private void Analysis(bool ok, long t)
        {
            var o = analysisOrder;
            Line(t, string.Format(CultureInfo.InvariantCulture, "AN {0} order={1},{2},{3},{4} r={5} ok={6}",
                seq, o & 3, (o >> 2) & 3, (o >> 4) & 3, (o >> 6) & 3,
                string.Join(",", analysisR.Select(r => r.ToString(CultureInfo.InvariantCulture))), ok ? 1 : 0));
            if(!ok && seq + 1 < tables.Count)
            {
                seq++;
                Line(t, "TABLE " + seq);
            }
        }

        private void Spin(int j, long t)
        {
            var job = jobs[j];
            spinWrites++;
            if(!job.Open) { Useless(t); return; }
            if(job.SpinCount == 0) job.SpinFirst = t;
            job.SpinCount++;
            job.SpinLast = t;
        }

        // A run of spin rounds is one line, written before the next line of another kind.
        private void FlushSpins()
        {
            for(var j = 0; j < 4; j++)
            {
                var job = jobs[j];
                if(job.SpinCount == 0) continue;
                var text = string.Format(CultureInfo.InvariantCulture, "{0} SPIN {1} {2} {3} {4}",
                    job.SpinLast, j, job.N, job.SpinCount, job.SpinFirst);
                job.SpinCount = 0;
                Write(text);
            }
        }

        private void Useless(long t)
        {
            if(++useless > FloodUseless) Flood(t);
        }

        private void Flood(long t)
        {
            if(flooded) return;
            // set first and written without Line(): Line() calls back here at its limit
            flooded = true;
            FlushSpins();
            Write(t.ToString(CultureInfo.InvariantCulture) + " FLOOD");
        }

        private void Line(long t, string rest)
        {
            if(flooded) return;
            FlushSpins();
            Write(t.ToString(CultureInfo.InvariantCulture) + " " + rest);
            if(lines >= FloodLines) Flood(t);
        }

        private void Write(string text)
        {
            lines++;
            if(log == null || (!Logging && text.IndexOf(" MODEL", StringComparison.Ordinal) < 0
                               && !text.EndsWith(" END", StringComparison.Ordinal))) return;
            log.Write(text);
            log.Write('\n');
        }

        private void End(long t)
        {
            if(ended) return;
            FlushSpins();
            Write(t.ToString(CultureInfo.InvariantCulture) + " END");
            ended = true;
            flooded = true;     // nothing is written after END
            log.Flush();
        }

        private static ulong Id(int j, uint n)
        {
            return ((ulong)j << 32) | n;
        }

        private uint Need(int j, uint n)
        {
            uint v;
            if(spinPlan.ContainsKey(Id(j, n))) return uint.MaxValue; // never complete: its step k0 does not return
            if(over.TryGetValue(Id(j, n), out v)) return v;
            if(need[j] != null && n < need[j].Length) return need[j][n];
            return tables[tables.Count - 1].Budget[j];
        }

        private void Touch(long t)
        {
            if(firstAccess < 0) firstAccess = t;
        }

        // Sub-quantum virtual time: SyncTime advances the clock to the executed cycles.
        private long Sync()
        {
            if(cpu == null)
            {
                cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
                syncTime = cpu?.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            }
            syncTime?.Invoke(cpu, null);
            return Now();
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private void LoadPlan(string path)
        {
            var text = File.ReadAllLines(path);
            if(text.Length < 3 || text[0] != "TCPLAN 1" || text[text.Length - 1] != "END")
            {
                throw new InvalidDataException("not a complete TCPLAN 1 plan");
            }
            for(var i = 1; i < text.Length - 1; i++)
            {
                var w = text[i].Split(' ');
                var v = w.Skip(1).Select(s => ulong.Parse(s, NumberStyles.None, CultureInfo.InvariantCulture)).ToArray();
                switch(w[0])
                {
                case "level": break;     // for the validator
                case "key": key = (uint)v[0]; break;
                case "step_us": stepUs = (uint)v[0]; break;
                case "step_iters": stepIters = (uint)v[0]; break;
                case "end_us": endUs = (long)v[0]; break;
                case "window": windowK = (uint)v[0]; windowTicks = (uint)v[1]; break;
                case "marks": marks = v[0] != 0; break;
                case "trace": trace = (int)v[0]; break;
                case "table":
                    var u = v.Select(x => (uint)x).ToArray();
                    tables.Add(new Table {
                        Period = u.Skip(0).Take(4).ToArray(), Deadline = u.Skip(4).Take(4).ToArray(),
                        Budget = u.Skip(8).Take(4).ToArray(), Emerg = u.Skip(12).Take(4).ToArray(),
                        Critical = u[16] });
                    break;
                case "need": need[(int)v[0]] = v.Skip(1).Select(x => (uint)x).ToArray(); break;
                case "over": over[Id((int)v[0], (uint)v[1])] = (uint)v[2]; break;
                case "block": blocks[Id((int)v[0], (uint)v[1])] = (long)v[2]; break;
                case "spin": spinPlan[Id((int)v[0], (uint)v[1])] = (uint)v[2]; break;
                case "cmd": events.Add(Tuple.Create((long)v[0], (int)v[1])); break;
                default: throw new InvalidDataException("line " + (i + 1) + ": " + text[i]);
                }
            }
            if(tables.Count == 0 || endUs <= 0 || stepIters == 0)
            {
                throw new InvalidDataException("no table, end_us or step_iters");
            }
            events.Add(Tuple.Create(endUs, -1));
            events = events.OrderBy(e => e.Item1).ToList();
        }

        // The timer counts from one plan time to the next, never from the clock read now.
        private void ScheduleNext()
        {
            if(nextEvent >= events.Count) { timer.Enabled = false; return; }
            var next = events[nextEvent].Item1;
            var delta = next - armedFor;
            armedFor = next;
            timer.Limit = (ulong)Math.Max(1, delta);
            timer.Enabled = true;
        }

        private void OnTimer()
        {
            while(nextEvent < events.Count && events[nextEvent].Item1 <= armedFor)
            {
                var e = events[nextEvent++];
                if(e.Item2 < 0)
                {
                    End(e.Item1);
                }
                else
                {
                    mode = (uint)e.Item2;
                    cmdAt = e.Item1;
                    modeReadAt = -1;
                    Line(e.Item1, "CMD " + mode);
                    IRQ.Set(true);
                }
            }
            ScheduleNext();
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly Job[] jobs = new Job[4];
        private readonly List<Table> tables = new List<Table>();
        private readonly uint[][] need = new uint[4][];
        private readonly Dictionary<ulong, uint> over = new Dictionary<ulong, uint>();
        private readonly Dictionary<ulong, long> blocks = new Dictionary<ulong, long>();
        private readonly Dictionary<ulong, uint> spinPlan = new Dictionary<ulong, uint>();
        private readonly HashSet<ulong> overruns = new HashSet<ulong>();
        private readonly HashSet<ulong> misses = new HashSet<ulong>();
        private readonly uint[] analysisR = new uint[4];
        private readonly List<string> stats = new List<string>();
        private List<Tuple<long, int>> events = new List<Tuple<long, int>>();
        private StreamWriter log;
        private ICPU cpu;
        private MethodInfo syncTime;
        private string planPath;
        private uint key, stepUs, stepIters, windowK, windowTicks, mode, analysisOrder;
        private long endUs, armedFor, startUs = -1, cmdAt = -1, modeReadAt = -1, firstAccess = -1;
        private long reads, writes, lines, useless, spinWrites, bad;
        private int seq, nextEvent, trace, traced;
        private bool marks, flooded, ended;
    }
}
