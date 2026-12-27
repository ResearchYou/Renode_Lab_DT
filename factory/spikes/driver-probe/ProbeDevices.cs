// Driver-probe device models (drv01): one I2C sensor and one SPI device, compiled by Renode at
// run time with `include @ProbeDevices.cs`.
//
// I2cProbe: 16-byte register map, pointer auto-increments on read and write.
//   0x00 write command: 0x01 busy 8.2 ms then new sample; 0x02 FIFO 1 sample/10 ms;
//                       0x04 stop and clear FIFO; 0x08 20 data-ready events every 10 ms; 0x10 clear.
//   0x01 read status: bit0 busy, bit1 new/data-ready, bit2 overrun, bits 4-7 FIFO count.
//   0x02 read current sample (old until busy ends).
//   0x03 read pop FIFO.
//   0x04..0x0F plain registers.
// Log lines: "<t_us> START W <bytes>", "<t_us> START R <bytes>", "<t_us> FINISH", plus BUSY_*,
// FIFO_*, EVENT_*, EVENT_READ, CS_EDGE / BYTE / FRAME for the SPI device.
using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.I2C;
using Antmicro.Renode.Peripherals.SPI;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class I2cProbe : II2CPeripheral
    {
        private readonly IMachine machine;
        private readonly byte[] regs = new byte[16];
        private int pointer;
        private readonly LimitTimer busyTimer;
        private readonly LimitTimer fifoTimer;
        private readonly LimitTimer eventTimer;
        private StreamWriter log;
        private bool busy;
        private bool newData;
        private bool overrun;
        private byte sample = 0x21;
        private int sampleSeq;
        private byte[] fifo = new byte[8];
        private int fifoCount;
        private int fifoTotal;
        private int eventRemaining;
        private long lastRaiseUs = -1;
        private int eventIndex;
        private ICPU cpu;
        private MethodInfo syncTime;
        private bool syncWarned;

        public I2cProbe(IMachine machine)
        {
            this.machine = machine;
            for(var i = 0; i < 16; i++) regs[i] = (byte)(0x10 + i);
            regs[0] = 0;
            regs[1] = 0;
            regs[2] = sample;
            regs[3] = 0;
            busyTimer = new LimitTimer(machine.ClockSource, 1000000, this, "busy", 8200,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            busyTimer.LimitReached += OnBusyDone;
            fifoTimer = new LimitTimer(machine.ClockSource, 1000000, this, "fifo", 10000,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            fifoTimer.LimitReached += OnFifoTick;
            eventTimer = new LimitTimer(machine.ClockSource, 1000000, this, "event", 10000,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            eventTimer.LimitReached += OnEventTick;
        }

        public GPIO IRQ { get; } = new GPIO();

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
                    Console.WriteLine("PROBE_LOG " + value);
                }
            }
        }
        private string logPath;

        public bool RefuseData { get; set; }
        public bool HoldBus { get; set; }

        public void Reset()
        {
            busyTimer.Enabled = false;
            fifoTimer.Enabled = false;
            eventTimer.Enabled = false;
            IRQ.Set(false);
            pointer = 0;
            busy = false;
            newData = false;
            overrun = false;
            fifoCount = 0;
            lastRaiseUs = -1;
        }

        public void Write(byte[] data)
        {
            var t = (long)Us();
            Line(t.ToString(CultureInfo.InvariantCulture) + " START W " + Hex(data) + " STOP");
            if(HoldBus)
            {
                Line(t.ToString(CultureInfo.InvariantCulture) + " HOLD_REQUEST (no line to stretch, transaction completes)");
            }
            if(RefuseData && data.Length >= 2)
            {
                Line(t.ToString(CultureInfo.InvariantCulture) + " REFUSE byte=" + data[1].ToString("X2", CultureInfo.InvariantCulture));
                throw new InvalidOperationException("driver-probe refuses data byte");
            }
            if(data.Length > 0)
            {
                pointer = data[0] & 0x0F;
                for(var i = 1; i < data.Length; i++)
                {
                    WriteRegister(pointer, data[i], t);
                    pointer = (pointer + 1) & 0x0F;
                }
            }
        }

        public byte[] Read(int count)
        {
            var t = (long)Us();
            // STM32F4_I2C in Renode 1.16.1 calls Read(1) once per read message and queues
            // whatever array it gets back; return the whole 16-byte register file starting at
            // the pointer (wrapping), so a burst read gets the map with the pointer incrementing.
            var result = new byte[16];
            for(var i = 0; i < 16; i++)
            {
                result[i] = PeekRegister((pointer + i) & 0x0F);
            }
            ApplyReadSideEffects(pointer, t);
            pointer = (pointer + 16) & 0x0F;
            Line(t.ToString(CultureInfo.InvariantCulture) + " START R " + Hex(result) + " STOP");
            return result;
        }

        public void FinishTransmission()
        {
            Line(Us().ToString(CultureInfo.InvariantCulture) + " FINISH");
        }

        private void WriteRegister(int reg, byte value, long t)
        {
            switch(reg)
            {
            case 0:
                if((value & 0x01) != 0)
                {
                    busy = true;
                    newData = false;
                    Line(t.ToString(CultureInfo.InvariantCulture) + " BUSY_START");
                    busyTimer.Enabled = false;
                    busyTimer.Reset();
                    busyTimer.Enabled = true;
                }
                if((value & 0x02) != 0)
                {
                    fifoCount = 0;
                    fifoTotal = 0;
                    overrun = false;
                    Line(t.ToString(CultureInfo.InvariantCulture) + " FIFO_START");
                    fifoTimer.Enabled = false;
                    fifoTimer.Reset();
                    fifoTimer.Enabled = true;
                }
                if((value & 0x04) != 0)
                {
                    fifoTimer.Enabled = false;
                    Line(t.ToString(CultureInfo.InvariantCulture) + " FIFO_STOP count=" + fifoCount.ToString(CultureInfo.InvariantCulture));
                }
                if((value & 0x08) != 0)
                {
                    eventRemaining = 20;
                    eventIndex = 0;
                    Line(t.ToString(CultureInfo.InvariantCulture) + " EVENTS_START");
                    eventTimer.Enabled = false;
                    eventTimer.Reset();
                    eventTimer.Enabled = true;
                }
                if((value & 0x10) != 0)
                {
                    busy = false;
                    newData = false;
                    overrun = false;
                    IRQ.Set(false);
                    lastRaiseUs = -1;
                }
                break;
            case 1:
                break;
            case 2:
            case 3:
                break;
            default:
                regs[reg] = value;
                break;
            }
        }

        private byte PeekRegister(int reg)
        {
            switch(reg)
            {
            case 0:
                return 0;
            case 1:
                return (byte)((busy ? 1 : 0) | (newData ? 2 : 0) | (overrun ? 4 : 0) | ((fifoCount & 0x0F) << 4));
            case 2:
                return sample;
            case 3:
                return fifoCount > 0 ? fifo[0] : (byte)0;
            default:
                return regs[reg];
            }
        }

        private void ApplyReadSideEffects(int reg, long t)
        {
            if(reg == 1)
            {
                if(lastRaiseUs >= 0 && newData)
                {
                    var raw = t;
                    SyncProcessorTime();
                    var synced = (long)Us();
                    Line(raw.ToString(CultureInfo.InvariantCulture) + " EVENT_READ raw_us=" + raw.ToString(CultureInfo.InvariantCulture)
                        + " synced_us=" + synced.ToString(CultureInfo.InvariantCulture)
                        + " raised_at=" + lastRaiseUs.ToString(CultureInfo.InvariantCulture)
                        + " latency_us=" + (synced - lastRaiseUs).ToString(CultureInfo.InvariantCulture));
                    lastRaiseUs = -1;
                }
                newData = false;
                IRQ.Set(false);
            }
            else if(reg == 3)
            {
                if(fifoCount > 0)
                {
                    for(var i = 1; i < fifoCount; i++) fifo[i - 1] = fifo[i];
                    fifoCount--;
                }
            }
        }

        private void OnBusyDone()
        {
            var t = (long)Us();
            busy = false;
            newData = true;
            sampleSeq++;
            sample = (byte)(0x40 | (sampleSeq & 0x0F));
            Line(t.ToString(CultureInfo.InvariantCulture) + " BUSY_DONE sample=" + sample.ToString("X2", CultureInfo.InvariantCulture));
        }

        private void OnFifoTick()
        {
            var t = (long)Us();
            if(fifoCount < 8)
            {
                fifoTotal++;
                fifo[fifoCount++] = (byte)(0x80 | (fifoTotal & 0x7F));
                Line(t.ToString(CultureInfo.InvariantCulture) + " FIFO_PUSH count=" + fifoCount.ToString(CultureInfo.InvariantCulture));
            }
            else
            {
                if(!overrun) Line(t.ToString(CultureInfo.InvariantCulture) + " FIFO_OVERRUN count=8");
                overrun = true;
            }
        }

        private void OnEventTick()
        {
            if(eventRemaining <= 0)
            {
                eventTimer.Enabled = false;
                return;
            }
            eventRemaining--;
            eventIndex++;
            var t = (long)Us();
            sampleSeq++;
            sample = (byte)(0x40 | (sampleSeq & 0x0F));
            newData = true;
            lastRaiseUs = t;
            IRQ.Set(true);
            Line(t.ToString(CultureInfo.InvariantCulture) + " EVENT_RAISE n=" + eventIndex.ToString(CultureInfo.InvariantCulture));
            if(eventRemaining == 0) eventTimer.Enabled = false;
        }

        private void SyncProcessorTime()
        {
            if(cpu == null)
            {
                cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
                syncTime = cpu == null ? null : cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            }
            if(syncTime == null)
            {
                if(!syncWarned)
                {
                    syncWarned = true;
                    Console.WriteLine("PROBE: no SyncTime on CPU");
                }
                return;
            }
            syncTime.Invoke(cpu, null);
        }

        private double Us()
        {
            return machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
        }

        private static string Hex(byte[] data)
        {
            return string.Join(" ", data.Select(b => b.ToString("X2", CultureInfo.InvariantCulture)));
        }

        private void Line(string text)
        {
            if(log != null) log.WriteLine(text);
        }
    }

    public class SpiProbe : ISPIPeripheral, IGPIOReceiver
    {
        private readonly IMachine machine;
        private StreamWriter log;
        private string logPath;
        private bool inFrame;
        private bool lastCs = false;
        private int frameBytes;
        private int frameNo;
        private long frameStartUs;
        private readonly byte[] response = { 0xA1, 0xA2, 0xA3 };
        private int responseIndex;
        private bool reading;

        public SpiProbe(IMachine machine)
        {
            this.machine = machine;
        }

        public void OnGPIO(int number, bool value)
        {
            if(number == 0) OnCs(value);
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
                    Console.WriteLine("PROBE_LOG " + value);
                }
            }
        }

        public void Reset()
        {
            inFrame = false;
            lastCs = false;
            frameBytes = 0;
            frameNo = 0;
            reading = false;
            responseIndex = 0;
        }

        private void OnCs(bool value)
        {
            var t = (long)Us();
            Line(t.ToString(CultureInfo.InvariantCulture) + " CS_EDGE " + (value ? "1" : "0"));
            if(value)
            {
                if(inFrame)
                {
                    Line(t.ToString(CultureInfo.InvariantCulture) + " FRAME_END n=" + frameNo.ToString(CultureInfo.InvariantCulture)
                        + " bytes=" + frameBytes.ToString(CultureInfo.InvariantCulture)
                        + " dur_us=" + (t - frameStartUs).ToString(CultureInfo.InvariantCulture));
                    inFrame = false;
                }
            }
            else
            {
                if(!inFrame)
                {
                    frameNo++;
                    inFrame = true;
                    frameBytes = 0;
                    frameStartUs = t;
                    reading = false;
                    Line(t.ToString(CultureInfo.InvariantCulture) + " FRAME_START n=" + frameNo.ToString(CultureInfo.InvariantCulture));
                }
            }
            lastCs = value;
        }

        public byte Transmit(byte data)
        {
            var t = (long)Us();
            if(!inFrame && frameBytes == 0)
            {
                frameNo++;
                inFrame = true;
                frameBytes = 0;
                frameStartUs = t;
                reading = false;
                Line(t.ToString(CultureInfo.InvariantCulture) + " FRAME_START n=" + frameNo.ToString(CultureInfo.InvariantCulture) + " (by byte, no CS edge)");
            }
            frameBytes++;
            byte reply = 0;
            if(data == 0x03)
            {
                reading = true;
                responseIndex = 0;
                reply = 0;
            }
            else if(reading && responseIndex < response.Length)
            {
                reply = response[responseIndex++];
            }
            Line(t.ToString(CultureInfo.InvariantCulture) + " BYTE frame=" + frameNo.ToString(CultureInfo.InvariantCulture)
                + " n=" + frameBytes.ToString(CultureInfo.InvariantCulture)
                + " tx=" + data.ToString("X2", CultureInfo.InvariantCulture)
                + " rx=" + reply.ToString("X2", CultureInfo.InvariantCulture));
            return reply;
        }

        public void FinishTransmission()
        {
            var t = (long)Us();
            Line(t.ToString(CultureInfo.InvariantCulture) + " FINISH frame=" + frameNo.ToString(CultureInfo.InvariantCulture)
                + " bytes=" + frameBytes.ToString(CultureInfo.InvariantCulture));
            frameBytes = 0;
            inFrame = false;
        }

        private double Us()
        {
            return machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
        }

        private void Line(string text)
        {
            if(log != null) log.WriteLine(text);
        }
    }
}