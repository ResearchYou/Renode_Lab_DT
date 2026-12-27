// sa01 probe model: logs "<t_us> PIN <n> <v>" for eight outputs (after SyncTime, as the
// scenarios' models do) and drives one input with two 20 us pulses 100 us apart every 100 ms,
// logged as "<t_us> DRV".
using System;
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
    public class TickProbe : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        public TickProbe(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "drive", 1,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnEvent;
            timer.Enabled = false;
        }

        public GPIO drive { get; } = new GPIO();

        public long Size => 0x100;

        public string LogPath
        {
            get { return path; }
            set
            {
                path = value;
                writer = new StreamWriter(value, false) { AutoFlush = true };
                // first pulse at 1.0502 s
                step = 0;
                timer.Limit = 1050200;
                timer.Value = 0;
                timer.Enabled = true;
            }
        }

        public void Reset() { }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }

        public void OnGPIO(int number, bool value)
        {
            if(writer == null || number < 0 || number >= 8 || state[number] == value)
            {
                return;
            }
            state[number] = value;
            if(cpu == null)
            {
                cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
                syncTime = cpu?.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            }
            syncTime?.Invoke(cpu, null);
            writer.WriteLine("{0} PIN {1} {2}", Now(), number, value ? 1 : 0);
        }

        private void OnEvent()
        {
            // rise, +20 us fall, +80 us rise, +20 us fall, then 99880 us to the next pair
            var rise = step % 2 == 0;
            drive.Set(rise);
            if(rise)
            {
                writer.WriteLine("{0} DRV", Now());
            }
            timer.Limit = step % 4 == 1 ? 80UL : step % 4 == 3 ? 99880UL : 20UL;
            step++;
        }

        private string Now()
        {
            return ((long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds))
                .ToString(CultureInfo.InvariantCulture);
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly bool[] state = new bool[8];
        private StreamWriter writer;
        private string path;
        private ICPU cpu;
        private MethodInfo syncTime;
        private int step;
    }
}
