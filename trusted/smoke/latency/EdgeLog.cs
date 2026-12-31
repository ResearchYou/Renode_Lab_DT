// Step 2 EdgeLog: logs every edge of PD0..PD5 after SyncTime, and carries the mode word the
// measuring firmware reads at 0x50000000.
using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class EdgeLog : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        private readonly IMachine machine;
        private readonly bool[] state = new bool[6];
        private readonly bool[] seen = new bool[6];
        private StreamWriter log;
        private ICPU cpu;
        private MethodInfo syncTime;
        private int mode;
        public long Size => 0x100;

        public EdgeLog(IMachine machine) { this.machine = machine; }

        public int Mode
        {
            get { return mode; }
            set { mode = value; }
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
                    Console.WriteLine("EDGELOG " + value);
                }
            }
        }
        private string logPath;

        public uint ReadDoubleWord(long offset) { return offset == 0 ? (uint)mode : 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public void Reset() { }

        public void OnGPIO(int number, bool value)
        {
            if(number < 0 || number >= 6) return;
            if(seen[number] && state[number] == value) return;
            seen[number] = true;
            state[number] = value;
            SyncProcessorTime();
            var t = (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
            if(log != null)
            {
                log.Write(t.ToString(CultureInfo.InvariantCulture));
                log.Write(" PIN ");
                log.Write(number.ToString(CultureInfo.InvariantCulture));
                log.WriteLine(value ? " 1" : " 0");
            }
        }

        private void SyncProcessorTime()
        {
            if(cpu == null)
            {
                cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
                syncTime = cpu == null ? null : cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            }
            if(syncTime != null) syncTime.Invoke(cpu, null);
        }
    }
}
