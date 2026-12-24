// Feasibility probe for GaraVoce: a C# codec that is its own bus master (ping-pong DMA),
// clocked at 1 kHz (one 16-sample burst per tick), with a level IRQ. It logs, for every half
// buffer, the virtual time and the executed instructions between the IRQ and the DONE write.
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
    public class ProbeCodec : IDoubleWordPeripheral, IKnownSize
    {
        public ProbeCodec(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000, this, "burst", 1, Direction.Ascending,
                false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnBurst;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;
        public string OutPath { get; set; }

        public void Reset() { timer.Reset(); IRQ.Set(false); }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0x04) { var p = pending; pending = 0; IRQ.Set(false); return p; }
            return offset == 0 ? 0x43444331u : 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x08: rx = value; break;
            case 0x0C: tx = value; break;
            case 0x10: timer.Enabled = value != 0; break;
            case 0x14:
                Sync();
                log.WriteLine("half={0} us={1:F3} instr={2}", value, Us() - irqUs, Instr() - irqInstr);
                log.Flush();
                break;
            }
        }

        private void OnBurst()
        {
            if(log == null) { log = new StreamWriter(OutPath, false); }
            var b = new byte[32];
            for(var i = 0; i < 16; i++)
            {
                var v = (short)(8000.0 * Math.Sin(2 * Math.PI * 1000.0 * n++ / 16000.0));
                b[2 * i] = (byte)v; b[2 * i + 1] = (byte)(v >> 8);
            }
            var bus = machine.SystemBus;
            var back = bus.ReadBytes((ulong)(tx + pos * 32), 32);
            for(var i = 0; i < 16; i++) { peak = Math.Max(peak, Math.Abs((int)(short)(back[2 * i] | back[2 * i + 1] << 8))); }
            bus.WriteBytes(b, (ulong)(rx + pos * 32));
            pos = (pos + 1) % 16;
            if(pos % 8 == 0)
            {
                pending |= pos == 8 ? 1u : 2u;
                irqUs = Us(); irqInstr = Instr();
                IRQ.Set(true);
            }
        }

        public int Peak => peak;
        private double Us() { return machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds * 1000.0; }
        private ICPU Cpu() { return machine.SystemBus.GetCPUs().First(); }
        private ulong Instr()
        {
            var p = Cpu().GetType().GetProperty("ExecutedInstructions");
            return p == null ? 0 : Convert.ToUInt64(p.GetValue(Cpu()));
        }
        private void Sync()
        {
            var m = Cpu().GetType().GetMethod("SyncTime", Type.EmptyTypes);
            if(m == null) { this.Log(LogLevel.Warning, "no SyncTime"); return; }
            m.Invoke(Cpu(), null);
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private StreamWriter log;
        private uint rx, tx, pending;
        private int pos, peak;
        private long n;
        private double irqUs;
        private ulong irqInstr;
    }
}
