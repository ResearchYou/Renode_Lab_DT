// Feasibility probe for GridSync: a disciplined clock (PHC) whose truth lives in the model.
// The model fires a "Sync" every 125 ms, stamps it itself, raises IRQ 62 after a host delay,
// and logs the true clock error every 10 ms. Offsets: see fw/src/main.c.
using System;
using System.Globalization;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class ClkProbe : IDoubleWordPeripheral, IKnownSize
    {
        public ClkProbe(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000, this, "tick", 1, Direction.Ascending,
                true, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTick;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;
        public int OscPpb { get; set; }
        public string LogPath { get; set; }

        public void Reset() { }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: IRQ.Set(false); return seq;
            case 0x04: latched = PhcNow(); return (uint)latched;
            case 0x08: return (uint)(latched >> 32);
            case 0x10: return (uint)t1;
            case 0x14: return (uint)(t1 >> 32);
            case 0x18: return (uint)t2;
            case 0x1C: return (uint)(t2 >> 32);
            case 0x30: return (uint)TrueNs();
            case 0x34: return (uint)TimeInterval.TicksPerSecond;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0x20) { Rebase(); adjPpb = (int)value; }
            if(offset == 0x24) { stepLo = value; }
            if(offset == 0x28) { Rebase(); phase += (long)(((ulong)value << 32) | stepLo); steps++; }
        }

        private long TrueNs()
        {
            var e = machine.ElapsedVirtualTime.TimeElapsed;
            return (long)((decimal)e.Ticks * 1000000000m / (decimal)TimeInterval.TicksPerSecond);
        }

        private long PhcAt(long t)
        {
            var dt = t - baseT;
            return phase + dt + (long)((decimal)dt * (OscPpb + adjPpb) / 1000000000m);
        }

        private long PhcNow() { return PhcAt(TrueNs()); }
        private void Rebase() { var t = TrueNs(); phase = PhcAt(t); baseT = t; }

        private void OnTick()
        {
            ticks++;
            var t = TrueNs();
            if(ticks % 125 == 0)
            {
                t1 = t + Epoch;      // the grandmaster's stamp
                t2 = PhcAt(t + 5000); // 5 us of path delay
                pendingAt = ticks + 1;
            }
            if(ticks == pendingAt) { seq++; IRQ.Set(true); }
            if(ticks % 10 == 0 && LogPath != null)
            {
                if(log == null) { log = new StreamWriter(LogPath, false); log.AutoFlush = true; }
                log.WriteLine(string.Format(CultureInfo.InvariantCulture, "{0},{1},{2},{3}", t,
                    PhcAt(t) - t - Epoch, adjPpb, steps));
            }
        }

        private const long Epoch = 1790000000L * 1000000000L;
        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private StreamWriter log;
        private long phase, baseT, t1, t2, latched;
        private int adjPpb, steps;
        private uint seq, stepLo;
        private long ticks, pendingAt = -1;
    }
}
