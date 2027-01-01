// B1/B2 probe models: AdcProbe (feeds ADC channels at conversion start via CR2 hook,
// or from a 50 us timer; logs the FeedSample signature) and PwmProbe (hooks TIM4 writes,
// logs compare/reload/duty, optional 1 ms read loop).
using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class AdcProbe : IDoubleWordPeripheral, IKnownSize
    {
        public AdcProbe(IMachine machine) { this.machine = machine; }
        public long Size => 0x1000;
        public void Reset() { }

        public string LogPath
        {
            set { if (log != null) log.Close(); log = new StreamWriter(value, false); }
        }
        public int Mode
        {
            set
            {
                mode = value;
                if (adc == null)
                {
                    machine.TryGetByName<IPeripheral>("sysbus.adc1", out adc);
                    if (adc == null) { Log(Now(), "Noadc"); return; }
                    var feed = adc.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                        .FirstOrDefault(m => m.Name == "FeedSample");
                    if (feed != null)
                        Log(Now(), "FeedSample sig " + string.Join(",", feed.GetParameters().Select(p => p.ParameterType.Name + " " + p.Name)));
                    else
                        Log(Now(), "FeedSample NOT FOUND type=" + adc.GetType().FullName);
                    feedMi = feed;
                    if (mode == 1)
                    {
                        Hook(adc, "OnAdcWrite");
                        Log(Now(), "Hook CR2");
                    }
                    if (mode == 2)
                    {
                        timer = new LimitTimer(machine.ClockSource, 1000000, this, "adcprobe", (ulong)tickUs,
                            Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
                        timer.LimitReached += OnTick;
                        timer.Enabled = true;
                        Log(Now(), "Timer " + tickUs + "us");
                    }
                }
            }
        }
        public int TickUs { get { return tickUs; } set { tickUs = value; } }

        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public void Finish()
        {
            if (log != null) { Log(Now(), "FINISH"); log.Flush(); log.Close(); log = null; }
        }

        private void Hook(IPeripheral peripheral, string method)
        {
            var bus = peripheral as IBusPeripheral;
            if (bus == null) { Log(Now(), "no bus peripheral"); return; }
            var mi = machine.SystemBus.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .First(m => m.Name == "SetHookBeforePeripheralWrite" && m.IsGenericMethodDefinition)
                .MakeGenericMethod(typeof(uint));
            var del = Delegate.CreateDelegate(mi.GetParameters()[1].ParameterType, this,
                typeof(AdcProbe).GetMethod(method, BindingFlags.NonPublic | BindingFlags.Instance));
            mi.Invoke(machine.SystemBus, new object[] { bus, del, null });
        }

        private uint OnAdcWrite(uint value, long offset)
        {
            if (offset == 0x08 && (value & 0x40000000u) != 0)
            {
                uint fed = (uint)(Now() / 100);
                Log(Now(), "CR2START value=" + value.ToString("x8") + " fed=" + fed);
                Feed(fed, 1);
                Feed(fed + 100000, 2);
                Feed(fed + 200000, 3);
            }
            return value;
        }

        private void OnTick()
        {
            ticks++;
            uint fed = (uint)(Now() / 100);
            Feed(fed, 1);
            if ((ticks % 200) == 0) Log(Now(), "TICK n=" + ticks + " fed=" + fed);
        }

        private void Feed(uint value, int channel)
        {
            if (feedMi == null) return;
            try
            {
                var ps = feedMi.GetParameters();
                object[] args = new object[ps.Length];
                args[0] = Convert.ChangeType(value, ps[0].ParameterType);
                if (ps.Length > 1) args[1] = Convert.ChangeType(channel, ps[1].ParameterType);
                if (ps.Length > 2) args[2] = Convert.ChangeType(1, ps[2].ParameterType);
                if (ps.Length > 3) args[3] = Convert.ChangeType(0, ps[3].ParameterType);
                feedMi.Invoke(adc, args);
            }
            catch (Exception e) { Log(Now(), "FEEDERR " + e.InnerException?.Message); }
        }

        private long Now() { return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }
        private void Log(long t, string s) { if (log != null) log.WriteLine(t.ToString(CultureInfo.InvariantCulture) + " " + s); }

        private readonly IMachine machine;
        private IPeripheral adc;
        private MethodInfo feedMi;
        private LimitTimer timer;
        private StreamWriter log;
        private int mode, tickUs = 50;
        private long ticks;
    }

    public class PwmProbe : IDoubleWordPeripheral, IKnownSize
    {
        public PwmProbe(IMachine machine) { this.machine = machine; }

        public long Size => 0x400;
        public void Reset() { }
        public string LogPath
        {
            set
            {
                if (log != null) log.Close();
                log = new StreamWriter(value, false);
                Hook("timer4", "OnTimerWrite");
                Log(Now(), "HOOKED");
            }
        }
        public int EnableRead
        {
            set
            {
                enableRead = value;
                if (timer == null)
                {
                    timer = new LimitTimer(machine.ClockSource, 1000000, this, "pwmprobe", 1000,
                        Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
                    timer.LimitReached += OnTick;
                }
                timer.Enabled = enableRead != 0;
                Log(Now(), "READ " + value);
            }
        }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public void Finish()
        {
            if (log != null)
            {
                Log(Now(), "FINISH ticks=" + ticks + " changes=" + changes + " last_arr=" + arr + " last_ccr1=" + ccr1);
                log.Flush(); log.Close(); log = null;
            }
        }
        private void Hook(string name, string method)
        {
            IPeripheral peripheral = null;
            foreach (var n in machine.GetAllNames())
                if (n == name || n == "sysbus." + name) machine.TryGetByName<IPeripheral>(n, out peripheral);
            var bus = peripheral as IBusPeripheral;
            if (bus == null) { Log(Now(), "no peripheral " + name); return; }
            var mi = machine.SystemBus.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .First(m => m.Name == "SetHookBeforePeripheralWrite" && m.IsGenericMethodDefinition)
                .MakeGenericMethod(typeof(uint));
            var del = Delegate.CreateDelegate(mi.GetParameters()[1].ParameterType, this,
                typeof(PwmProbe).GetMethod(method, BindingFlags.NonPublic | BindingFlags.Instance));
            mi.Invoke(machine.SystemBus, new object[] { bus, del, null });
            Log(Now(), "INIT hook " + name + " " + peripheral.GetType().Name);
        }
        private uint OnTimerWrite(uint value, long offset)
        {
            switch (offset)
            {
            case 0x00: cr1 = value; break;
            case 0x18: ccmr1 = value; break;
            case 0x20: ccer = value; break;
            case 0x2C: arr = value; break;
            case 0x34: ccr1 = value; break;
            default: return value;
            }
            changes++;
            double duty = arr > 0 ? ccr1 / (double)(arr + 1) : 0.0;
            Log(Now(), string.Format(CultureInfo.InvariantCulture, "T4 off={0:x2} val={1} arr={2} ccr1={3} duty={4:F4} cr1={5:x} ccmr1={6:x} ccer={7:x}",
                offset, value, arr, ccr1, duty, cr1, ccmr1, ccer));
            return value;
        }
        private void OnTick()
        {
            ticks++;
            if (enableRead != 0) { reads += arr + ccr1; }
        }
        private long Now() { return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }
        private void Log(long t, string s) { if (log != null) log.WriteLine(t.ToString(CultureInfo.InvariantCulture) + " " + s); }

        private readonly IMachine machine;
        private LimitTimer timer;
        private StreamWriter log;
        private uint cr1, ccmr1, ccer, arr, ccr1;
        private int enableRead;
        private long ticks, changes, reads;
    }
}
