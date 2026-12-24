// Feasibility probe for PinVault: a C# keypad/bolt hub on an nRF52840. It presents PIN
// entries, measures the instructions from the SUBMIT interrupt and from the first digit read
// to the RESULT write, and cuts the power (machine reset) at a RESULT write or at the n-th
// program command of its own non-volatile store, which only clears bits and is kept.
using System;
using System.IO;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class ProbeLock : IDoubleWordPeripheral, IKnownSize
    {
        public ProbeLock(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000, this, "entry", 20, Direction.Ascending,
                true, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnEntry;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;
        public string OutPath { get; set; }
        public int CutAt { get; set; }
        public int CutAtProgram { get; set; }

        // A power cut resets the participant's machine, not the test rig: keep the counters.
        public void Reset()
        {
            IRQ.Set(false);
            if(cut) { log.WriteLine("reset: writes after the cut={0}", late); log.Flush(); }
            cut = false;
            late = 0;
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0x04) { IRQ.Set(false); return (uint)entry; }
            if(offset >= 0x10 && offset < 0x28)
            {
                if(offset == 0x10) { readInstr = Instr(); }
                var d = (int)(offset - 0x10) / 4;
                return (uint)(d < good ? d + 1 : 9);
            }
            if(offset == 0x40 + 0x10) { return nvAddr < Words ? nv[nvAddr] : 0; }
            if(offset == 0x40) { return (uint)(entry / 100 % 2); }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(log == null) { log = new StreamWriter(OutPath, false); }
            if(cut) { late++; return; }
            if(offset == 0x44) { nvAddr = value; }
            if(offset == 0x48)
            {
                programs++;
                var torn = programs == CutAtProgram;
                nv[nvAddr] &= torn ? value | 0xFFFF0000u : value;
                if(torn) { log.WriteLine("torn program {0} addr={1} now={2:X}", programs, nvAddr, nv[nvAddr]); Cut(); }
            }
            if(offset == 0x30)
            {
                var now = Instr();
                log.WriteLine("entry={0} mode={1} good={2} fromirq={3} fromread={4} result={5}", entry,
                    entry / 100 % 2, good, now - irqInstr, now - readInstr, value);
                log.Flush();
                if(entry == CutAt) { Cut(); }
            }
            if(offset == 0x34) { log.WriteLine("boot count={0} noinit={1:X} us={2}", value & 0xFFFF, value >> 16, Us()); log.Flush(); }
        }

        private void OnEntry()
        {
            if(log == null) { log = new StreamWriter(OutPath, false); }
            entry++;
            good = entry % 7;
            irqInstr = Instr();
            IRQ.Set(true);
        }

        private void Cut()
        {
            log.WriteLine("cut at {0}", Us());
            log.Flush();
            cut = true;
            machine.RequestReset();
        }

        private double Us() { return machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds * 1000.0; }
        private ICPU Cpu() { return machine.SystemBus.GetCPUs().First(); }
        private ulong Instr()
        {
            var p = Cpu().GetType().GetProperty("ExecutedInstructions");
            return p == null ? 0 : Convert.ToUInt64(p.GetValue(Cpu()));
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private StreamWriter log;
        private readonly uint[] nv = Enumerable.Repeat(0xFFFFFFFFu, Words).ToArray();
        private const int Words = 65536;
        private uint nvAddr;
        private bool cut;
        private int entry, good, programs, late;
        private ulong irqInstr, readInstr;
    }
}
