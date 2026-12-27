// SignalHead: the trusted signal head of one UndaVerde intersection (build step 1).
//
// Eight lamp outputs arrive on IGPIOReceiver inputs 0..7 (MAIN_R, MAIN_Y, MAIN_G,
// CROSS_R, CROSS_Y, CROSS_G, PED_R, PED_G).  The model drives the pedestrian button
// with contact bounce, the lamp-fault feedback line and two strap pins through
// GPIO output properties connected to the board GPIO inputs by the platform
// description:
//
//   machine LoadPlatformDescriptionFromString "sh: Miscellaneous.SignalHead @ sysbus 0x50000000 { button -> gpioPortC@0; fault -> gpioPortC@1; strap0 -> gpioPortC@2; strap1 -> gpioPortC@3 }"
//   machine LoadPlatformDescriptionFromString "gpioPortB: { 0 -> sh@0; 1 -> sh@1; 2 -> sh@2; 3 -> sh@3; 4 -> sh@4; 5 -> sh@5; 6 -> sh@6; 7 -> sh@7 }"
//   sysbus.sh LogPath "/path/lamps0.log"
//   sysbus.sh IoLogPath "/path/io0.log"
//   sysbus.sh Plan "/path/plan0.txt"
//
// Every lamp edge is logged as "<t_us> <LAMP> <0|1>"; at power-on the all-red state
// is logged at t=0.  Inputs the model drives are logged in io.log as
// "<t_us> BTN <0|1>", "<t_us> FAULT_ASSERT", "<t_us> FAULT_CLEAR",
// "<t_us> STRAP0 <0|1>", "<t_us> STRAP1 <0|1>".  Finish() adds "<t_us> SYST_RVR <n>" to
// io.log and "<t_us> END" as the last line of both logs.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SignalHead : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        private static readonly string[] LampNames = {
            "MAIN_R", "MAIN_Y", "MAIN_G", "CROSS_R", "CROSS_Y", "CROSS_G", "PED_R", "PED_G"
        };

        private enum ActionKind { ButtonEdge, FaultAssert, FaultClear }

        private class Scheduled
        {
            public long AtUs;
            public long Seq;
            public ActionKind Kind;
            public bool Level;
        }

        private readonly IMachine machine;
        private readonly LimitTimer eventTimer;
        private readonly bool[] lampState = { true, false, false, true, false, false, true, false };
        private readonly List<Scheduled> queue = new List<Scheduled>();
        private StreamWriter lampWriter;
        private StreamWriter ioWriter;
        private int strap;
        private long seq;
        private ICPU cpu;
        private MethodInfo syncTime;

        public SignalHead(IMachine machine)
        {
            this.machine = machine;
            eventTimer = new LimitTimer(machine.ClockSource, 1000000, this, "event", 1,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            eventTimer.LimitReached += OnEvent;
            eventTimer.Enabled = false;
        }

        // GPIO output connections driven into board GPIO input pins.
        public GPIO button { get; } = new GPIO();
        public GPIO fault { get; } = new GPIO();
        public GPIO strap0 { get; } = new GPIO();
        public GPIO strap1 { get; } = new GPIO();

        public long Size => 0x100;

        public string LogPath
        {
            get { return lampPath; }
            set
            {
                lampPath = value;
                if(!string.IsNullOrEmpty(value))
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(value)));
                    lampWriter = new StreamWriter(value, false) { AutoFlush = true };
                    for(var i = 0; i < 8; i++)
                    {
                        lampWriter.Write("0 ");
                        lampWriter.Write(LampNames[i]);
                        lampWriter.WriteLine(lampState[i] ? " 1" : " 0");
                    }
                }
            }
        }

        public string IoLogPath
        {
            get { return ioPath; }
            set
            {
                ioPath = value;
                if(!string.IsNullOrEmpty(value))
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(value)));
                    ioWriter = new StreamWriter(value, false) { AutoFlush = true };
                }
            }
        }

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                if(!string.IsNullOrEmpty(value))
                {
                    LoadPlan(value);
                }
            }
        }

        private string lampPath;
        private string ioPath;
        private string planPath;

        public void Reset()
        {
            // The board reset does not erase the plan or the logs; the head holds its lamps.
        }

        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }

        public void OnGPIO(int number, bool value)
        {
            if(number < 0 || number >= 8)
            {
                return;
            }
            if(lampWriter == null)
            {
                return;
            }
            if(lampState[number] == value)
            {
                return;
            }
            lampState[number] = value;
            SyncProcessorTime();
            var t = NowUs();
            lampWriter.Write(t.ToString(CultureInfo.InvariantCulture));
            lampWriter.Write(' ');
            lampWriter.Write(LampNames[number]);
            lampWriter.WriteLine(value ? " 1" : " 0");
        }

        // The plan file (corridor.py plan): "UVHEAD 1", "strap N", "edge <t_us> <0|1>",
        // "fault_assert <t_us>", "fault_clear <t_us>", and "END" as the last line.  The model
        // draws nothing.  A plan that cannot be read ends the run: no default replaces it.
        private void LoadPlan(string path)
        {
            try
            {
                ParsePlan(File.ReadAllLines(path));
            }
            catch(Exception e)
            {
                Console.Error.WriteLine("UV PLAN ERROR " + path + ": " + e.Message);
                Console.Error.Flush();
                Environment.Exit(4);
            }
            DriveStrap(0, (strap & 1) != 0, true);
            DriveStrap(1, (strap & 2) != 0, true);
            button.Set(false);
            fault.Set(false);
            ScheduleNext();
        }

        private void ParsePlan(string[] lines)
        {
            if(lines.Length < 3 || lines[0] != "UVHEAD 1" || lines[lines.Length - 1] != "END")
            {
                throw new InvalidDataException("not a complete UVHEAD 1 plan");
            }
            var seenStrap = false;
            for(var i = 1; i < lines.Length - 1; i++)
            {
                var w = lines[i].Split(' ');
                if(w[0] == "strap" && w.Length == 2)
                {
                    strap = int.Parse(w[1], NumberStyles.None, CultureInfo.InvariantCulture);
                    seenStrap = true;
                }
                else if(w[0] == "edge" && w.Length == 3 && (w[2] == "0" || w[2] == "1"))
                {
                    Add(new Scheduled { AtUs = Time(w[1]), Kind = ActionKind.ButtonEdge, Level = w[2] == "1" });
                }
                else if(w[0] == "fault_assert" && w.Length == 2)
                {
                    Add(new Scheduled { AtUs = Time(w[1]), Kind = ActionKind.FaultAssert });
                }
                else if(w[0] == "fault_clear" && w.Length == 2)
                {
                    Add(new Scheduled { AtUs = Time(w[1]), Kind = ActionKind.FaultClear });
                }
                else
                {
                    throw new InvalidDataException("line " + (i + 1) + ": " + lines[i]);
                }
            }
            if(!seenStrap || strap > 3)
            {
                throw new InvalidDataException("no strap 0..3");
            }
        }

        private void DriveStrap(int which, bool value, bool log)
        {
            if(which == 0) strap0.Set(value); else strap1.Set(value);
            if(log && ioWriter != null)
            {
                var t = NowUs();
                ioWriter.Write(t.ToString(CultureInfo.InvariantCulture));
                ioWriter.Write(which == 0 ? " STRAP0 " : " STRAP1 ");
                ioWriter.WriteLine(value ? "1" : "0");
            }
        }

        private static long Time(string text)
        {
            return long.Parse(text, NumberStyles.None, CultureInfo.InvariantCulture);
        }

        // Called by the script after the last RunFor: the SysTick reload register of this
        // machine's NVIC (0xE000E014), then the end marker of both logs.
        public void Finish()
        {
            if(lampWriter == null || ioWriter == null)
            {
                return;
            }
            var reload = machine.SystemBus.ReadDoubleWord(0xE000E014, machine.SystemBus.GetCPUs().First());
            var t = NowUs().ToString(CultureInfo.InvariantCulture);
            ioWriter.WriteLine(t + " SYST_RVR " + reload.ToString(CultureInfo.InvariantCulture));
            ioWriter.WriteLine(t + " END");
            lampWriter.WriteLine(t + " END");
            ioWriter.Close();
            lampWriter.Close();
            ioWriter = null;
            lampWriter = null;
        }

        private void Add(Scheduled s)
        {
            s.Seq = seq++;
            queue.Add(s);
        }

        private void ScheduleNext()
        {
            if(queue.Count == 0) { eventTimer.Enabled = false; return; }
            Scheduled best = null;
            foreach(var s in queue)
            {
                if(best == null || s.AtUs < best.AtUs || (s.AtUs == best.AtUs && s.Seq < best.Seq)) best = s;
            }
            long now = NowUs();
            long delta = best.AtUs - now;
            if(delta < 1) delta = 1;
            eventTimer.Enabled = false;
            eventTimer.Limit = (ulong)delta;
            eventTimer.Value = 0;
            eventTimer.Enabled = true;
        }

        private void OnEvent()
        {
            if(queue.Count == 0) return;
            Scheduled best = null;
            foreach(var s in queue)
            {
                if(best == null || s.AtUs < best.AtUs || (s.AtUs == best.AtUs && s.Seq < best.Seq)) best = s;
            }
            // Fire every due action at this virtual instant, in schedule order.
            long now = NowUs();
            if(now < best.AtUs) now = best.AtUs;
            while(true)
            {
                Scheduled due = null;
                foreach(var s in queue)
                {
                    if(s.AtUs <= now && (due == null || s.Seq < due.Seq)) due = s;
                }
                if(due == null) break;
                queue.Remove(due);
                Fire(due);
            }
            ScheduleNext();
        }

        private void Fire(Scheduled s)
        {
            switch(s.Kind)
            {
            case ActionKind.ButtonEdge:
                button.Set(s.Level);
                LogIo("BTN", s.Level ? " 1" : " 0");
                break;
            case ActionKind.FaultAssert:
                fault.Set(true);
                LogIo("FAULT_ASSERT", "");
                break;
            case ActionKind.FaultClear:
                fault.Set(false);
                LogIo("FAULT_CLEAR", "");
                break;
            }
        }

        private void LogIo(string what, string tail)
        {
            if(ioWriter == null) return;
            var t = NowUs();
            ioWriter.Write(t.ToString(CultureInfo.InvariantCulture));
            ioWriter.Write(' ');
            ioWriter.Write(what);
            ioWriter.WriteLine(tail);
        }

        // Sub-quantum virtual time, as in QuadPlant: inside a quantum the clock stands
        // still until SyncTime advances it to the executed cycles.
        private void SyncProcessorTime()
        {
            if(cpu == null)
            {
                cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
                syncTime = cpu?.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            }
            syncTime?.Invoke(cpu, null);
        }

        private long NowUs()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }
    }
}