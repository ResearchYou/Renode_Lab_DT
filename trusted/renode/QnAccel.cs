// QuakeNet memory-mapped accelerometer (from the spike's QnAccel.cs, task qn-01).
//
//   include @QnAccel.cs
//   machine LoadPlatformDescriptionFromString "acc: Miscellaneous.QnAccel @ sysbus 0x50001000 { IRQ -> nvic@62 }"
//   sysbus.acc Path @/abs/station.resd        (before the first RunFor)
//
// A timer on the machine clock produces one sample per PeriodMs (of virtual time) from the
// RESD file, starting StartMs after CTRL bit 0 is set (that is after boot, so the kernel and
// the ISR are up). 0 holds the last sample, which a chip does too. A 32-sample FIFO holds the
// samples not yet popped, and CTRL (0x00) starts and stops the timer. A level IRQ (IRQ, on
// nvic line 62) goes high when Threshold samples wait or when the feed has produced its last
// sample and the FIFO still holds some (the drain fix below) and drops when fewer than
// Threshold wait and the feed is not at its end. Reading COUNT returns how many wait and drops
// the IRQ, like the STATUS read of the quad hub. X (0x04), Y (0x08) and Z (0x0C) are the
// oldest sample in micro-g; the read of Z pops it, so reading COUNT and then all three axes
// gives one sample without a race. Reset keeps Path, StartMs and Threshold, so the RESD feed
// survives the machine warm reset that starts the run.
//
// Drain fix (task qn-01): the spike delivered 375 of 500 samples at 5 virtual s because the
// samples below Threshold that were still queued when the file ended never raised the IRQ.
// Now OnTick sets the IRQ on the tick that produces the final sample of the file and on every
// later tick while the FIFO is non-empty, and Pop keeps it set at the end of the feed until
// the FIFO is empty. Everything before StartMs (RESD index 0 .. index(StartMs) - 1) is out of
// time before the first sample the run can deliver and is not produced, so the first sample
// at StartMs is the first one in the FIFO (samples 0..99 have arrived by 2.0 s, etc.).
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
        public ulong ResdApplied { get; private set; }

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

        // Samples skipped at the head of the RESD when the file is loaded: the first sample
        // delivered after CTRL is then RESD index Skip + 1. A station halted until boot_ms
        // (cpu IsHalted true for the first boot_ms of the run) writes CTRL at network time
        // boot_ms; with Skip = boot_ms / 10 ms the sample it receives at local time t is the
        // RESD sample of network time t, so the sensor stream stays in network time.
        public string Skip
        {
            get { return skip.ToString(); }
            set
            {
                var n = uint.Parse(value);
                if(timer.Enabled || Ticks > 0)
                {
                    throw new RecoverableException("Skip must be set before CTRL enables the timer");
                }
                skip = n;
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
            ResdApplied = 0;
            cursor = 0;
            atEnd = false;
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
            Load();
            if(resd == null)
            {
                Push(0, 0, 0);
                return;
            }
            // The latest RESD sample whose time is at or before the virtual time of this tick:
            // index = (tick * period) / periodNs, i.e. the feed plays from the moment CTRL
            // is written (StartMs only delays the first tick). The last sample is held after
            // the file. Every sample between the cursor and this index is queued in order.
            var elapsedNs = (long)Ticks * (long)Math.Max(1u, PeriodMs) * 1000000L;
            var index = elapsedNs <= 0 ? 0 : (long)((ulong)elapsedNs / periodNs);
            if(index >= count)
            {
                index = count - 1;
            }
            for(var i = cursor; i <= index && i < count; i++)
            {
                Push(resd[i * Axes], resd[i * Axes + 1], resd[i * Axes + 2]);
            }
            cursor = index + 1;
            atEnd = index >= count - 1;
            // Drain fix: at or after the last sample of the feed the FIFO never waits for Threshold.
            if(Count >= threshold || (atEnd && Count > 0))
            {
                IRQ.Set(true);
            }
        }

        private void Push(int x, int y, int z)
        {
            if(Count == FifoSize)
            {
                // Overrun: drop the oldest, the feed must stay in order.
                Underruns++;
                head = (head + 1) % FifoSize;
                Count--;
            }
            var slot = (head + (int)Count) % FifoSize;
            samples[slot * Axes] = x;
            samples[slot * Axes + 1] = y;
            samples[slot * Axes + 2] = z;
            Count++;
            ResdApplied++;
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
                        var drop = (int)Math.Min((long)skip, Math.Max(0L, count - 1));
                        if(drop > 0)
                        {
                            Array.Copy(resd, drop * Axes, resd, 0, (count - drop) * Axes);
                            count -= drop;
                        }
                        this.Log(LogLevel.Info, "QN_ACCEL: {0} samples, period {1} ns, start {2}, start_ms {3}, skip {4}",
                            count, periodNs, startNs, startMs, skip);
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
            if(Count < threshold && !(atEnd && Count > 0))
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
        private uint skip;
        private uint threshold = DefaultThreshold;

        private readonly LimitTimer timer;
        private int[] samples;
        private int head = 0;
        private uint PeriodMs = 10;
        private int StartDelta;
        private int[] resd;
        private long count;
        private ulong periodNs;
        private long cursor;
        private bool atEnd;
    }
}