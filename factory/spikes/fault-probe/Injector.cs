// StackWatch Q5 trusted injector: a 16-byte register block at sysbus 0x50000000.
// On each boot (after Reset) the first read of STATUS arms a one-shot timer; when it fires it
// hands out the next drawn (pointer, operation) with its virtual time in the model log.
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
        private readonly LimitTimer timer;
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
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "inject", 5000,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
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
            timer.Enabled = false;
            ready = false;
            armed = false;
        }

        private void OnTimer()
        {
            if(drawIndex >= Draws)
            {
                ready = false;
                return;
            }
            int d = drawIndex;
            if((d & 1) == 0)
            {
                op = 1;
                ptr = 0x30000200u + (uint)d * 0x100u;
            }
            else
            {
                op = 2;
                ptr = 0x30000301u + (uint)d * 0x100u;
            }
            ready = true;
            var t = (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
            var line = t.ToString(CultureInfo.InvariantCulture) + " INJECT draw=" + d.ToString(CultureInfo.InvariantCulture)
                + " ptr=0x" + ptr.ToString("X8", CultureInfo.InvariantCulture)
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
                Console.WriteLine("MODEL_READ ptr draw=" + (drawIndex - 1).ToString(CultureInfo.InvariantCulture) + " v=0x" + ptr.ToString("X8"));
                return ptr;
            case 0x04:
                return op;
            case 0x08:
                if(!armed && drawIndex < Draws)
                {
                    armed = true;
                    timer.Reset();
                    timer.Enabled = true;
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