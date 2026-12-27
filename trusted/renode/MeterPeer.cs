// MeterPeer: the trusted peer of the quiet meter logger (SPEC sections 2, 4 and 5).
//
//   machine LoadPlatformDescriptionFromString "peer: Miscellaneous.MeterPeer @ sysbus 0x50000000 { IRQ -> nvic@62 }"
//   sysbus.peer LogPath "/path/peer.log"
//   sysbus.peer Plan "/path/plan.txt"          (written by trusted/tools/gen_plan.py)
//   ... emulation RunFor ...
//   sysbus.peer Finish
//
// Registers (32 bit): 0x00 PERIOD_MS (R), 0x04 START (W), 0x08 PULSES (R, reading clears and
// lowers the line), 0x0C TEMP (R, next drawn value), 0x10 MARK (W, only in a plan with
// "marks 1", for the probes).
//
// The peer draws nothing: every stimulus is in the plan. It sends the request bytes, raises
// the pulses, samples the CPU's executed instructions every 100 ms and writes
// "<t_us> <KIND> ..." lines. With "marks 1" every line also ends in "instr=<count>".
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
    public class MeterPeer : IDoubleWordPeripheral, IKnownSize
    {
        private const int PendingMax = 15;
        private const long SampleUs = 100000;
        private const int AnswerLength = 11;
        private const long FrameGapUs = 500;

        // The order of events of one time.
        private enum Kind { Edge, Byte, Snap, Window, Sample, End }

        private class Ev
        {
            public long At;
            public Kind Kind;
            public int Seq;
            public byte Value;
            public string Text;
        }

        public MeterPeer(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "peer", 1,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTimer;
            timer.Enabled = false;
        }

        public GPIO IRQ { get; } = new GPIO();

        public long Size => 0x100;

        public string LogPath { get; set; }

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    LoadPlan(value);
                    Attach();
                }
                catch(Exception e)
                {
                    Console.Error.WriteLine("METER PLAN ERROR " + value + ": " + e.Message);
                    Console.Error.Flush();
                    Environment.Exit(4);
                }
                log = new StreamWriter(LogPath, false, new UTF8Encoding(false)) { AutoFlush = true };
                Write("0 MODEL tickless 1 level=" + level + " period_ms=" + periodMs);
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
            switch(offset)
            {
            case 0x00:
                Line(t, "PERRD ms=" + periodMs);
                return (uint)periodMs;
            case 0x08:
                var n = pending;
                pending = 0;
                IRQ.Set(false);
                Line(t, "PRD n=" + n);
                return (uint)n;
            case 0x0C:
                var v = temps.Count > 0 ? temps[tempNext++ % temps.Count] : 0;
                Line(t, "TEMPRD v=" + v);
                return unchecked((uint)v);
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            var t = Sync();
            if(offset == 0x04)
            {
                Line(t, "START");
            }
            else if(offset == 0x10 && marks)
            {
                Line(t, "MARK v=" + value);
            }
        }

        // Called by the script after RunFor. The console line is the script's marker.
        public void Finish()
        {
            if(log == null) return;
            FlushAnswer();
            log.Close();
            log = null;
            Console.WriteLine("METER_PEER_FINISHED ended=" + ended);
        }

        private void Attach()
        {
            cpu = machine.SystemBus.GetCPUs().First();
            syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            instructions = cpu.GetType().GetProperty("ExecutedInstructions");
            if(instructions == null) throw new InvalidDataException("the CPU has no ExecutedInstructions");
            IUART found;
            if(!machine.TryGetByName("sysbus.usart2", out found))
            {
                throw new InvalidDataException("no sysbus.usart2");
            }
            uart = found;
            uart.CharReceived += OnChar;
        }

        private void OnChar(byte b)
        {
            var t = Sync();
            if(answer.Count > 0 && t - answerLast > FrameGapUs) FlushAnswer();
            if(answer.Count == 0)
            {
                answerAt = t;
                answerInstr = Count();
            }
            answer.Add(b);
            answerLast = t;
            if(answer.Count == AnswerLength) FlushAnswer();
        }

        private void FlushAnswer()
        {
            if(answer.Count == 0) return;
            var hex = string.Concat(answer.Select(x => x.ToString("x2", CultureInfo.InvariantCulture)));
            answer.Clear();
            Write(answerAt + " ANS b=" + hex + (marks ? " instr=" + answerInstr : ""));
        }

        private void LoadPlan(string path)
        {
            var text = File.ReadAllLines(path);
            if(text.Length < 3 || text[0] != "METERPLAN 1" || text[text.Length - 1] != "END")
            {
                throw new InvalidDataException("not a complete METERPLAN 1 plan");
            }
            var endUs = 0L;
            for(var i = 1; i < text.Length - 1; i++)
            {
                var w = text[i].Split(' ');
                switch(w[0])
                {
                case "level": level = (int)Number(w[1]); break;
                case "period_ms": periodMs = (int)Number(w[1]); break;
                case "end_us": endUs = Number(w[1]); break;
                case "cap": cap = (ulong)Number(w[1]); break;
                case "halt": halt = Number(w[1]) != 0; break;
                case "marks": marks = Number(w[1]) != 0; break;
                case "temp":
                    temps.AddRange(w.Skip(1).Select(x => int.Parse(x, CultureInfo.InvariantCulture)));
                    break;
                case "edge": Add(Number(w[1]), Kind.Edge, null); break;
                case "req":     // req i t b0..b6: the last byte at t, 87 us apart
                    var n = w.Length - 3;
                    for(var k = 0; k < n; k++)
                    {
                        var at = Number(w[2]) - (n - 1 - k) * 87;
                        var b = byte.Parse(w[3 + k], NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                        Add(at, Kind.Byte, "REQ i=" + w[1] + " k=" + k + " b=" + w[3 + k], b);
                    }
                    break;
                case "byte":
                    Add(Number(w[1]), Kind.Byte, "BYTE b=" + w[2],
                        byte.Parse(w[2], NumberStyles.HexNumber, CultureInfo.InvariantCulture));
                    break;
                case "snap": Add(Number(w[1]), Kind.Snap, "SNAP"); break;
                case "win":
                    Add(Number(w[2]), Kind.Window, "WIN " + w[1] + " open");
                    Add(Number(w[3]), Kind.Window, "WIN " + w[1] + " close");
                    break;
                case "bwin":
                    Add(Number(w[2]), Kind.Window, "BWIN " + w[1] + " open|" + w[4]);
                    Add(Number(w[3]), Kind.Window, "BWIN " + w[1] + " close|" + w[4]);
                    break;
                default: throw new InvalidDataException("line " + (i + 1) + ": " + text[i]);
                }
            }
            if(endUs <= 0 || periodMs <= 0 || cap == 0) throw new InvalidDataException("no end_us, period_ms or cap");
            for(var at = SampleUs; at <= endUs; at += SampleUs) Add(at, Kind.Sample, null);
            Add(endUs, Kind.End, null);
            events = events.OrderBy(e => e.At).ThenBy(e => e.Kind).ThenBy(e => e.Seq).ToList();
        }

        private static long Number(string s)
        {
            return long.Parse(s, NumberStyles.None, CultureInfo.InvariantCulture);
        }

        private void Add(long at, Kind kind, string text, byte value = 0)
        {
            events.Add(new Ev { At = at, Kind = kind, Text = text, Value = value, Seq = events.Count });
        }

        // The timer counts from one plan time to the next, never from the clock read now.
        private void ScheduleNext()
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
            while(next < events.Count && events[next].At <= armedFor)
            {
                Fire(events[next++]);
            }
            ScheduleNext();
        }

        private void Fire(Ev e)
        {
            if(ended) return;
            var t = Sync();
            switch(e.Kind)
            {
            case Kind.Edge:
                Line(t, "EDGE");
                if(pending < PendingMax) pending++;
                else Line(t, "OVF");
                IRQ.Set(true);
                break;
            case Kind.Byte:
                Line(t, e.Text);
                uart.WriteChar(e.Value);
                break;
            case Kind.Snap:
                Write(t + " SNAP instr=" + Count());
                break;
            case Kind.Window:
                var part = e.Text.Split('|');
                Write(t + " " + part[0] + " instr=" + Count() + (part.Length > 1 ? " edges=" + part[1] : ""));
                break;
            case Kind.Sample:
                var now = Count();
                if(!cut && now - previous > cap)
                {
                    cut = true;
                    var delta = now - previous;
                    Line(t, "CUT instr=" + delta + " cap=" + cap + " reason=busy:" + delta
                        + "_instructions_in_" + SampleUs + "_us");
                    if(halt) cpu.IsHalted = true;
                }
                previous = now;
                Write(t + " SAMPLE instr=" + now);
                break;
            case Kind.End:
                FlushAnswer();
                Write(t + " END");
                ended = true;
                break;
            }
        }

        private void Line(long t, string rest)
        {
            Write(t + " " + rest + (marks ? " instr=" + Count() : ""));
        }

        // END is the last line of the log.
        private void Write(string line)
        {
            if(log == null || ended) return;
            log.Write(line);
            log.Write('\n');
        }

        private ulong Count()
        {
            return Convert.ToUInt64(instructions.GetValue(cpu, null), CultureInfo.InvariantCulture);
        }

        // Sub-quantum virtual time: SyncTime advances the clock to the executed cycles.
        private long Sync()
        {
            // a halted CPU has nothing to sync, and Renode logs an error when asked
            if(!cpu.IsHalted) syncTime?.Invoke(cpu, null);
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly List<int> temps = new List<int>();
        private readonly List<byte> answer = new List<byte>();
        private List<Ev> events = new List<Ev>();
        private StreamWriter log;
        private ICPU cpu;
        private IUART uart;
        private MethodInfo syncTime;
        private PropertyInfo instructions;
        private string planPath;
        private int level = 1, periodMs, pending, tempNext, next;
        private long armedFor, answerAt, answerLast;
        private ulong cap = 2000000;
        private ulong previous, answerInstr;
        private bool halt = true, marks, cut, ended;
    }
}
