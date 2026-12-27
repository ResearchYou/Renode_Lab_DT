// Tickless probe (sk01) trusted model: a MeterPeer on USART2 with a virtual-time log, an IRQ
// line into the NVIC (line 62), a status register at 0x50000000 offset 0, and counters for
// USART2 bus accesses, SysTick reloads/wraps and CPU executed instructions.
//
// Loaded at run time:
//   include @/work/p/TicklessProbe.cs
//   machine LoadPlatformDescriptionFromString "peer: Miscellaneous.TicklessProbe @ sysbus 0x50000000 { IRQ -> nvic@62 }"
//   sysbus.peer LogPath "/workspace/output/model.log"
//   sysbus.peer Plan "/workspace/output/plan_q2.txt"
//   sysbus.peer Sample true          (100 us SysTick/CPU sampler, for Q1/Q5)
//   sysbus.peer Checkpoints true     (one CKPT line per virtual second)
//
// Log line formats (virtual microseconds):
//   <t> INIT ...                      what the model found
//   <t> TX req=N i=K b=XX             a request byte written to USART2
//   <t> RX raw=R sync=S b=XX          a byte received from USART2
//   <t> RAISE seq=N                   IRQ line raised, status = 1
//   <t> READ raw=R sync=S latency_us=L status=XX   firmware read of status register 0
//   <t> CKPT t=... instr=... wraps=... loadw=... ur=... uw=... rx=... tx=... halted=...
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
using Antmicro.Renode.Peripherals.UART;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class TicklessProbe : IDoubleWordPeripheral, IKnownSize
    {
        private class Ev { public long T; public string Kind; public int Seq; }

        private readonly IMachine machine;
        private readonly List<Ev> events = new List<Ev>();
        private int nextEvent;
        private bool eventArmed;
        private StreamWriter log;
        private string logPath;
        private string planPath;
        private bool sample;
        private bool checkpoints;
        private bool watch = true;
        private bool hooks = true;
        private readonly LimitTimer eventTimer;
        private readonly LimitTimer sampleTimer;
        private readonly LimitTimer ckptTimer;
        private IUART uart;
        private ICPU cpu;
        private MethodInfo syncTime;
        private MethodInfo instrProp;
        private object systick;
        private PropertyInfo systickValue;
        private bool haveLast;
        private ulong lastValue;
        private long systickWraps;
        private long systickLoadWrites;
        private long uartReads;
        private long uartWrites;
        private long rxBytes;
        private long txBytes;
        private int status;
        private long lastRaiseUs = -1;
        private int irqSeq;
        private bool started;

        public TicklessProbe(IMachine machine)
        {
            this.machine = machine;
            eventTimer = new LimitTimer(machine.ClockSource, 1000000, this, "event", 1,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            eventTimer.LimitReached += OnEventTimer;
            sampleTimer = new LimitTimer(machine.ClockSource, 1000000, this, "sample", 100,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            sampleTimer.LimitReached += OnSample;
            sampleTimer.Enabled = false;
            ckptTimer = new LimitTimer(machine.ClockSource, 1000000, this, "ckpt", 1000000,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            ckptTimer.LimitReached += OnCheckpoint;
            ckptTimer.Enabled = false;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;

        public string LogPath
        {
            get { return logPath; }
            set
            {
                logPath = value;
                if(!string.IsNullOrEmpty(value))
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(value)));
                    log = new StreamWriter(value, false) { AutoFlush = true };
                    Console.WriteLine("PEER_LOG " + value);
                    Start();
                }
            }
        }

        public string Plan
        {
            get { return planPath; }
            set { planPath = value; LoadPlan(value); if(started && events.Count > 0) ScheduleNext(); }
        }

        public bool Sample
        {
            get { return sample; }
            set { sample = value; sampleTimer.Enabled = value; }
        }

        public bool Checkpoints
        {
            get { return checkpoints; }
            set { checkpoints = value; ckptTimer.Enabled = value; }
        }

        public bool Watch
        {
            get { return watch; }
            set { watch = value; }
        }

        public bool Hooks
        {
            get { return hooks; }
            set { hooks = value; }
        }

        public void Reset()
        {
            status = 0;
            IRQ.Set(false);
            lastRaiseUs = -1;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0)
            {
                var raw = Us();
                SyncNow();
                var synced = Us();
                var v = (uint)status;
                var lat = lastRaiseUs >= 0 ? (synced - lastRaiseUs) : -1;
                Log(synced, "READ raw=" + raw.ToString(CultureInfo.InvariantCulture)
                    + " sync=" + synced.ToString(CultureInfo.InvariantCulture)
                    + " latency_us=" + lat.ToString(CultureInfo.InvariantCulture)
                    + " status=" + v.ToString("X2", CultureInfo.InvariantCulture));
                status = 0;
                IRQ.Set(false);
                lastRaiseUs = -1;
                return v;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value) { }

        private void LoadPlan(string path)
        {
            events.Clear();
            nextEvent = 0;
            if(string.IsNullOrEmpty(path)) return;
            foreach(var line in File.ReadAllLines(path))
            {
                var s = line.Trim();
                if(s.Length == 0 || s.StartsWith("#")) continue;
                var p = s.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                if(p.Length < 3) continue;
                events.Add(new Ev { T = long.Parse(p[0], CultureInfo.InvariantCulture), Kind = p[1], Seq = int.Parse(p[2], CultureInfo.InvariantCulture) });
            }
            events.Sort((a, b) => a.T.CompareTo(b.T));
        }

        private void Start()
        {
            if(started) return;
            started = true;
            var sb = machine.SystemBus as SystemBus;
            cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
            if(cpu != null)
            {
                syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
                instrProp = cpu.GetType().GetMethod("get_ExecutedInstructions", Type.EmptyTypes);
                if(instrProp == null) instrProp = cpu.GetType().GetProperty("ExecutedInstructions") == null ? null : cpu.GetType().GetProperty("ExecutedInstructions").GetGetMethod();
            }
            var names = new List<string>();
            foreach(var n in machine.GetAllNames())
            {
                IPeripheral p = null;
                try { machine.TryGetByName<IPeripheral>(n, out p); } catch(Exception) { }
                names.Add(n + ":" + (p == null ? "null" : p.GetType().Name));
                var iu = p as IUART;
                if(iu != null)
                {
                    var low = n.ToLowerInvariant();
                    if(low.Contains("usart2") || low.Contains("uart2"))
                    {
                        uart = iu;
                        Console.WriteLine("PEER_UART " + n + " " + p.GetType().FullName);
                    }
                }
            }
            Log(Us(), "INIT uart=" + (uart == null ? "null" : uart.GetType().Name) + " peripherals=" + names.Count.ToString(CultureInfo.InvariantCulture));
            if(uart != null)
            {
                uart.CharReceived += OnUartChar;
                var ubp = uart as IBusPeripheral;
                if(hooks && sb != null && ubp != null)
                {
                    try
                    {
                        var mi = sb.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                            .First(m => m.Name == "SetHookAfterPeripheralRead" && m.IsGenericMethodDefinition)
                            .MakeGenericMethod(typeof(uint));
                        var del = Delegate.CreateDelegate(mi.GetParameters()[1].ParameterType, this,
                            typeof(TicklessProbe).GetMethod("OnUartReadHook", BindingFlags.NonPublic | BindingFlags.Instance));
                        mi.Invoke(sb, new object[] { ubp, del, null });
                        var mw = sb.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                            .First(m => m.Name == "SetHookBeforePeripheralWrite" && m.IsGenericMethodDefinition)
                            .MakeGenericMethod(typeof(uint));
                        var delw = Delegate.CreateDelegate(mw.GetParameters()[1].ParameterType, this,
                            typeof(TicklessProbe).GetMethod("OnUartWriteHook", BindingFlags.NonPublic | BindingFlags.Instance));
                        mw.Invoke(sb, new object[] { ubp, delw, null });
                        Log(Us(), "INIT hooks installed on " + ubp.GetType().Name);
                    }
                    catch(Exception e) { Log(Us(), "INIT hook error " + e.Message); }
                }
                try
                {
                    if(sb != null && watch)
                    {
                        var bp = sb.GetType().GetMethod("AddWatchpointHook", BindingFlags.Public | BindingFlags.Instance);
                        var dt = bp.GetParameters()[3].ParameterType;
                        var delw = Delegate.CreateDelegate(dt, this,
                            typeof(TicklessProbe).GetMethod("OnSysTickLoadWrite", BindingFlags.NonPublic | BindingFlags.Instance));
                        var widthType = bp.GetParameters()[1].ParameterType;
                        var accessType = bp.GetParameters()[2].ParameterType;
                        bp.Invoke(sb, new object[] { 0xE000E014UL, Enum.Parse(widthType, "DoubleWord"), Enum.Parse(accessType, "Write"), delw });
                        Log(Us(), "INIT systick load watchpoint installed");
                    }
                }
                catch(Exception e) { Log(Us(), "INIT systick watchpoint error " + e.Message); }
            }
            // SysTick object: CortexM.nvic -> NVIC.systick -> Get(false).Value
            try
            {
                var nvicField = typeof(CortexM).GetField("nvic", BindingFlags.NonPublic | BindingFlags.Instance);
                var nvic = nvicField == null || cpu == null ? null : nvicField.GetValue(cpu);
                var sf = nvic == null ? null : nvic.GetType().GetField("systick", BindingFlags.NonPublic | BindingFlags.Instance);
                var bank = sf == null ? null : sf.GetValue(nvic);
                var nsField = bank == null ? null : bank.GetType().GetField("NonSecureVal", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
                systick = nsField == null ? null : nsField.GetValue(bank);
                systickValue = systick == null ? null : systick.GetType().GetProperty("Value");
                Log(Us(), "INIT systick=" + (systick == null ? "null" : systick.GetType().FullName));
            }
            catch(Exception e) { Log(Us(), "INIT systick error " + e.Message); }
            // Keep a reference to the IRQ line object alive; properties toggled at events.
            IRQ.Set(false);
            if(events.Count > 0) ScheduleNext();
        }

        private uint OnUartReadHook(uint value, long offset)
        {
            uartReads++;
            return value;
        }

        private uint OnUartWriteHook(uint value, long offset)
        {
            uartWrites++;
            return value;
        }

        private void OnSysTickLoadWrite(ICpuSupportingGdb c, ulong address, SysbusAccessWidth w, ulong value)
        {
            systickLoadWrites++;
        }

        private void OnUartChar(byte b)
        {
            var raw = Us();
            SyncNow();
            var synced = Us();
            rxBytes++;
            Log(synced, "RX raw=" + raw.ToString(CultureInfo.InvariantCulture)
                + " sync=" + synced.ToString(CultureInfo.InvariantCulture)
                + " b=" + b.ToString("X2", CultureInfo.InvariantCulture));
        }

        private void ScheduleNext()
        {
            if(nextEvent >= events.Count)
            {
                eventTimer.Enabled = false;
                return;
            }
            var now = Us();
            var delta = (long)(events[nextEvent].T - now);
            if(delta < 1) delta = 1;
            eventArmed = false;
            eventTimer.Enabled = false;
            eventTimer.Limit = (ulong)delta;
            eventTimer.Value = 0;
            eventArmed = true;
            eventTimer.Enabled = true;
        }

        private void OnEventTimer()
        {
            if(!eventArmed) return;
            eventArmed = false;
            eventTimer.Enabled = false;
            var now = Us();
            while(nextEvent < events.Count && events[nextEvent].T <= now + 1)
            {
                var ev = events[nextEvent++];
                if(ev.Kind == "REQ") SendRequest(ev.Seq);
                else if(ev.Kind == "IRQ") RaiseIrq(ev.Seq);
            }
            ScheduleNext();
        }

        private void SendRequest(int seq)
        {
            var bytes = new byte[] { (byte)seq, 0xA5, 0x5A, (byte)(seq ^ 0xFF) };
            for(var i = 0; i < bytes.Length; i++)
            {
                var raw = Us();
                SyncNow();
                var synced = Us();
                Log(synced, "TX req=" + seq.ToString(CultureInfo.InvariantCulture)
                    + " i=" + i.ToString(CultureInfo.InvariantCulture)
                    + " b=" + bytes[i].ToString("X2", CultureInfo.InvariantCulture));
                txBytes++;
                if(uart != null) uart.WriteChar(bytes[i]);
            }
        }

        private void RaiseIrq(int seq)
        {
            var raw = Us();
            SyncNow();
            var synced = Us();
            status = 1;
            lastRaiseUs = (long)synced;
            irqSeq = seq;
            IRQ.Set(true);
            Log(synced, "RAISE seq=" + seq.ToString(CultureInfo.InvariantCulture));
        }

        private void OnSample()
        {
            if(systickValue == null) return;
            try
            {
                var cur = (ulong)systickValue.GetValue(systick, null);
                if(haveLast && cur > lastValue) systickWraps++;
                lastValue = cur;
                haveLast = true;
            }
            catch(Exception) { }
        }

        private void OnCheckpoint()
        {
            if(!checkpoints) return;
            var t = Us();
            ulong instr = 0;
            try { if(instrProp != null) instr = (ulong)instrProp.Invoke(cpu, null); } catch(Exception) { }
            bool halted = false;
            try
            {
                var hp = cpu.GetType().GetProperty("IsHalted");
                if(hp != null) halted = (bool)hp.GetValue(cpu, null);
            }
            catch(Exception) { }
            Log(t, "CKPT t=" + t.ToString(CultureInfo.InvariantCulture)
                + " instr=" + instr.ToString(CultureInfo.InvariantCulture)
                + " wraps=" + systickWraps.ToString(CultureInfo.InvariantCulture)
                + " loadw=" + systickLoadWrites.ToString(CultureInfo.InvariantCulture)
                + " ur=" + uartReads.ToString(CultureInfo.InvariantCulture)
                + " uw=" + uartWrites.ToString(CultureInfo.InvariantCulture)
                + " rx=" + rxBytes.ToString(CultureInfo.InvariantCulture)
                + " tx=" + txBytes.ToString(CultureInfo.InvariantCulture)
                + " halted=" + (halted ? "1" : "0"));
        }

        private void SyncNow()
        {
            if(syncTime == null) return;
            try { syncTime.Invoke(cpu, null); } catch(Exception) { }
        }

        private double Us()
        {
            return machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
        }

        private void Log(double t, string text)
        {
            if(log != null) log.WriteLine(((long)t).ToString(CultureInfo.InvariantCulture) + " " + text);
        }
    }
}