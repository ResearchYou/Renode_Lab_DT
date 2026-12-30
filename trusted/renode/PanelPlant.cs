// MedPanel trusted plant: the pump, encoder and key bounce, operator events, the display
// register pair, buzzer/lamp inputs and the one evidence log panel.log. The host model's Sim
// (factory/plans/medpanel/panel.py) is the reference; PanelPlant plays its plan and logs as
// SPEC section 2 lists.
//
//   include @PanelPlant.cs
//   machine LoadPlatformDescriptionFromString "plant: Miscellaneous.PanelPlant @ sysbus 0x50000000 { A -> gpioPortC@0; B -> gpioPortC@1; Silence -> gpioPortC@2; Ack -> gpioPortC@3; Push -> gpioPortC@4 }"
//   machine LoadPlatformDescriptionFromString "display: Miscellaneous.PanelDisplay @ spi1"
//   machine LoadPlatformDescriptionFromString "gpioPortA: { 4 -> display@0 }"
//   machine LoadPlatformDescriptionFromString "gpioPortB: { 5 -> plant@0; 6 -> plant@1 }"
//   sysbus.plant LogPath "/path/panel.log"
//   sysbus.plant Plan "/path/plan.txt"
//   ... emulation RunFor ...
//   sysbus.plant Finish
//
// Log, one record a line, "<t_us> ..." in virtual time:
//   S flow res pressure air batt   at t=0 and on every pump change
//   EV turn dir counts | EV key name hold_us
//   IN bit value                   every driven input edge (PC0..PC4)
//   D row col n text               every display frame (spaces kept)
//   BZ 0|1, LAMP 0|1               every output edge (PB5 buzzer, PB6 lamp)
//   STAMP                          every 100 ms by the model's own clock
//   END                            at the plan's end
//
// Registers (32-bit, 0x50000000):
//   0x00 flow_mlh, 0x04 reservoir_ml, 0x08 pressure_mmhg, 0x0C air_ul, 0x10 battery_pct
//   (signed; the snapshot of the last plant update, what mp_pump_read reads). Other offsets 0.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.SPI;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class PanelPlant : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        private class Ev
        {
            public long T;
            public int Seq;
            public string Kind;
            public string Text;
            public int Bit, Val;
            public Dictionary<string, int> Change;
        }

        public PanelPlant(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "plant", 1000,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
            values["flow"] = 0;
            values["res"] = 0;
            values["pressure"] = 0;
            values["air"] = 0;
            values["batt"] = 0;
            lastBz = lastLamp = -1;
        }

        public GPIO A { get; } = new GPIO();
        public GPIO B { get; } = new GPIO();
        public GPIO Silence { get; } = new GPIO();
        public GPIO Ack { get; } = new GPIO();
        public GPIO Push { get; } = new GPIO();
        public long Size { get { return 0x100; } }

        public string LogPath { get; set; }

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    log = new StreamWriter(LogPath, false, new UTF8Encoding(false)) { AutoFlush = true };
                    Load(value);
                    Start();
                }
                catch(Exception e)
                {
                    Console.WriteLine("PANEL PLANT ERROR " + e);
                    Environment.Exit(4);
                }
                Console.WriteLine("PANEL_PLANT_READY");
                Arm();
            }
        }

        public void Reset() { }

        public void Finish()
        {
            if(log != null)
            {
                log.Flush();
                log.Close();
                log = null;
            }
            Console.WriteLine(ended ? "PANEL_PLANT_FINISHED" : "PANEL_PLANT_NOT_ENDED");
        }

        public uint ReadDoubleWord(long offset)
        {
            Sync();
            switch(offset)
            {
            case 0x00: return Reg("flow");
            case 0x04: return Reg("res");
            case 0x08: return Reg("pressure");
            case 0x0C: return Reg("air");
            case 0x10: return Reg("batt");
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Sync();
        }

        public void OnGPIO(int number, bool value)
        {
            if(log == null || ended)
            {
                return;
            }
            var v = value ? 1 : 0;
            if(number == 0)
            {
                if(lastBz == v) return;
                lastBz = v;
                Log(Now(), "BZ " + v);
            }
            else if(number == 1)
            {
                if(lastLamp == v) return;
                lastLamp = v;
                Log(Now(), "LAMP " + v);
            }
        }

        public void LogDisplay(int row, int col, int n, string text)
        {
            if(log == null || ended)
            {
                return;
            }
            Log(Now(), "D " + row.ToString(CultureInfo.InvariantCulture) + " "
                + col.ToString(CultureInfo.InvariantCulture) + " "
                + n.ToString(CultureInfo.InvariantCulture) + " " + text);
        }

        // ---- plan -------------------------------------------------------------------------------

        private void Load(string path)
        {
            var lines = File.ReadAllLines(path);
            if(lines.Length == 0 || lines[0] != "MPPLAN 1")
            {
                throw new InvalidDataException("not a MedPanel plan");
            }
            var seq = 0;
            var changes = new List<Tuple<long, Dictionary<string, int>>>();
            var turns = new List<Ev>();
            var keys = new List<Ev>();
            var edges = new List<Ev>();
            foreach(var line in lines)
            {
                if(line.Length == 0) continue;
                var w = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                switch(w[0])
                {
                case "MPPLAN": break;
                case "level": level = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "seed": seed = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "fphase": fphase = long.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "end": endUs = long.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "init":
                    init["flow"] = int.Parse(w[1], CultureInfo.InvariantCulture);
                    init["res"] = int.Parse(w[2], CultureInfo.InvariantCulture);
                    init["pressure"] = int.Parse(w[3], CultureInfo.InvariantCulture);
                    init["air"] = int.Parse(w[4], CultureInfo.InvariantCulture);
                    init["batt"] = int.Parse(w[5], CultureInfo.InvariantCulture);
                    break;
                case "change":
                    {
                        var t = long.Parse(w[1], CultureInfo.InvariantCulture);
                        var d = new Dictionary<string, int>();
                        for(var i = 2; i < w.Length; i++)
                        {
                            var kv = w[i].Split('=');
                            if(kv.Length != 2) throw new InvalidDataException("bad change " + line);
                            d[kv[0]] = int.Parse(kv[1], CultureInfo.InvariantCulture);
                        }
                        changes.Add(Tuple.Create(t, d));
                        break;
                    }
                case "edge":
                    edges.Add(new Ev { T = long.Parse(w[1], CultureInfo.InvariantCulture),
                        Kind = "in",
                        Bit = int.Parse(w[2], CultureInfo.InvariantCulture),
                        Val = int.Parse(w[3], CultureInfo.InvariantCulture) });
                    break;
                case "turn":
                    turns.Add(new Ev { T = long.Parse(w[1], CultureInfo.InvariantCulture),
                        Kind = "ev", Text = "turn " + w[2] + " " + w[3] });
                    break;
                case "key":
                    keys.Add(new Ev { T = long.Parse(w[2], CultureInfo.InvariantCulture),
                        Kind = "ev", Text = "key " + w[1] + " " + w[3] });
                    break;
                default: throw new InvalidDataException("bad plan line " + line);
                }
            }
            // Same insertion order as panel.Sim: S at 0, changes, STAMP, EV turns, EV keys,
            // IN edges, END, then a stable sort by (time, sequence).
            foreach(var kv in changes)
            {
                var e = new Ev { T = kv.Item1, Kind = "change", Change = kv.Item2, Seq = seq++ };
                events.Add(e);
            }
            for(var t = StampUs; t <= endUs; t += StampUs)
            {
                events.Add(new Ev { T = t, Kind = "stamp", Seq = seq++ });
            }
            foreach(var e in turns) { e.Seq = seq++; events.Add(e); }
            foreach(var e in keys) { e.Seq = seq++; events.Add(e); }
            foreach(var e in edges) { e.Seq = seq++; events.Add(e); }
            events.Add(new Ev { T = endUs, Kind = "end", Seq = seq++ });
            events.Sort((x, y) => x.T != y.T ? x.T.CompareTo(y.T) : x.Seq.CompareTo(y.Seq));
        }

        private void Start()
        {
            foreach(var kv in init)
            {
                values[kv.Key] = kv.Value;
            }
            Log(0, "S " + values["flow"] + " " + values["res"] + " " + values["pressure"]
                + " " + values["air"] + " " + values["batt"]);
            current["flow"] = init["flow"];
            current["res"] = init["res"];
            current["pressure"] = init["pressure"];
            current["air"] = init["air"];
            current["batt"] = init["batt"];
            A.Set(false);
            B.Set(false);
            Silence.Set(false);
            Ack.Set(false);
            Push.Set(false);
            lastBz = 0;
            lastLamp = 0;
            AttachDisplay();
        }

        private void AttachDisplay()
        {
            foreach(var n in machine.GetAllNames())
            {
                IPeripheral p = null;
                if(!machine.TryGetByName<IPeripheral>(n, out p)
                    && !machine.TryGetByName<IPeripheral>("sysbus." + n, out p))
                {
                    continue;
                }
                var d = p as PanelDisplay;
                if(d != null)
                {
                    d.Attach(this);
                    return;
                }
            }
        }

        // ---- execution --------------------------------------------------------------------------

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
            var limit = Math.Min(Now(), endUs);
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
            var t = Now();
            switch(e.Kind)
            {
            case "change":
                foreach(var kv in e.Change)
                {
                    values[kv.Key] = kv.Value;
                    current[kv.Key] = kv.Value;
                }
                Log(t, "S " + values["flow"] + " " + values["res"] + " " + values["pressure"]
                    + " " + values["air"] + " " + values["batt"]);
                break;
            case "stamp":
                Log(t, "STAMP");
                break;
            case "ev":
                Log(t, "EV " + e.Text);
                break;
            case "in":
                Log(t, "IN " + e.Bit.ToString(CultureInfo.InvariantCulture) + " "
                    + e.Val.ToString(CultureInfo.InvariantCulture));
                SetInput(e.Bit, e.Val != 0);
                break;
            case "end":
                Log(t, "END");
                ended = true;
                log.Flush();
                break;
            }
        }

        private void SetInput(int bit, bool v)
        {
            switch(bit)
            {
            case 0: A.Set(v); break;
            case 1: B.Set(v); break;
            case 2: Silence.Set(v); break;
            case 3: Ack.Set(v); break;
            case 4: Push.Set(v); break;
            }
        }

        private uint Reg(string key)
        {
            return unchecked((uint)current[key]);
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private void Sync()
        {
            // Reads have no side effects; keep the CPU's cycle counter current with virtual time.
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

        private const long StampUs = 100000;
        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly List<Ev> events = new List<Ev>();
        private readonly Dictionary<string, int> init = new Dictionary<string, int>();
        private readonly Dictionary<string, int> values = new Dictionary<string, int>();
        private readonly Dictionary<string, int> current = new Dictionary<string, int>();
        private StreamWriter log;
        private string planPath;
        private int next, level, seed;
        private long fphase, endUs;
        private int lastBz = -1, lastLamp = -1;
        private bool ended;
    }

    // The display on spi1: chip select on PA4 mapped to this receiver's GPIO 0 (as TM24's).
    // A frame is [row, col, count, text...]; the rising chip select ends it and hands it to
    // the plant, which writes the D line.
    public class PanelDisplay : ISPIPeripheral, IGPIOReceiver
    {
        public PanelDisplay(IMachine machine) { }

        public void Attach(PanelPlant p)
        {
            plant = p;
        }

        public void OnGPIO(int number, bool value)
        {
            if(number != 0 || plant == null)
            {
                return;
            }
            if(value)
            {
                if(!inFrame) return;
                inFrame = false;
                var b = buf.ToArray();
                buf.Clear();
                if(b.Length >= 3)
                {
                    int row = b[0], col = b[1], n = b[2];
                    if((row == 0 || row == 1) && col <= 24 && n > 0 && n <= 24 - col
                        && b.Length == 3 + n)
                    {
                        // The text is the firmware's bytes and goes into the trusted log: a byte
                        // that is not printable ASCII (a line feed above all) is logged as '?',
                        // so that a frame can never start a line of its own in panel.log.
                        var text = new StringBuilder(n);
                        for(var i = 0; i < n; i++)
                        {
                            var c = b[3 + i];
                            text.Append(c >= 0x20 && c <= 0x7E ? (char)c : '?');
                        }
                        plant.LogDisplay(row, col, n, text.ToString());
                    }
                }
            }
            else
            {
                if(inFrame) return;
                inFrame = true;
                buf.Clear();
            }
        }

        public byte Transmit(byte data)
        {
            if(inFrame && buf.Count < 64)
            {
                buf.Add(data);
            }
            return 0;
        }

        public void FinishTransmission()
        {
            // Zephyr's STM32 SPI driver does not call it; the chip select ends the frame.
        }

        public void Reset()
        {
            inFrame = false;
            buf.Clear();
        }

        private readonly List<byte> buf = new List<byte>();
        private PanelPlant plant;
        private bool inFrame;
    }
}