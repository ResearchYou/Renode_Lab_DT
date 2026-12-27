// StackWatch Q5 trusted injector: a 16-byte register block at sysbus 0x50000000.
// On each boot the first read of STATUS arms the timer selected by the draw index (drawn
// virtual times 2, 4, 6, 8, 10 ms); when it fires it hands out the next drawn pointer/op and
// logs the virtual time. The five target addresses come from the trusted resc in MRAM 0x60000010.
//   0x00 PTR, 0x04 OP (1=store, 2=call), 0x08 STATUS bit0 ready, 0x0C DRAW index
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
    public class Injector : IDoubleWordPeripheral, IKnownSize
    {
        private readonly IMachine machine;
        private readonly LimitTimer[] timers = new LimitTimer[5];
        private StreamWriter log;
        private string logPath;
        private uint ptr;
        private uint op;
        private bool ready;
        private bool armed;
        private static int drawIndex;
        private const int Draws = 5;

        public Injector(IMachine machine)
        {
            this.machine = machine;
            for(int i = 0; i < 5; i++)
            {
                timers[i] = new LimitTimer(machine.ClockSource, 1000000, this, "inject" + i,
                    (ulong)(2000 + 2000 * i), Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            }
            timers[0].LimitReached += OnTimer0;
            timers[1].LimitReached += OnTimer1;
            timers[2].LimitReached += OnTimer2;
            timers[3].LimitReached += OnTimer3;
            timers[4].LimitReached += OnTimer4;
        }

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
                }
            }
        }

        public void Reset()
        {
            for(int i = 0; i < 5; i++) timers[i].Enabled = false;
            ready = false;
            armed = false;
        }

        private void OnTimer0() { OnTimer(0); }
        private void OnTimer1() { OnTimer(1); }
        private void OnTimer2() { OnTimer(2); }
        private void OnTimer3() { OnTimer(3); }
        private void OnTimer4() { OnTimer(4); }

        private void OnTimer(int which)
        {
            timers[which].Enabled = false;
            if(which != drawIndex || drawIndex >= Draws)
            {
                ready = false;
                return;
            }
            int d = drawIndex;
            uint baseAddr = (uint)machine.SystemBus.ReadDoubleWord(0x60000010u);
            uint target = baseAddr + (uint)(2 * d);
            op = 2;
            ptr = target | 1u;
            ready = true;
            var t = (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
            var line = t.ToString(CultureInfo.InvariantCulture) + " INJECT draw=" + d.ToString(CultureInfo.InvariantCulture)
                + " ptr=0x" + ptr.ToString("X8", CultureInfo.InvariantCulture)
                + " target=0x" + target.ToString("X8", CultureInfo.InvariantCulture)
                + " op=" + (op == 1 ? "store" : "call");
            Console.WriteLine("MODEL " + line);
            if(log != null) log.WriteLine(line);
            drawIndex++;
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00:
                return ptr;
            case 0x04:
                return op;
            case 0x08:
                if(!armed && drawIndex < Draws)
                {
                    armed = true;
                    timers[drawIndex].Reset();
                    timers[drawIndex].Enabled = true;
                }
                return ready ? 1u : 0u;
            case 0x0C:
                return (uint)drawIndex;
            default:
                return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
        }

        public long Size { get { return 0x100; } }
    }
}
