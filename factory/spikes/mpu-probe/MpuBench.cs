// mu01/mu02 bench at sysbus 0x50000000: mark/pump/generation registers plus a word store.
//   0x0000..0x0FFF store words   0x100C PUMP (write)
//   0x1024 GEN (write: logs PLUGIN generation)   0x1028 DONE (write: logs final count)
//   0x1040..0x1064 ten CASE fields, 0x1070 logs them as one CASE line (write)
//   0x1100 + 4*tag MARK (write)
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
    public class MpuBench : IDoubleWordPeripheral, IKnownSize
    {
        public MpuBench(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size { get { return 0x2000; } }

        public string LogPath { get { return ""; } set { log = new StreamWriter(value, false) { AutoFlush = true }; } }
        public uint Mode { get; set; }

        public void Reset()
        {
            Log("RESET boot=" + boot);
            boot++;
        }

        public uint ReadDoubleWord(long offset)
        {
            Sync();
            if(offset < 0x1000) return words[offset / 4];
            switch(offset)
            {
            case 0x1004: return Mode;
            case 0x1008: return boot;
            case 0x1028: return pluginGens;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            Sync();
            if(offset < 0x1000)
            {
                words[offset / 4] = value;
                Log("STORE " + (offset / 4) + " " + value.ToString("x8"));
                return;
            }
            if(offset == 0x100C) { Log("PUMP " + value); return; }
            if(offset == 0x1024)
            {
                pluginGens++;
                Log("PLUGIN gen=" + value + " count=" + pluginGens);
                return;
            }
            if(offset == 0x1028)
            {
                Log("DONE plugin_gens=" + pluginGens + " value=" + value);
                return;
            }
            if(offset >= 0x1040 && offset < 0x1068)
            {
                fields[(offset - 0x1040) / 4] = value;
                return;
            }
            if(offset == 0x1070)
            {
                Log("CASE id=" + fields[0] + " faulted=" + fields[1] + " reason=" + fields[2].ToString("x")
                    + " mmfar=" + fields[3].ToString("x8") + " target=" + fields[4].ToString("x8")
                    + " before=" + fields[5].ToString("x8") + " after=" + fields[6].ToString("x8")
                    + " done=" + fields[7].ToString("x8") + " seen=" + fields[8].ToString("x8")
                    + " named=" + fields[9]);
                return;
            }
            if(offset >= 0x1100 && offset < 0x1200)
            {
                Log("MARK " + ((offset - 0x1100) / 4) + " " + value.ToString("x8"));
            }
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
        private readonly uint[] words = new uint[1024];
        private readonly uint[] fields = new uint[10];
        private StreamWriter log;
        private MethodInfo syncTime;
        private object cpuObj;
        private uint boot;
        private uint pluginGens;
    }
}