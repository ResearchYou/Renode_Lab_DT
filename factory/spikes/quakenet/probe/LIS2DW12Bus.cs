// LIS2DW12 on Renode 1.16.1's STM32F4_I2C: that controller never calls FinishTransmission when
// the master sends STOP, so the stock LIS2DW12 stays in its data phase and takes the register
// byte of every later message as data (every configuration write lands in WHO_AM_I and the
// sensor never starts). STM32F4_I2C hands each write message to the slave in one Write call,
// and every write message to a register device starts with the register address, so this
// wrapper restarts the address phase before each write and forwards everything else.
// The stock model also holds Interrupt1 high for as long as data-ready is routed to it, so an
// edge-triggered EXTI sees one edge and the driver waits forever; the real chip drops DRDY
// when the output registers are read. A timer at DrdyHz pulses the line low and high again.
// The Zephyr driver talks through i2c_write_read/i2c_burst_read, which STM32F4_I2C hands to the
// peripheral as 4-byte words, so the word calls are split into the byte calls below. The node
// counts register accesses on the "bus" GPIO (see AccessCount) to prove they arrive.
using Antmicro.Renode.Core;
using Antmicro.Renode.Exceptions;
using Antmicro.Renode.Peripherals.I2C;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;
using System.Collections.Generic;
using System.IO;
using Antmicro.Renode.Utilities.RESD;

namespace Antmicro.Renode.Peripherals.Sensors
{
    public class LIS2DW12Bus : II2CPeripheral, IGPIOReceiver
    {
        public LIS2DW12Bus(IMachine machine)
        {
            inner = new LIS2DW12(machine);
            Interrupt1 = new GPIO();
            Interrupt2 = new GPIO();
            Bus = new GPIO();
            inner.Interrupt1.Connect(this, 0);
            inner.Interrupt2.Connect(this, 1);
            drdyTimer = new LimitTimer(machine.ClockSource, 100, this, "drdy", 1, Direction.Ascending, true, WorkMode.Periodic, true, true, 1);
            drdyTimer.LimitReached += OnDrdyTick;
        }

        public ulong DrdyHz
        {
            get { return drdyTimer.Frequency; }
            set { drdyTimer.Frequency = value; }
        }

        public ulong DrdyPulses { get; private set; }
        public GPIO Bus { get; private set; }
        public ulong AccessCount { get; set; }

        private void OnDrdyTick()
        {
            tickNs += 1000000000UL / DrdyHz;
            ApplyResd();
            PushFifo();
            if(!innerLine || (ctrl4 & 0x20) != 0)
            {
                return;
            }
            DrdyPulses++;
            Interrupt1.Set(false);
            Interrupt1.Set(true);
        }

        public void OnGPIO(int number, bool value)
        {
            if(number == 0)
            {
                innerLine = value;
                // a FIFO configuration (CTRL4 bit 5) owns the line: DRDY does not pulse it
                if((ctrl4 & 0x20) == 0)
                {
                    Interrupt1.Set(value);
                }
            }
            else
            {
                Interrupt2.Set(value);
            }
        }

        public void Write(byte[] data)
        {
            AccessCount++;
            Bus.Set(true);
            inner.FinishTransmission();
            if(data.Length > 0)
            {
                lastRegister = data[0];
            }
            inner.Write(data);
            if(data.Length >= 2)
            {
                FifoWriteRegister(data[0], data[1]);
            }
        }

        public byte[] Read(int count = 1)
        {
            // STM32F4_I2C asks for one byte per read message and answers the rest of a
            // multi-byte read from an empty FIFO (zeros). Hand it the whole block the LIS2DW12
            // driver reads at these addresses: X/Y/Z (6 bytes) and the temperature (2 bytes).
            if(count == 1 && lastRegister == 0x2E)
            {
                return new byte[] { FifoReadRegister(0x2E) };
            }
            else if(count == 1 && lastRegister == 0x2F)
            {
                return new byte[] { FifoReadRegister(0x2F) };
            }
            else if(count == 1 && lastRegister >= 0x28 && lastRegister < 0x2E)
            {
                // with the FIFO in continuous mode the read empties the whole FIFO (mode 6) and
                // keeps the pointer, so a drain loop that reads FIFO_SAMPLES next sees 0
                return FifoBlock();
            }
            else if(count == 1 && lastRegister == 0x0D)
            {
                count = 2;
            }
            return inner.Read(count);
        }

        public void FinishTransmission()
        {
            inner.FinishTransmission();
        }

        // Word-sized transfers (the driver sends the register address as a u32) in little-endian
        // byte order, the order the real bus puts on the wire. The register read it starts counts
        // as the first byte of the value.
        public void WriteWord(ushort offset, ushort value)
        {
            inner.FinishTransmission();
            lastRegister = (byte)offset;
            inner.Write(new byte[] { (byte)offset, (byte)value, (byte)(value >> 8), 0, 0 });
        }

        public ushort ReadWord(ushort offset)
        {
            var bytes = ReadBytes(offset, 4);
            return (ushort)(bytes[0] | bytes[1] << 8);
        }

        public void WriteDoubleWord(ushort offset, uint value)
        {
            Write(new[] { (byte)offset, (byte)value, (byte)(value >> 8), (byte)(value >> 16), (byte)(value >> 24) });
        }

        public uint ReadDoubleWord(ushort offset)
        {
            var bytes = ReadBytes(offset, 4);
            return (uint)(bytes[0] | bytes[1] << 8 | bytes[2] << 16 | bytes[3] << 24);
        }

        public byte[] ReadBytes(ushort offset, int count)
        {
            var outBytes = new List<byte>();
            var done = 0;
            var next = offset;
            while(done < count)
            {
                inner.FinishTransmission();
                lastRegister = (byte)next;
                inner.Write(new byte[] { (byte)next });
                var chunk = Read(count - done);
                outBytes.AddRange(chunk);
                done += chunk.Length;
                if(chunk.Length == 0)
                {
                    break;
                }
                next += (ushort)chunk.Length;
            }
            return outBytes.ToArray();
        }

        public void WriteBytes(ushort offset, byte[] data)
        {
            for(var i = 0; i < data.Length; i++)
            {
                Write(new byte[] { (byte)(offset + i), data[i] });
            }
        }

        public void Reset()
        {
            inner.Reset();
            Interrupt1.Unset();
            Interrupt2.Unset();
        }

        public void FeedAccelerationSample(decimal x, decimal y, decimal z, uint repeat)
        {
            inner.FeedAccelerationSample(x, y, z, repeat);
        }

        // The stock FeedAccelerationSamplesFromRESD cannot be used through this wrapper: the inner
        // model is not registered in the machine, so the RESD stream fails with "Couldn't find
        // machine for a given peripheral". PlayResd reads the first CONSTANT_FREQUENCY (0x02)
        // ACCELERATION (0x0002) block of a RESD file (samples: i32 x, y, z in micro-g) and, on
        // every DrdyHz tick, sets the acceleration to the sample whose time is the latest one not
        // after the tick's virtual time (block start_time is absolute virtual time in ns). Before
        // the first sample the value is unchanged; after the last one it holds the last sample.
        public void PlayResd(string path)
        {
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
                        resdStartNs = r.ReadUInt64();
                        resdPeriodNs = r.ReadUInt64();
                        var metaSize = r.ReadUInt64();
                        r.BaseStream.Position += (long)metaSize;
                        var count = (int)((next - r.BaseStream.Position) / 12);
                        resd = new int[count * 3];
                        for(var i = 0; i < count * 3; i++)
                        {
                            resd[i] = r.ReadInt32();
                        }
                        ResdSamples = (ulong)count;
                        return;
                    }
                    r.BaseStream.Position = next;
                }
            }
            throw new RecoverableException("no constant-frequency acceleration block in " + path);
        }

        // The stock LIS2DW12 has none of the FIFO: FIFO_CTRL, FIFO_SAMPLES and the 6-byte reads
        // from OUT_X_L answer 0. Mode 6 needs them, so this wrapper keeps an 32-sample FIFO
        // itself, pushed on every DrdyHz tick from the same PlayResd stream. Like the chip, it
        // keeps the newest 32 and sets the overrun bit (FIFO_SAMPLES bit 6) of the first read.
        // A read from OUT_X_L returns the whole FIFO, 6 bytes each and oldest first, which the
        // stock Read(count) cannot do; the register pointer does not move.
        public uint FifoThreshold
        {
            get { return fifoThreshold; }
            set { fifoThreshold = value; UpdateFifoIrq(); }
        }

        private void PushFifo()
        {
            if(ResdLastIndex < 0 || fifoCount > 0 && fifoLast == ResdLastIndex)
            {
                return;
            }
            fifoLast = ResdLastIndex;
            if(fifoCount == FifoSize)
            {
                fifoHead = (fifoHead + 1) % FifoSize;
                fifoCount--;
                fifoOverflow = true;
            }
            var slot = (fifoHead + fifoCount) % FifoSize;
            for(var axis = 0; axis < 3; axis++)
            {
                // micro-g to the 14-bit two's complement register pair, as the pattern's LSB14
                var steps = resd[(int)ResdLastIndex * 3 + axis] / FifoUgPerLsb14;
                if(steps > FifoMax14) steps = FifoMax14;
                if(steps < -FifoMax14 - 1) steps = -FifoMax14 - 1;
                var value = (ushort)(steps & 0x3FFF);
                fifo[slot * 6 + axis * 2] = (byte)value;
                fifo[slot * 6 + axis * 2 + 1] = (byte)(value >> 8);
            }
            fifoCount++;
            UpdateFifoIrq();
        }

        // CTRL4 bit 5 routes the watermark to INT1 and bit 6 (INT1_DATA) the data-ready; the
        // firmware that uses the FIFO sets only bit 5, so the line stays quiet until the FIFO
        // reaches the watermark.
        private void UpdateFifoIrq()
        {
            if((ctrl4 & 0x20) == 0 || fifoThreshold == 0)
            {
                return;
            }
            Interrupt1.Set(fifoCount >= fifoThreshold);
        }

        private byte FifoReadRegister(byte register)
        {
            switch(register)
            {
            case 0x2E:
                return (byte)((ctrl4 & 0x20) != 0 ? fifoCtrl : fifoCtrl & ~0x08);
            case 0x2F:
                var samples = (byte)(fifoCount & 0x3F);
                if(fifoOverflow)
                {
                    samples |= 0x40;
                    fifoOverflow = false;
                }
                return samples;
            }
            return 0;
        }

        private void FifoWriteRegister(byte register, byte value)
        {
            if(register == 0x2E)
            {
                fifoCtrl = value;
                // continuous mode holds the FIFO, bypass throws it away
                if((value & 0x08) == 0)
                {
                    fifoCount = 0;
                }
                fifoThreshold = (uint)((value >> 5) + 1);
                UpdateFifoIrq();
            }
            else if(register == 0x1D)
            {
                ctrl4 = value;
                UpdateFifoIrq();
            }
        }

        private byte[] FifoBlock()
        {
            var bytes = new byte[fifoCount * 6];
            for(var i = 0; i < fifoCount; i++)
            {
                System.Array.Copy(fifo, ((fifoHead + i) % FifoSize) * 6, bytes, i * 6, 6);
            }
            fifoCount = 0;
            UpdateFifoIrq();
            return bytes;
        }

        public ulong ResdSamples { get; private set; }
        public ulong ResdApplied { get; private set; }
        public long ResdLastIndex { get; private set; } = -1;
        public ulong TickNs { get { return tickNs; } }

        private void ApplyResd()
        {
            if(resd == null || tickNs < resdStartNs)
            {
                return;
            }
            var index = (long)((tickNs - resdStartNs) / resdPeriodNs);
            if(index >= (long)ResdSamples)
            {
                index = (long)ResdSamples - 1;
            }
            if(index == ResdLastIndex)
            {
                return;
            }
            ResdLastIndex = index;
            ResdApplied++;
            inner.AccelerationX = resd[index * 3] / 1000000m;
            inner.AccelerationY = resd[index * 3 + 1] / 1000000m;
            inner.AccelerationZ = resd[index * 3 + 2] / 1000000m;
        }

        // RESDType is nested in LIS2DW12, not in Antmicro.Renode.Utilities.RESD.
        public void FeedAccelerationSamplesFromRESD(string path, uint channel = 0, ulong startTime = 0,
            RESDStreamSampleOffset sampleOffsetType = RESDStreamSampleOffset.Specified,
            long sampleOffsetTime = 0, LIS2DW12.RESDType type = LIS2DW12.RESDType.Normal)
        {
            inner.FeedAccelerationSamplesFromRESD(path, channel, startTime, sampleOffsetType, sampleOffsetTime, type);
        }

        public decimal AccelerationX { get { return inner.AccelerationX; } set { inner.AccelerationX = value; } }
        public decimal AccelerationY { get { return inner.AccelerationY; } set { inner.AccelerationY = value; } }
        public decimal AccelerationZ { get { return inner.AccelerationZ; } set { inner.AccelerationZ = value; } }
        public uint SampleRate { get { return inner.SampleRate; } }

        public GPIO Interrupt1 { get; private set; }
        public GPIO Interrupt2 { get; private set; }

        private readonly LIS2DW12 inner;
        private const int FifoSize = 32;
        private const int FifoUgPerLsb14 = 244;    // ug per 14-bit step at +-2 g (1e6 / 4096)
        private const int FifoMax14 = 8191;
        private readonly LimitTimer drdyTimer;
        private readonly byte[] fifo = new byte[FifoSize * 6];
        private byte ctrl4;
        private byte fifoCtrl;
        private uint fifoThreshold = 25;
        private int fifoHead;
        private int fifoCount;
        private long fifoLast = -1;
        private bool fifoOverflow;
        private bool innerLine;
        private ulong tickNs;
        private int[] resd;
        private ulong resdStartNs;
        private ulong resdPeriodNs;
        private byte lastRegister;
    }
}
