// Review probe: a C# peripheral with a LimitTimer on the machine clock and a level IRQ to the
// NVIC. SEQ (0x0) counts samples, STATUS (0x4) returns the samples pending since the last read,
// clears them and drops the IRQ, TICKS (0x8) counts timer callbacks, CTRL (0xC) bit 0 enables
// the timer, DIV (0x10) = timer ticks per sample.
//   include @TickIrq.cs
//   machine LoadPlatformDescriptionFromString "hub: Miscellaneous.TickIrq @ sysbus 0x50000000 { IRQ -> nvic@62 }"
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class TickIrq : IDoubleWordPeripheral, IKnownSize
    {
        public TickIrq(IMachine machine)
        {
            timer = new LimitTimer(machine.ClockSource, 1000, this, "tick", 1, Direction.Ascending,
                false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTick;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;
        public uint Ticks => ticks;
        public uint Seq => seq;

        public void Reset()
        {
            timer.Reset();
            ticks = 0;
            seq = 0;
            pending = 0;
            divider = 1;
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x0:
                return seq;
            case 0x4:
                var p = pending;
                pending = 0;
                IRQ.Set(false);
                return p;
            case 0x8:
                return ticks;
            default:
                return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == 0xC)
            {
                timer.Enabled = (value & 1) != 0;
                this.Log(LogLevel.Info, "CTRL {0} div={1}", value, divider);
            }
            else if(offset == 0x10)
            {
                divider = value == 0 ? 1u : value;
            }
        }

        private void OnTick()
        {
            ticks++;
            if(ticks % divider == 0)
            {
                seq++;
                pending++;
                IRQ.Set(true);
            }
        }

        private readonly LimitTimer timer;
        private uint ticks, seq, pending, divider = 1;
    }
}
