// PinLog (sk03 TimeCage probe): logs every edge of the stm32f4_disco gpioPortB pins 0..3
// with virtual microseconds, after SyncTime (as undaverde SignalHead / QuadPlant do) so
// edges inside a quantum carry the executed-cycle time, not the quantum boundary.
//
// Load with
//   include @/work/p/PinLog.cs
//   machine LoadPlatformDescriptionFromString "pinlog: Miscellaneous.PinLog @ sysbus 0x50000000"
//   machine LoadPlatformDescriptionFromString "gpioPortB: { 0 -> pinlog@0; 1 -> pinlog@1; 2 -> pinlog@2; 3 -> pinlog@3 }"
//   sysbus.pinlog LogPath "/workspace/output/pin.log"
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
    public class PinLog : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        private readonly IMachine machine;

        public long Size => 0x100;

        public uint ReadDoubleWord(long offset)
        {
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
        }
        private readonly bool[] state = new bool[8];
        private StreamWriter log;
        private string logPath;
        private ICPU cpu;
        private MethodInfo syncTime;

        public PinLog(IMachine machine)
        {
            this.machine = machine;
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
                    Console.WriteLine("PINLOG " + value);
                }
            }
        }

        public void Reset()
        {
        }

        public void OnGPIO(int number, bool value)
        {
            if(number < 0 || number >= 8) return;
            if(state[number] == value) return;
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

        // Sub-quantum virtual time: inside a quantum the machine clock stands still until
        // SyncTime advances it to the executed cycles.
        private void SyncProcessorTime()
        {
            if(cpu == null)
            {
                cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
                syncTime = cpu == null ? null : cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            }
            if(syncTime == null)
            {
                Console.WriteLine("PINLOG: no SyncTime on CPU");
            }
            else
            {
                syncTime.Invoke(cpu, null);
            }
        }
    }
}