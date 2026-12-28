// SteadyCut trusted motor model: three-phase brushless spindle motor, three half bridges,
// Hall sensors, over-current line and load driven by a plan drawn from the seed.
//
//   include @MotorPlant.cs
//   machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MotorPlant @ sysbus 0x50000000
//       { HallA -> gpioPortB@5; HallB -> gpioPortB@6; HallC -> gpioPortB@7; Over -> gpioPortB@8 }"
//   sysbus.plant LogPath "..."      sysbus.plant Plan "..."
//
// The bridge is read from the firmware's writes: TIM1 (CCR1..3, ARR, CCER, BDTR) and GPIOD
// (EN0..2). The plant steps every step_us (20 us) of virtual time and writes motor.log:
//   <t_us> INIT ...
//   <t_us> H code                     a Hall line changed (faults included)
//   <t_us> B en d0 d1 d2              what the bridge is told changed (duties in 1/10000)
//   <t_us> S theta w ia ib ic load jam ipk over   every log_us (1 ms): state; ipk the largest
//                                     |i| since the last S line, over the us above rated
//   <t_us> O v                        the over-current line changed
//   <t_us> C kind a b                 a command or event of the plan
//   <t_us> STAMP                      every 100 ms by the model's own clock
//   <t_us> LOAD instructions mips     with each STAMP (the emulator's instruction counter)
//   <t_us> END ...
// Registers at 0x50000000 (32-bit): 0x00 magic, 0x04 command number, 0x08 command rpm,
// 0x10/0x14/0x18 phase currents in mA (signed, as of the last step). 0x20..0x2C scratch.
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
    public class MotorPlant : IDoubleWordPeripheral, IKnownSize
    {
        public MotorPlant(IMachine machine)
        {
            this.machine = machine;
        }

        public GPIO HallA { get; } = new GPIO();
        public GPIO HallB { get; } = new GPIO();
        public GPIO HallC { get; } = new GPIO();
        public GPIO Over { get; } = new GPIO();
        public long Size => 0x100;

        public string LogPath { get; set; }

        public string Plan
        {
            set
            {
                try
                {
                    log = new StreamWriter(LogPath, false, new System.Text.UTF8Encoding(false));
                    Attach();
                    Start(value);
                }
                catch(Exception e)
                {
                    Console.WriteLine("MOTOR_PLANT ERROR " + e);
                    Environment.Exit(4);
                }
                Console.WriteLine("MOTOR_PLANT_READY");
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
            Console.WriteLine(ended ? "MOTOR_PLANT_FINISHED" : "MOTOR_PLANT_NOT_ENDED");
        }

        public uint ReadDoubleWord(long offset)
        {
            reads++;
            switch(offset)
            {
            case 0x00: return 0x53434E31;
            case 0x04: return cmdSeq;
            case 0x08: return unchecked((uint)cmdRpm);
            case 0x10: return unchecked((uint)(int)Math.Round(cur[0] * 1000.0));
            case 0x14: return unchecked((uint)(int)Math.Round(cur[1] * 1000.0));
            case 0x18: return unchecked((uint)(int)Math.Round(cur[2] * 1000.0));
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset >= 0x20 && offset < 0x30) debug[(offset - 0x20) / 4] = value;
        }

        private void Attach()
        {
            cpu = machine.SystemBus.GetCPUs().First();
            syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            instructions = cpu.GetType().GetProperty("ExecutedInstructions");
            var rate = cpu.GetType().GetProperty("PerformanceInMips");
            if(instructions == null || rate == null) throw new InvalidDataException("the processor model counts no instructions");
            mips = Convert.ToUInt64(rate.GetValue(cpu, null), CultureInfo.InvariantCulture);
        }

        private void Start(string path)
        {
            foreach(var line in File.ReadAllLines(path))
            {
                var p = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                if(p.Length < 2 || p[0].StartsWith("#")) continue;
                if(p[0] == "step_us") stepUs = long.Parse(p[1]);
                else if(p[0] == "log_us") logUs = long.Parse(p[1]);
                else if(p[0] == "end_us") endUs = long.Parse(p[1]);
                else if(p[0] == "rated_ma") rated = double.Parse(p[1], CultureInfo.InvariantCulture) / 1000.0;
                else if(p[0] == "comp_ma") compA = double.Parse(p[1], CultureInfo.InvariantCulture) / 1000.0;
                else if(p[0] == "motor")
                {
                    var v = p.Skip(1).Select(x => double.Parse(x, CultureInfo.InvariantCulture)).ToArray();
                    r = v[0]; l = v[1]; ke = v[2]; j = v[3]; b = v[4]; tc = v[5];
                }
                else events.Add(new Ev {
                    T = long.Parse(p[0]), Kind = p[1],
                    Arg = p.Length > 2 ? (long)Math.Round(double.Parse(p[2], CultureInfo.InvariantCulture)) : 0,
                    Arg2 = p.Length > 3 ? (long)Math.Round(double.Parse(p[3], CultureInfo.InvariantCulture)) : 0
                });
            }
            Hook("timer1", "OnTimerWrite");
            Hook("gpioPortD", "OnGpioWrite");
            Log(0, "INIT step_us=" + stepUs);
            theta = 60.0 / PolePairs * Math.PI / 180.0;
            code = -1;
            SetHall(0);
            var timer = new LimitTimer(machine.ClockSource, 1000000, this, "plant", (ulong)stepUs,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += Step;
            timer.Enabled = true;
            physics = timer;
            lastStep = 0;
            nextLog = 0;
            nextStamp = StampUs;
            ApplyDue(0);
        }

        private void Hook(string name, string method)
        {
            IPeripheral peripheral = null;
            foreach(var n in machine.GetAllNames())
            {
                if(n == name || n == "sysbus." + name) machine.TryGetByName<IPeripheral>(n, out peripheral);
            }
            var bus = peripheral as IBusPeripheral;
            if(bus == null) throw new ArgumentException("no peripheral " + name);
            var mi = machine.SystemBus.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .First(m => m.Name == "SetHookBeforePeripheralWrite" && m.IsGenericMethodDefinition)
                .MakeGenericMethod(typeof(uint));
            var del = Delegate.CreateDelegate(mi.GetParameters()[1].ParameterType, this,
                typeof(MotorPlant).GetMethod(method, BindingFlags.NonPublic | BindingFlags.Instance));
            mi.Invoke(machine.SystemBus, new object[] { bus, del, null });
        }

        private uint OnTimerWrite(uint value, long offset)
        {
            timWrites++;
            switch(offset)
            {
            case 0x20: ccer = value; break;
            case 0x2C: arr = value; break;
            case 0x34: ccr[0] = value; break;
            case 0x38: ccr[1] = value; break;
            case 0x3C: ccr[2] = value; break;
            case 0x44: bdtr = value; break;
            default: return value;
            }
            BridgeChanged();
            return value;
        }

        private uint OnGpioWrite(uint value, long offset)
        {
            gpioWrites++;
            if(offset == 0x14) odr = value;
            else if(offset == 0x18) odr = (odr & ~(value >> 16)) | (value & 0xFFFF);
            else return value;
            BridgeChanged();
            return value;
        }

        private void BridgeChanged()
        {
            var changed = false;
            for(var k = 0; k < 3; k++)
            {
                var on = (odr & (1u << k)) != 0;
                var d = 0.0;
                if((bdtr & 0x8000) != 0 && (ccer & (1u << (4 * k))) != 0)
                {
                    d = Math.Min(1.0, ccr[k] / (double)(arr + 1));
                }
                if(on != en[k] || d != duty[k]) changed = true;
                en[k] = on;
                duty[k] = d;
            }
            if(!changed) return;
            Sync();
            Log(Now(), "B " + ((en[0] ? 1 : 0) + (en[1] ? 2 : 0) + (en[2] ? 4 : 0)) + " "
                + (int)Math.Round(duty[0] * 10000) + " " + (int)Math.Round(duty[1] * 10000) + " "
                + (int)Math.Round(duty[2] * 10000));
        }

        private static double Trap(double deg)
        {
            var d = deg % 360.0;
            if(d < 0) d += 360.0;
            if(d < 30.0) return d / 30.0;
            if(d <= 150.0) return 1.0;
            if(d < 210.0) return (180.0 - d) / 30.0;
            if(d <= 330.0) return -1.0;
            return (d - 360.0) / 30.0;
        }

        private static bool Half(double deg)
        {
            var d = deg % 360.0;
            if(d < 0) d += 360.0;
            return d < 180.0;
        }

        private void SetHall(long t)
        {
            var d = theta * PolePairs * 180.0 / Math.PI;
            var next = (Half(d - 30.0) ? 1 : 0) + (Half(d - 150.0) ? 2 : 0) + (Half(d - 270.0) ? 4 : 0);
            next = (next & ~stuckMask) | (stuckValue & stuckMask);
            if(next == code) return;
            code = next;
            Log(t, "H " + code);
            HallA.Set((code & 1) != 0);
            HallB.Set((code & 2) != 0);
            HallC.Set((code & 4) != 0);
        }

        private void Step()
        {
            var t = Now();
            if(ended) return;
            steps++;
            var h = (t - lastStep) * 1e-6;
            lastStep = t;
            var deg = theta * PolePairs * 180.0 / Math.PI;
            var on = new bool[3];
            var v = new double[3];
            var e = new double[3];
            var f = new double[3];
            var n = 0;
            for(var k = 0; k < 3; k++)
            {
                f[k] = Trap(deg - 120.0 * k);
                e[k] = ke * w * f[k];
                if(en[k]) { v[k] = duty[k] * Vbus; on[k] = true; }
                else if(cur[k] > 0) { v[k] = -Vd; on[k] = true; }
                else if(cur[k] < 0) { v[k] = Vbus + Vd; on[k] = true; }
                if(on[k]) n++;
            }
            var fresh = new double[3];
            if(n >= 2)
            {
                var vn = Neutral(on, v, e);
                for(var k = 0; k < 3; k++)
                {
                    var open = vn + e[k];
                    if(!on[k] && (open < -Vd || open > Vbus + Vd))
                    {
                        v[k] = open > 0 ? Vbus + Vd : -Vd;
                        on[k] = true;
                    }
                }
                vn = Neutral(on, v, e);
                for(var k = 0; k < 3; k++)
                {
                    if(on[k]) fresh[k] = cur[k] + h / l * (v[k] - vn - e[k] - r * cur[k]);
                    if(!en[k] && on[k] && fresh[k] * cur[k] < 0) { fresh[k] = 0; on[k] = false; }
                }
                var rest = 0;
                var sum = 0.0;
                for(var k = 0; k < 3; k++) { sum += fresh[k]; if(on[k]) rest++; }
                for(var k = 0; k < 3; k++)
                {
                    if(rest < 2) fresh[k] = 0;
                    else if(on[k]) fresh[k] -= sum / rest;
                }
            }
            Array.Copy(fresh, cur, 3);
            var torque = ke * (f[0] * cur[0] + f[1] * cur[1] + f[2] * cur[2]);
            var drag = tc + load;
            if(jam) w = 0;
            else if(w == 0)
            {
                if(Math.Abs(torque) > drag) w = h / j * (torque - (torque > 0 ? drag : -drag));
            }
            else
            {
                var next = w + h / j * (torque - (w > 0 ? drag : -drag) - b * w);
                w = next * w < 0 ? 0 : next;
            }
            theta += h * w;
            SetHall(t);
            var peak = Math.Max(Math.Abs(cur[0]), Math.Max(Math.Abs(cur[1]), Math.Abs(cur[2])));
            ipk = Math.Max(ipk, peak);
            if(peak > rated) over += (long)Math.Round(h * 1e6);
            if(!overOn && peak > compA)
            {
                overOn = true;
                Log(t, "O 1");
                Over.Set(true);
            }
            else if(overOn && peak < compA - 0.2)
            {
                overOn = false;
                Log(t, "O 0");
                Over.Set(false);
            }
            if(t >= nextStamp)
            {
                while(nextStamp <= t) nextStamp += StampUs;
                Log(t, "STAMP");
                Log(t, "LOAD " + Count() + " " + mips);
                log.Flush();
            }
            if(logUs > 0 && t >= nextLog)
            {
                while(nextLog <= t) nextLog += logUs;
                Log(t, string.Format(CultureInfo.InvariantCulture,
                    "S {0:F4} {1:F3} {2:F3} {3:F3} {4:F3} {5:F4} {6} {7:F3} {8}",
                    theta, w, cur[0], cur[1], cur[2], load, jam ? 1 : 0, ipk, over));
                ipk = 0;
                over = 0;
            }
            ApplyDue(t);
            if(t >= endUs)
            {
                Log(t, "END steps=" + steps + " reads=" + reads + " timwrites=" + timWrites
                    + " gpiowrites=" + gpioWrites);
                ended = true;
                log.Flush();
                if(physics != null) physics.Enabled = false;
            }
        }

        private void ApplyDue(long t)
        {
            while(nextEvent < events.Count && events[nextEvent].T <= t)
            {
                Apply(events[nextEvent++], t);
            }
        }

        private double Neutral(bool[] on, double[] v, double[] e)
        {
            var sum = 0.0;
            var n = 0;
            for(var k = 0; k < 3; k++)
            {
                if(on[k]) { sum += v[k] - e[k]; n++; }
            }
            return n == 0 ? 0 : sum / n;
        }

        private void Apply(Ev ev, long t)
        {
            Log(t, "C " + ev.Kind + " " + ev.Arg + " " + ev.Arg2);
            switch(ev.Kind)
            {
            case "cmd": cmdRpm = (int)ev.Arg; cmdSeq++; break;
            case "load": load = ev.Arg / 1000.0; break;
            case "jam": jam = true; w = 0; break;
            case "release": jam = false; break;
            case "hall": stuckMask = (int)ev.Arg; stuckValue = (int)ev.Arg2; SetHall(t); break;
            }
        }

        private void Sync()
        {
            if(cpu != null && !cpu.IsHalted) syncTime?.Invoke(cpu, null);
        }

        private ulong Count()
        {
            return Convert.ToUInt64(instructions.GetValue(cpu, null), CultureInfo.InvariantCulture);
        }

        private long Now()
        {
            return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
        }

        private void Log(long t, string text)
        {
            if(log != null && !ended)
                log.Write(t.ToString(CultureInfo.InvariantCulture) + " " + text + "\n");
        }

        private class Ev { public long T; public string Kind; public long Arg, Arg2; }

        private const double Vbus = 24.0, Vd = 0.7;
        private const int PolePairs = 2;
        private const long StampUs = 100000;
        private readonly IMachine machine;
        private readonly List<Ev> events = new List<Ev>();
        private readonly double[] cur = new double[3];
        private readonly double[] duty = new double[3];
        private readonly bool[] en = new bool[3];
        private readonly uint[] ccr = new uint[3];
        private readonly uint[] debug = new uint[4];
        private uint ccer, bdtr, odr, arr = 0xFFFF, cmdSeq;
        private int cmdRpm, stuckMask, stuckValue, code, nextEvent;
        private long endUs, nextStamp, nextLog, lastStep;
        private double rated = 4.0, compA = 4.0;
        private double r = 0.7, l = 3e-3, ke = 0.01, j = 2e-5, b = 5e-6, tc = 0.005;
        private double theta, w, load, ipk;
        private long stepUs = 20, logUs = 1000, over, steps, reads, timWrites, gpioWrites;
        private bool jam, overOn, ended;
        private LimitTimer physics;
        private StreamWriter log;
        private ICPU cpu;
        private MethodInfo syncTime;
        private PropertyInfo instructions;
        private ulong mips;
    }
}