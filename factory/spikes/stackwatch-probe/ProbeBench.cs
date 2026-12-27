// sw01 probe bench at sysbus 0x50000000: a store that keeps its words across machine Reset and can
// be cut after the n-th word written since the arm, a pointer injector on an NVIC line, bench-timed
// resets, a pump register and a mark register. Every access is logged with synced virtual time.
//   0x0000..0x0FFF store words
//   0x1000 PTR (read arms the cut when CutAfter >= 0)   0x1004 MODE   0x1008 BOOT (resets seen)
//   0x100C PUMP (write)   0x1100 + 4*tag  MARK (write)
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
    public class ProbeBench : IDoubleWordPeripheral, IKnownSize
    {
        public ProbeBench(IMachine machine)
        {
            this.machine = machine;
            tick = new LimitTimer(machine.ClockSource, 1000000, this, "tick", 100,
                Direction.Ascending, true, WorkMode.Periodic, true, true, 1);
            tick.LimitReached += OnTick;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size { get { return 0x2000; } }

        public string LogPath { get { return ""; } set { log = new StreamWriter(value, false) { AutoFlush = true }; } }
        public uint Mode { get; set; }
        public uint Ptr { get; set; }
        public long IrqAtUs { get; set; }
        public int CutAfter { get; set; } = -1;
        public long ProgramUs { get; set; }
        public string ResetTimes
        {
            get { return ""; }
            set { resets = new Queue<long>(value.Split(',').Select(s => long.Parse(s, CultureInfo.InvariantCulture))); }
        }

        public void Reset()
        {
            // Called by machine Reset: the store's content is what the trusted side reads now.
            Log("RESET boot=" + boot + " store=" + string.Join(",", words.Take(32).Select(w => w.ToString("x8"))));
            boot++;
            armed = false;
            cutDone = false;
            busyUntil = 0;
            IRQ.Set(false);
        }

        private void OnTick()
        {
            var us = (long)Us();
            if(IrqAtUs > 0 && boot == 0 && us >= IrqAtUs)
            {
                IrqAtUs = 0;
                Log("IRQ_RAISE");
                IRQ.Set(true);
            }
            if(resets.Count > 0 && us >= resets.Peek())
            {
                resets.Dequeue();
                Log("BENCH_RESET");
                machine.RequestReset();
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            Sync();
            if(offset < 0x1000) return words[offset / 4];
            switch(offset)
            {
            case 0x1000:
                IRQ.Set(false);
                if(CutAfter >= 0 && boot == 0) { armed = true; written = 0; }
                Log("PTR_READ ptr=" + Ptr.ToString("x8") + " armed=" + armed);
                return Ptr;
            case 0x1004: return Mode;
            case 0x1008: return boot;
            case 0x1010: return Us() < busyUntil ? 1u : 0u;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Sync();
            if(offset < 0x1000)
            {
                if(Us() < busyUntil)
                {
                    Log("BUSY_DROP " + (offset / 4) + " " + value.ToString("x8"));
                    return;
                }
                busyUntil = Us() + ProgramUs;
                var drop = false;
                if(armed)
                {
                    written++;
                    drop = written > CutAfter;
                }
                if(!drop) words[offset / 4] = value;
                Log((drop ? "DROP " : "STORE ") + (offset / 4) + " " + value.ToString("x8"));
                if(drop && !cutDone)
                {
                    cutDone = true;
                    Log("CUT_RESET");
                    machine.RequestReset();
                }
                return;
            }
            if(offset == 0x100C) { Log("PUMP " + value); return; }
            if(offset >= 0x1100 && offset < 0x1200) Log("MARK " + ((offset - 0x1100) / 4) + " " + value.ToString("x8"));
        }

        private void Sync()
        {
            if(syncTime == null)
            {
                var cpu = machine.SystemBus.GetCPUs().First();
                cpuObj = cpu;
                syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            }
            if(syncTime != null) syncTime.Invoke(cpuObj, null);
        }

        private double Us() { return machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }

        private void Log(string text)
        {
            if(log != null) log.WriteLine(((long)Us()).ToString(CultureInfo.InvariantCulture) + " " + text);
        }

        private readonly IMachine machine;
        private readonly LimitTimer tick;
        private readonly uint[] words = new uint[1024];
        private Queue<long> resets = new Queue<long>();
        private StreamWriter log;
        private MethodInfo syncTime;
        private object cpuObj;
        private uint boot;
        private bool armed;
        private bool cutDone;
        private int written;
        private double busyUntil;
    }
}
