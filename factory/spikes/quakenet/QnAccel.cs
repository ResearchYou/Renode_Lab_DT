// QuakeNet memory-mapped accelerometer (qn-sp4, Q3): the cheap sensor path under serial
// execution. Started from the review probe factory/spikes/csharp-irq-probe/TickIrq.cs, whose
// LimitTimer, level IRQ dropped on a read and { IRQ -> nvic@62 } wiring are verified in Renode
// 1.16.1 (run cz-tickirq1).
//
//   include @QnAccel.cs
//   machine LoadPlatformDescriptionFromString "acc: Miscellaneous.QnAccel @ sysbus 0x50001000 { IRQ -> nvic@62 }"
//   sysbus.acc Path @/abs/pattern.resd        (before the first RunFor)
//
// A timer on the machine clock produces one sample per PeriodMs (of virtual time) from the
// RESD file, starting StartMs after CTRL bit 0 is set (that is after boot, so the kernel and
// the ISR are up). 0 holds the last sample, which a chip does too. A 32-sample FIFO holds the
// samples not yet popped, and CTRL (0x00) starts and stops the timer. A level IRQ (IRQ, on
// nvic line 62) goes high when Threshold samples wait and drops when fewer than Threshold do,
// like the STATUS read of the quad hub: reading COUNT returns how many wait and drops it. X
// (0x04), Y (0x08) and Z (0x0C) are the oldest sample in micro-g; the read of Z pops it, so
// reading COUNT and then all three axes gives one sample without a race. Reset keeps Path,
// StartMs and Threshold, so the RESD feed survives the machine warm reset that starts the run.
using System;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Exceptions;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class QnAccel : IDoubleWordPeripheral, IKnownSize
    {
        public QnAccel(IMachine machine)
        {
            timer = new LimitTimer(machine.ClockSource, 1000, this, "sample", 1, Direction.Ascending,
                false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTick;
            samples = new int[FifoSize * Axes];
        }

        public GPIO IRQ { get; } = new GPIO();
        public long Size => 0x20;

        public uint Count { get; private set; }
        public ulong Ticks { get; private set; }
        public ulong Underruns { get; private set; }

        // String setters, so the monitor takes "@file.resd" as one word and gives an error
        // message instead of a type error. The file is read on the first tick.
        public string Path
        {
            get { return path; }
            set
            {
                resd = null;
                path = value;
            }
        }

        public string StartMs
        {
            get { return startMs.ToString(); }
            set
            {
                var ms = uint.Parse(value);
                if(timer.Enabled || Ticks > 0)
                {
                    throw new RecoverableException("StartMs must be set before CTRL enables the timer");
                }
                startMs = ms;
            }
        }

        public string Threshold
        {
            get { return threshold.ToString(); }
            set
            {
                var t = uint.Parse(value);
                if(t < 1 || t > FifoSize)
                {
                    throw new RecoverableException("Threshold is 1 to " + FifoSize);
                }
                threshold = t;
            }
        }

        public void Reset()
        {
            timer.Reset();
            samples = new int[FifoSize * Axes];
            Count = 0;
            head = 0;
            Ticks = 0;
            Underruns = 0;
            IRQ.Set(false);
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
            case CtrlOffset:
                return timer.Enabled ? 1u : 0u;
            case CountOffset:
                // the handshake a STATUS read does in the quad hub: the ISR now owns the samples
                IRQ.Set(false);
                return Count;
            // No sample yet answers 0, as a chip's reset value; the pop of Z still happens.
            case XOffset:
            case YOffset:
            case ZOffset:
                var axis = (int)((offset - XOffset) / 4);
                var value = Count > 0 ? (uint)samples[head * Axes + axis] : 0u;
                if(offset == ZOffset && Count > 0)
                {
                    Pop();
                }
                return value;
            default:
                return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == CtrlOffset)
            {
                // the first period runs to StartMs, so counting starts that long after this write
                StartDelta = (int)Math.Max(0, (long)startMs - (long)Ticks * (long)Math.Max(1u, PeriodMs));
                timer.Limit = (ulong)Math.Max(1u, PeriodMs + StartDelta);
                timer.Enabled = (value & 1u) != 0;
            }
            else if(offset == PeriodOffset)
            {
                // a chip takes the new rate at the next output data rate setting
                PeriodMs = value;
            }
        }

        private void OnTick()
        {
            if(StartDelta > 0)
            {
                // the first sample is produced at the next tick, at startMs; Ticks counts periods
                Ticks = (ulong)(Math.Max(0, StartDelta / (int)Math.Max(1u, PeriodMs) - 1));
                StartDelta = 0;
                timer.Limit = (ulong)Math.Max(1u, PeriodMs);
                return;
            }
            Ticks++;
            if(Count == FifoSize)
            {
                // Overrun: drop the oldest, the feed must stay in order.
                Underruns++;
                head = (head + 1) % FifoSize;
                Count--;
            }
            var slot = (head + (int)Count) % FifoSize;
            samples[slot * Axes] = Next(0);
            samples[slot * Axes + 1] = Next(1);
            samples[slot * Axes + 2] = Next(2);
            Count++;
            if(Count >= threshold)
            {
                IRQ.Set(true);
            }
        }

        // The latest sample whose time is at or before the virtual time of this tick, 0 before
        // the file; the last one after it.
        private int Next(int axis)
        {
            Load();
            if(resd == null)
            {
                return 0;
            }
            var elapsedMs = (long)Ticks * (long)Math.Max(1u, PeriodMs) - (long)startMs;
            var index = elapsedMs <= 0 ? 0 : (long)((ulong)elapsedMs * 1000000UL / periodNs);
            if(index >= count)
            {
                index = count - 1;
            }
            return resd[index * Axes + axis];
        }

        private void Load()
        {
            if(resd != null || path == null)
            {
                return;
            }
            using(var r = new BinaryReader(File.OpenRead(path)))
            {
                if(new string(r.ReadChars(4)) != "RESD")
                {
                    throw new RecoverableException("not a RESD file: " + path);
                }
                r.ReadBytes(4);
                while(r.BaseStream.Position < r.BaseStream.Length)
                {
                    var blockType = r.ReadByte();
                    var sampleType = r.ReadUInt16();
                    r.ReadUInt16();
                    var dataSize = r.ReadUInt64();
                    var next = r.BaseStream.Position + (long)dataSize;
                    if(blockType == 0x02 && sampleType == 0x0002)
                    {
                        var startNs = r.ReadUInt64();
                        periodNs = r.ReadUInt64();
                        var metaSize = r.ReadUInt64();
                        r.BaseStream.Position += (long)metaSize;
                        count = (int)((next - r.BaseStream.Position) / (Axes * 4));
                        resd = new int[count * Axes];
                        for(var i = 0; i < count * Axes; i++)
                        {
                            resd[i] = r.ReadInt32();
                        }
                        this.Log(LogLevel.Info, "QN_ACCEL: {0} samples, period {1} ns, start {2}, start_ms {3}",
                            count, periodNs, startNs, startMs);
                        return;
                    }
                    r.BaseStream.Position = next;
                }
            }
            throw new RecoverableException("no constant-frequency acceleration block in " + path);
        }

        private void Pop()
        {
            head = (head + 1) % FifoSize;
            Count--;
            if(Count < threshold)
            {
                IRQ.Set(false);
            }
        }

        private const long CtrlOffset = 0x00;
        private const long XOffset = 0x04;
        private const long YOffset = 0x08;
        private const long ZOffset = 0x0C;
        private const long CountOffset = 0x14;
        private const long PeriodOffset = 0x18;
        private const int FifoSize = 32;
        private const int Axes = 3;
        private const uint DefaultThreshold = 25;
        private string path;
        private uint startMs;
        private uint threshold = DefaultThreshold;

        private readonly LimitTimer timer;
        private int[] samples;
        private int head = 0;
        private uint PeriodMs = 10;
        private int StartDelta;
        private int[] resd;
        private long count;
        private ulong periodNs;
    }
}