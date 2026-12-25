// The trusted audio codec of the GaraVoce cabinet: it plays capture.s16 into the firmware's rx buffer and
// records what it fetches from the firmware's tx buffer. It is its own bus master (a DMA of its own).
//
// It runs from power-on by its own clock, whatever the firmware does. Every millisecond is one burst:
//   1. the 16 samples captured during the last millisecond go to rx at the position,
//   2. the position moves on by 16 samples (256 samples, then round),
//   3. the 16 samples at the new position are fetched from tx; they are played during the next millisecond,
//   4. if the move ended a half of the buffer, STATUS gets HALF0 or HALF1 and the interrupt is raised.
// So a half is free for exactly 8 ms from its interrupt: then its first samples are fetched. The path from
// input to output is 256 samples long.
//
// All evidence is written here, in the simulator's process: dac.s16 (what was fetched) and events.log. The
// Python side is codec_twin.py: change both.
using System;
using System.Globalization;
using System.IO;
using System.Linq;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class GaraCodec : IDoubleWordPeripheral, IKnownSize
    {
        public GaraCodec(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000, this, "burst", 1, Direction.Ascending,
                false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnBurst;
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x100;

        // Where dac.s16 and events.log go; set it before Capture.
        public string Logs { get; set; }

        // Clock losses "from:position:bursts,..." (level 2): at the first burst at that position (0 to 15) from
        // that burst on, the codec stands still for so many bursts.
        public string Losses
        {
            get { return losses; }
            set
            {
                losses = value;
                lossList = value.Split(',').Select(part => part.Split(':').Select(int.Parse).ToArray()).ToArray();
            }
        }

        // Gains "burst:gain,..." in q12 (level 2): the register changes when a half is filled.
        public string Gains
        {
            get { return gains; }
            set
            {
                gains = value;
                gainList = value.Split(',').Select(part => part.Split(':').Select(int.Parse).ToArray()).ToArray();
            }
        }

        // Setting the file starts the clock. The run is as long as the file.
        public string Capture
        {
            get { return capturePath; }
            set
            {
                capturePath = value;
                capture = File.ReadAllBytes(value);
                bursts = capture.Length / BurstBytes;
                dac = new FileStream(Path.Combine(Logs, "dac.s16"), FileMode.Create);
                events = new StreamWriter(Path.Combine(Logs, "events.log"), false) { AutoFlush = true };
                Event("BOOT bursts=" + N(bursts));
                dac.Write(silence, 0, BurstBytes);      // the millisecond before the first burst
                timer.Enabled = true;
            }
        }

        // The firmware reset its chip: the codec's clock does not stop, its DMA does.
        public void Reset()
        {
            if(events != null) { Event("RESET " + N(tick)); }
            Halt();
            rx = tx = 0;
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case 0x00: return 0x47564F43;
            case 0x04:
                var flags = pending;
                pending = 0;
                IRQ.Set(false);
                return flags;
            case 0x18: return gain;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
            case 0x08: rx = Buffer(value, "rx"); break;
            case 0x0C: tx = Buffer(value, "tx"); break;
            case 0x10: Control(value); break;
            case 0x14: Done(value); break;
            }
        }

        private void Control(uint value)
        {
            if((value & 1) == 0) { if(running) { Event("STOP " + N(tick)); } Halt(); return; }
            if(running || ended) { return; }
            if(rx == 0 || tx == 0) { Event("REFUSED run without buffers"); return; }
            running = true;
            Event("RUN " + N(tick));
        }

        private void Halt()
        {
            running = false;
            position = 0;
            pending = 0;
            final[0] = final[1] = null;
            IRQ.Set(false);
        }

        // An address the codec can use: 4-byte aligned, all 512 bytes in the 128 KiB SRAM.
        private uint Buffer(uint address, string name)
        {
            if(address % 4 == 0 && address >= Sram && address <= Sram + SramSize - BufferBytes) { return address; }
            Event("REFUSED " + name + " address 0x" + address.ToString("X8"));
            return 0;
        }

        private void Done(uint half)
        {
            Sync();
            if(half > 1 || !running) { Event("REFUSED done " + N(half)); return; }
            Event("DONE " + N(half) + " " + N(tick) + " " + (Us() - lastBurstUs).ToString("F3", CultureInfo.InvariantCulture));
            if(standing == 0) { final[half] = machine.SystemBus.ReadBytes(tx + half * HalfBytes, HalfBytes); }
        }

        private void OnBurst()
        {
            if(ended) { return; }
            var played = silence;
            if(running && !Stands()) { played = Transfer(); }
            dac.Write(played, 0, BurstBytes);
            lastBurstUs = Us();
            tick++;
            if(tick == bursts)
            {
                Event("END " + N(tick));
                ended = true;
                dac.Dispose();
                timer.Enabled = false;
            }
        }

        private byte[] Transfer()
        {
            var bus = machine.SystemBus;
            var heard = new byte[BurstBytes];
            Array.Copy(capture, tick * BurstBytes, heard, 0, BurstBytes);
            bus.WriteBytes(heard, (ulong)(rx + position * BurstBytes));
            position = (position + 1) % 16;
            var played = bus.ReadBytes((ulong)(tx + position * BurstBytes), BurstBytes);
            var half = position / 8;
            var part = position % 8;
            if(final[half] != null && !played.SequenceEqual(final[half].Skip(part * BurstBytes).Take(BurstBytes)))
            {
                Event("CHANGED " + N(half) + " " + N(tick));
            }
            if(part == 7) { final[half] = null; }       // its last samples are fetched
            if(part == 0)
            {
                var filled = 1 - half;
                pending |= 1u << filled;
                Event("FILL " + N(filled) + " " + N(tick));
                foreach(var change in gainList) { if(change[0] <= tick) { gain = (uint)change[1]; } }
                IRQ.Set(true);
            }
            return played;
        }

        private bool Stands()
        {
            if(standing > 0)
            {
                standing--;
                if(standing == 0) { Event("BACK " + N(tick)); }
            }
            else if(nextLoss < lossList.Length && tick >= lossList[nextLoss][0] && position == lossList[nextLoss][1])
            {
                // The firmware hears of the loss now, while nothing plays: at the return it would be too
                // late, for the first burst fetches tx before any instruction runs.
                standing = lossList[nextLoss++][2];
                Event("LOST " + N(tick));
                position = 0;
                final[0] = final[1] = null;
                pending = 4;
                IRQ.Set(true);
            }
            return standing > 0;
        }

        // END is the last line, also when the firmware goes on.
        private void Event(string line) { if(!ended) { events.Write(line + "\n"); } }
        private static string N(long value) { return value.ToString(CultureInfo.InvariantCulture); }
        private double Us() { return machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds * 1000.0; }

        // Bring virtual time up to the instruction that wrote the register.
        private void Sync()
        {
            var cpu = machine.SystemBus.GetCPUs().First();
            cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes).Invoke(cpu, null);
        }

        private const int BurstBytes = 32;
        private const int HalfBytes = 256;
        private const int BufferBytes = 512;
        private const uint Sram = 0x20000000;
        private const uint SramSize = 128 * 1024;

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly byte[] silence = new byte[BurstBytes];
        private readonly byte[][] final = new byte[2][];    // a half as it was at DONE, until it is played
        private int[][] lossList = new int[0][], gainList = new int[0][];
        private string losses, gains, capturePath;
        private uint gain = 4096;
        private int nextLoss, standing;
        private byte[] capture;
        private FileStream dac;
        private StreamWriter events;
        private uint rx, tx, pending;
        private int bursts, tick, position;
        private bool running, ended;
        private double lastBurstUs;
    }
}
