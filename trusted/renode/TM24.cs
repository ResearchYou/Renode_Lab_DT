// TM24: the trusted digital pressure and temperature sensor of the TideMark bench.
//
// SPI mode 0 slave on the board's SPI1, chip select on PA4 (IGPIOReceiver), level interrupt on
// NVIC line 62, and the evidence log tm24.log.  The chip is the one of
// factory/plans/tidemark/DATASHEET.md; the state machine is the one of tm24.py (Chip) and the
// oracle replays tm24.log through it.  Where the datasheet is silent or contradicts itself the
// reading of tm24.py is taken; docs/TRUSTED.md lists every line format and every such place.
//
// Load with
//   include @TM24.cs
//   machine LoadPlatformDescriptionFromString "tm24: Miscellaneous.TM24 @ spi1 { IRQ -> nvic@62 }"
//   machine LoadPlatformDescriptionFromString "gpioPortA: { 4 -> tm24@0 }"
//   sysbus.tm24 LogPath "/path/tm24.log"
//   sysbus.tm24 Plan "/path/plan.txt"
//
// Every frame is instantaneous in virtual time: Renode's ISPIPeripheral receives all bytes of a
// frame in the microsecond of the CS falling edge (spike drv01-q5e).  Conversion, reset-quiet,
// continuous-period and brown-out times run on LimitTimers of the machine clock, one microsecond.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.SPI;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class TM24 : ISPIPeripheral, IGPIOReceiver
    {
        private const int CHIP_ID = 0x24;
        private const int REG_ID = 0x00;
        private const int REG_STATUS = 0x01;
        private const int REG_CONTROL = 0x02;
        private const int REG_INT_ENABLE = 0x03;
        private const int REG_FIFO_LEVEL = 0x04;
        private const int REG_FIFO_DATA = 0x05;
        private const int REG_RESET = 0x0F;
        private const int REG_RAW_P = 0x10;
        private const int REG_RAW_T = 0x13;
        private const int REG_PROM = 0x20;

        private const int ST_BUSY = 1 << 0;
        private const int ST_DATA_READY = 1 << 1;
        private const int ST_FIFO_WATERMARK = 1 << 2;
        private const int ST_FIFO_OVERRUN = 1 << 3;
        private const int ST_POR_SEEN = 1 << 4;
        private const int ST_PROM_CRC_ERR = 1 << 5;

        private const int FIFO_CAP = 16;
        private const int WATERMARK = 4;
        private const int MAX_FRAME = 97;
        private const int RESET_QUIET_US = 2800;
        private const int RESET_MAGIC = 0x5A;

        private static readonly long[] CONV_US = { 600, 1200, 2200, 4100, 5800, 7000, 8200 };

        private class Sample
        {
            public long P;
            public long T;
            public int Sid;
            public int Index;
            public long PushUs;
        }

        public TM24(IMachine machine)
        {
            this.machine = machine;
            convTimer = new LimitTimer(machine.ClockSource, 1000000, this, "conv", 1,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            convTimer.LimitReached += OnConvTimer;
            brownoutTimer = new LimitTimer(machine.ClockSource, 1000000, this, "brownout", 1,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            brownoutTimer.LimitReached += OnBrownoutTimer;
            prom = new byte[24];
            ResetState();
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
                }
            }
        }

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                LoadPlan(value);
            }
        }

        public void Reset()
        {
            // A reset of the machine (not the chip's own soft reset) restores the power-on state
            // and leaves the plan and its fault times in place.
            if(planLoaded)
            {
                ResetState();
                ArmBrownout();
            }
        }

        public void OnGPIO(int number, bool value)
        {
            if(number != 0)
            {
                return;
            }
            if(log == null)
            {
                // The GPIO port connection reports its initial level while the platform is loaded,
                // before the .resc sets LogPath (spike drv01-q5e); it is not a frame.
                return;
            }
            var t = NowUs();
            if(value)
            {
                if(!inFrame)
                {
                    return;
                }
                if(frameBytes > MAX_FRAME)
                {
                    Log(t, "FRAME_OVER n={0} bytes={1} max={2}", frameNo, frameBytes, MAX_FRAME);
                }
                Log(t, "FRAME_END n={0} bytes={1} dur_us={2}", frameNo, frameBytes, 0L);
                Log(t, "CS_EDGE 1 frame={0}", frameNo);
                inFrame = false;
                if(pendingReset)
                {
                    pendingReset = false;
                    resetUntilUs = t + RESET_QUIET_US;
                }
                if(pendingBrownout)
                {
                    pendingBrownout = false;
                    ApplyBrownout(t);
                }
            }
            else
            {
                if(inFrame)
                {
                    return;
                }
                frameNo++;
                inFrame = true;
                frameStartUs = t;
                frameBytes = 0;
                dataIndex = 0;
                reading = false;
                latchActive = false;
                cmd = 0;
                addr = 0;
                ignoring = (t < resetUntilUs) || (t < ffEndUs);
                var reason = t < resetUntilUs ? "reset" : "boot_ff";
                Log(t, "CS_EDGE 0 frame={0}", frameNo);
                Log(t, "FRAME_START n={0}", frameNo);
                if(ignoring)
                {
                    var remaining = Math.Max(resetUntilUs, ffEndUs) - t;
                    Log(t, "IGNORED_FRAME n={0} reason={1} remaining_us={2}", frameNo, reason, remaining);
                }
            }
        }

        public byte Transmit(byte data)
        {
            if(log == null)
            {
                return 0;
            }
            var t = NowUs();
            if(!inFrame)
            {
                // No CS edge reached the model: start a frame without one so the bytes are not
                // lost, and keep the log parseable by opening it like a CS falling edge.
                OnGPIO(0, false);
            }
            frameBytes++;
            byte rx = 0;
            if(!ignoring)
            {
                if(frameBytes == 1)
                {
                    cmd = data;
                    reading = (data & 0x80) != 0;
                    addr = data & 0x3F;
                    if((data & 0x40) != 0)
                    {
                        Log(t, "BAD_CMD frame={0} tx=0x{1:x2}", frameNo, data);
                    }
                    rx = 0;
                }
                else if(reading)
                {
                    var first = dataIndex == 0;
                    if(first && (addr == REG_RAW_P || addr == REG_RAW_T))
                    {
                        latchP = outputP;
                        latchT = outputT;
                        latchActive = true;
                        if(busy)
                        {
                            Log(t, "BUSY_READ addr=0x{0:x2} old=1", addr);
                            busyReads++;
                        }
                        dataReady = false;
                        SetIrq(WantIrq());
                        Log(t, "LATCH frame={0} sample={1} p_raw={2} t_raw={3}",
                            frameNo, sampleId, latchP, latchT);
                    }
                    if(first && addr == REG_FIFO_DATA)
                    {
                        Log(t, "FIFO_READ_FRAME frame={0}", frameNo);
                    }
                    rx = ReadReg(addr, t);
                    if(addr != REG_FIFO_DATA)
                    {
                        addr = (addr + 1) & 0x3F;
                    }
                    dataIndex++;
                }
                else
                {
                    dataIndex++;
                    WriteReg(addr, data, t);
                    if(!pendingReset)
                    {
                        addr = (addr + 1) & 0x3F;
                    }
                    rx = 0;
                }
            }
            else
            {
                rx = 0xFF;
            }
            Log(t, "BYTE frame={0} n={1} tx=0x{2:x2} rx=0x{3:x2}", frameNo, frameBytes, data, rx);
            return rx;
        }

        public void FinishTransmission()
        {
            // Zephyr's STM32 SPI driver does not call it; the CS GPIO ends the frame.
        }

        // --- chip state -------------------------------------------------------------------------

        private void ResetState()
        {
            if(convTimer != null) convTimer.Enabled = false;
            if(brownoutTimer != null) brownoutTimer.Enabled = false;
            convArmed = false;
            singleScheduled = false;
            continuous = false;
            pendingReset = false;
            pendingBrownout = false;
            busy = false;
            dataReady = false;
            overrun = false;
            por = true;
            control = 0;
            intEnable = 0;
            fifo.Clear();
            outputP = 0;
            outputT = 0;
            sampleId = 0;
            frameNo = 0;
            resetUntilUs = 0;
            brownoutDone = brownoutUs < 0;
            irq = false;
            IRQ.Set(false);
            inFrame = false;
            frameBytes = 0;
            frameStartUs = 0;
            cmd = 0;
            addr = 0;
            reading = false;
            ignoring = false;
            dataIndex = 0;
            latchActive = false;
            latchP = 0;
            latchT = 0;
        }

        private void LoadPlan(string path)
        {
            foreach(var raw in File.ReadAllLines(path))
            {
                var line = raw.Trim();
                if(line.Length == 0 || line.StartsWith("#")) continue;
                var w = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                switch(w[0])
                {
                case "TM24PLAN":
                    if(w.Length < 2 || w[1] != "1")
                        throw new InvalidOperationException("TM24 plan: unsupported version");
                    break;
                case "SEED": seed = I(w[1]); break;
                case "LEVEL": level = I(w[1]); break;
                case "CAL":
                    for(var i = 0; i < 10; i++) cal[i] = Long(w[i + 1]);
                    break;
                case "P_MEAN": pMean = Long(w[1]); break;
                case "TIDE_AMP": tideAmp = Long(w[1]); break;
                case "TIDE_PERIOD": tidePeriod = D(w[1]); break;
                case "TIDE_PHASE": tidePhase = D(w[1]); break;
                case "W1_AMP": w1Amp = Long(w[1]); break;
                case "W1_PERIOD": w1Period = D(w[1]); break;
                case "W1_PHASE": w1Phase = D(w[1]); break;
                case "W2_AMP": w2Amp = Long(w[1]); break;
                case "W2_PERIOD": w2Period = D(w[1]); break;
                case "W2_PHASE": w2Phase = D(w[1]); break;
                case "T0": t0 = Long(w[1]); break;
                case "T_DRIFT": tDrift = Long(w[1]); break;
                case "PROM_BAD": planPromBad = I(w[1]) != 0; break;
                case "PROM_BIT": promBit = I(w[1]); break;
                case "FF_MS": ffMs = I(w[1]); break;
                case "BROWNOUT_US":
                    var bo = Long(w[1]);
                    brownoutUs = bo > 0 ? bo : -1;
                    break;
                default:
                    throw new InvalidOperationException("TM24 plan: unknown key " + w[0]);
                }
            }
            ffEndUs = level >= 2 ? ffMs * 1000L : 0L;
            BuildProm();
            promBad = PromCrc(prom, 22) != (int)((prom[22] << 8) | prom[23]);
            planLoaded = true;
            ResetState();
            ArmBrownout();
        }

        private static int I(string s) { return int.Parse(s, CultureInfo.InvariantCulture); }
        private static long Long(string s) { return long.Parse(s, CultureInfo.InvariantCulture); }
        private static double D(string s) { return double.Parse(s, NumberStyles.Float, CultureInfo.InvariantCulture); }

        private void ArmBrownout()
        {
            if(level < 2 || brownoutUs < 0)
            {
                brownoutDone = true;
                return;
            }
            brownoutDone = false;
            brownoutTimer.Enabled = false;
            brownoutTimer.Limit = (ulong)brownoutUs;
            brownoutTimer.Value = 0;
            brownoutTimer.Enabled = true;
        }

        private void BuildProm()
        {
            prom = new byte[24];
            for(var i = 0; i < 10; i++)
            {
                var u = (ushort)(cal[i] & 0xFFFF);
                prom[2 * i] = (byte)(u >> 8);
                prom[2 * i + 1] = (byte)u;
            }
            prom[20] = 0xFF;
            prom[21] = 0xFF;
            var crc = PromCrc(prom, 22);
            prom[22] = (byte)(crc >> 8);
            prom[23] = (byte)crc;
            if(planPromBad)
            {
                var bit = promBit;
                if(bit < 0 || bit > 15) bit = 0;
                if((bit / 8) == 0) prom[22] ^= (byte)(1 << (bit % 8));
                else prom[23] ^= (byte)(1 << (bit % 8));
            }
        }

        private static int PromCrc(byte[] buf, int len)
        {
            var crc = 0xFFFF;
            for(var i = 0; i < len; i++)
            {
                crc ^= buf[i] << 8;
                for(var k = 0; k < 8; k++)
                {
                    crc = (crc & 0x8000) != 0 ? ((crc << 1) ^ 0x1021) & 0xFFFF : (crc << 1) & 0xFFFF;
                }
            }
            return crc;
        }

        private bool WantIrq()
        {
            var wm = (intEnable & 2) != 0 && fifo.Count >= WATERMARK;
            var dr = (intEnable & 1) != 0 && dataReady;
            return wm || dr;
        }

        private void SetIrq(bool value)
        {
            if(value != irq)
            {
                irq = value;
                Log(NowUs(), value ? "IRQ 1" : "IRQ 0");
                IRQ.Set(value);
            }
        }

        private int StatusByte()
        {
            var v = 0;
            if(busy) v |= ST_BUSY;
            if(dataReady) v |= ST_DATA_READY;
            if(fifo.Count >= WATERMARK) v |= ST_FIFO_WATERMARK;
            if(overrun) v |= ST_FIFO_OVERRUN;
            if(por) v |= ST_POR_SEEN;
            if(promBad) v |= ST_PROM_CRC_ERR;
            return v;
        }

        private static byte RawByte(long p, long t, int index)
        {
            uint v;
            int shift;
            if(index < 3)
            {
                v = (uint)(p & 0xFFFFFF);
                shift = 8 * (2 - index);
            }
            else
            {
                v = (uint)(t & 0xFFFFFF);
                shift = 8 * (5 - index);
            }
            return (byte)((v >> shift) & 0xFF);
        }

        private byte FifoReadByte(long now)
        {
            if(fifo.Count == 0)
            {
                return 0;
            }
            var s = fifo[0];
            var b = RawByte(s.P, s.T, s.Index);
            s.Index++;
            if(s.Index == 6)
            {
                fifo.RemoveAt(0);
                Log(now, "FIFO_POP sample={0} p_raw={1} t_raw={2} t_us={3} level={4}",
                    s.Sid, s.P, s.T, s.PushUs, fifo.Count);
                SetIrq(WantIrq());
            }
            return b;
        }

        private byte ReadReg(int a, long now)
        {
            if(latchActive && a >= REG_RAW_P && a <= REG_RAW_T + 2)
            {
                return RawByte(latchP, latchT, a - REG_RAW_P);
            }
            switch(a)
            {
            case REG_ID:
                return CHIP_ID;
            case REG_STATUS:
                var v = StatusByte();
                Log(now, "STATUS value=0x{0:x2}", v);
                return (byte)v;
            case REG_CONTROL:
                return (byte)control;
            case REG_INT_ENABLE:
                return (byte)intEnable;
            case REG_FIFO_LEVEL:
                return (byte)fifo.Count;
            case REG_FIFO_DATA:
                return FifoReadByte(now);
            default:
                if(a >= REG_PROM && a <= REG_PROM + 23)
                {
                    return prom[a - REG_PROM];
                }
                return 0;
            }
        }

        private void WriteReg(int a, byte value, long now)
        {
            Log(now, "WRITE addr=0x{0:x2} value=0x{1:x2}", a, value);
            switch(a)
            {
            case REG_CONTROL:
                {
                    var mode = value & 3;
                    var oscode = (value >> 2) & 7;
                    if(mode == 3 || oscode == 7)
                    {
                        return;
                    }
                    control = value & 0x1F;
                    if(mode == 0)
                    {
                        continuous = false;
                        singleScheduled = false;
                        StopConvTimer();
                        busy = false;
                        SetIrq(WantIrq());
                    }
                    else if(mode == 1)
                    {
                        continuous = false;
                        singleScheduled = true;
                        busy = true;
                        dataReady = false;
                        ScheduleConv(CONV_US[oscode]);
                        Log(now, "BUSY_START conv_us={0}", CONV_US[oscode]);
                        SetIrq(WantIrq());
                    }
                    else
                    {
                        continuous = true;
                        singleScheduled = false;
                        busy = true;
                        dataReady = false;
                        fifo.Clear();
                        overrun = false;
                        ScheduleConv(CONV_US[oscode]);
                        Log(now, "CONT_START conv_us={0} period_us=10000", CONV_US[oscode]);
                        SetIrq(WantIrq());
                    }
                    break;
                }
            case REG_INT_ENABLE:
                intEnable = value;
                SetIrq(WantIrq());
                break;
            case REG_STATUS:
                if((value & ST_FIFO_OVERRUN) != 0)
                {
                    overrun = false;
                    Log(now, "STATUS_CLEAR overrun=1");
                }
                if((value & ST_POR_SEEN) != 0)
                {
                    por = false;
                    Log(now, "STATUS_CLEAR por=1");
                }
                SetIrq(WantIrq());
                break;
            case REG_RESET:
                if(value == RESET_MAGIC)
                {
                    SoftReset(now);
                    pendingReset = true;
                }
                break;
            case REG_FIFO_DATA:
            case REG_ID:
            case REG_FIFO_LEVEL:
                break;
            default:
                if(a >= REG_PROM && a <= REG_PROM + 23)
                {
                    break;
                }
                Log(now, "RESERVED_WRITE addr=0x{0:x2} value=0x{1:x2}", a, value);
                break;
            }
        }

        private void SoftReset(long now)
        {
            continuous = false;
            singleScheduled = false;
            StopConvTimer();
            control = 0;
            intEnable = 0;
            busy = false;
            dataReady = false;
            overrun = false;
            fifo.Clear();
            outputP = 0;
            outputT = 0;
            Log(now, "SOFT_RESET");
            SetIrq(WantIrq());
        }

        // --- timers -----------------------------------------------------------------------------

        private void StopConvTimer()
        {
            convArmed = false;
            convTimer.Enabled = false;
        }

        private void ScheduleConv(long delayUs)
        {
            convArmed = false;
            convTimer.Enabled = false;
            convTimer.Limit = (ulong)delayUs;
            convTimer.Value = 0;
            convArmed = true;
            convTimer.Enabled = true;
        }

        private void OnConvTimer()
        {
            if(!convArmed)
            {
                return;
            }
            convArmed = false;
            convTimer.Enabled = false;
            var t = NowUs();
            if(continuous)
            {
                PushContinuous(t);
                ScheduleConv(10000);
            }
            else if(singleScheduled)
            {
                singleScheduled = false;
                FinishSingle(t);
            }
        }

        private void OnBrownoutTimer()
        {
            if(brownoutDone)
            {
                return;
            }
            brownoutTimer.Enabled = false;
            if(inFrame)
            {
                pendingBrownout = true;
                return;
            }
            ApplyBrownout(NowUs());
        }

        private void FinishSingle(long now)
        {
            busy = false;
            control = control & ~3;
            NewRaw(now, out var pRaw, out var tRaw);
            sampleId++;
            outputP = pRaw;
            outputT = tRaw;
            dataReady = true;
            Log(now, "BUSY_DONE sample={0} p_raw={1} t_raw={2}", sampleId, pRaw, tRaw);
            SetIrq(WantIrq());
        }

        private void PushContinuous(long now)
        {
            NewRaw(now, out var pRaw, out var tRaw);
            sampleId++;
            var sid = sampleId;
            outputP = pRaw;
            outputT = tRaw;
            dataReady = true;
            if(fifo.Count >= FIFO_CAP)
            {
                var dropped = fifo[0];
                fifo.RemoveAt(0);
                overrun = true;
                Log(now, "FIFO_OVERRUN dropped={0} level={1}", dropped.Sid, fifo.Count);
            }
            fifo.Add(new Sample { P = pRaw, T = tRaw, Sid = sid, Index = 0, PushUs = now });
            Log(now, "FIFO_PUSH sample={0} level={1} p_raw={2} t_raw={3}",
                sid, fifo.Count, pRaw, tRaw);
            SetIrq(WantIrq());
        }

        private void ApplyBrownout(long now)
        {
            brownoutDone = true;
            var lost = fifo.Count;
            StopConvTimer();
            continuous = false;
            singleScheduled = false;
            control = 0;
            intEnable = 0;
            busy = false;
            dataReady = false;
            overrun = false;
            fifo.Clear();
            outputP = 0;
            outputT = 0;
            por = true;
            Log(now, "BROWNOUT por=1 fifo_lost={0}", lost);
            SetIrq(false);
        }

        // --- true values and raw conversion -----------------------------------------------------

        private void NewRaw(long nowUs, out long pRaw, out long tRaw)
        {
            var t = nowUs / 1e6;
            var p = pMean
                + tideAmp * Math.Sin(2.0 * Math.PI * t / tidePeriod + tidePhase)
                + w1Amp * Math.Sin(2.0 * Math.PI * t / w1Period + w1Phase)
                + w2Amp * Math.Sin(2.0 * Math.PI * t / w2Period + w2Phase);
            var temp = t0 + tDrift * t;
            var pTrue = (long)Math.Round(p);
            var tTrue = (long)Math.Round(temp);
            tRaw = InvertT(tTrue);
            pRaw = InvertP(pTrue, tRaw);
        }

        private long TOfDt(long dT)
        {
            var dT2 = (dT * dT) >> 12;
            return cal[5] + ((cal[6] * dT) >> 13) + ((cal[7] * dT2) >> 26);
        }

        private long POfDp(long dP, long dT)
        {
            var dT2 = (dT * dT) >> 12;
            return cal[0] + ((cal[1] * dT) >> 16) + ((cal[2] * dP) >> 12)
                + ((cal[3] * ((dP * dT) >> 12)) >> 28) + ((cal[8] * dT2) >> 30);
        }

        private long InvertT(long tempCenti)
        {
            long lo = -3000000, hi = 3000000;
            while(lo < hi)
            {
                var mid = (lo + hi) >> 1;
                if(TOfDt(mid) > tempCenti) lo = mid + 1;
                else hi = mid;
            }
            long bestAbs = long.MaxValue, bestDt = lo;
            for(var d = lo - 2; d <= lo + 2; d++)
            {
                var diff = Math.Abs(TOfDt(d) - tempCenti);
                if(diff < bestAbs)
                {
                    bestAbs = diff;
                    bestDt = d;
                }
            }
            return bestDt + cal[4];
        }

        private long InvertP(long pPa, long tRaw)
        {
            var dT = tRaw - cal[4];
            long lo = -5000000, hi = 5000000;
            while(lo < hi)
            {
                var mid = (lo + hi) >> 1;
                if(POfDp(mid, dT) < pPa) lo = mid + 1;
                else hi = mid;
            }
            long bestAbs = long.MaxValue, bestDp = lo;
            for(var d = lo - 2; d <= lo + 2; d++)
            {
                var diff = Math.Abs(POfDp(d, dT) - pPa);
                if(diff < bestAbs)
                {
                    bestAbs = diff;
                    bestDp = d;
                }
            }
            return bestDp + cal[9];
        }

        // --- log and time -----------------------------------------------------------------------

        private long NowUs()
        {
            return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
        }

        private void Log(long t, string format, params object[] args)
        {
            if(log == null)
            {
                return;
            }
            var text = args.Length == 0 ? format : string.Format(CultureInfo.InvariantCulture, format, args);
            log.Write(t.ToString(CultureInfo.InvariantCulture));
            log.Write(" ");
            log.WriteLine(text);
        }

        private readonly IMachine machine;
        private readonly LimitTimer convTimer;
        private readonly LimitTimer brownoutTimer;
        private readonly long[] cal = new long[10];
        private readonly List<Sample> fifo = new List<Sample>();
        private StreamWriter log;
        private string logPath;
        private string planPath;
        private byte[] prom;
        private bool planLoaded;
        private bool planPromBad;
        private bool promBad;
        private int promBit;
        private int seed;
        private int level = 2;
        private int ffMs;
        private long ffEndUs;
        private long brownoutUs = -1;
        private long pMean, tideAmp, w1Amp, w2Amp, t0, tDrift;
        private double tidePeriod, tidePhase, w1Period, w1Phase, w2Period, w2Phase;
        private int control;
        private int intEnable;
        private bool busy;
        private bool dataReady;
        private bool overrun;
        private bool por;
        private bool continuous;
        private bool singleScheduled;
        private bool convArmed;
        private bool brownoutDone = true;
        private bool pendingBrownout;
        private bool pendingReset;
        private bool irq;
        private long outputP;
        private long outputT;
        private int sampleId;
        private int frameNo;
        private long resetUntilUs;
        private bool inFrame;
        private int frameBytes;
        private long frameStartUs;
        private byte cmd;
        private int addr;
        private bool reading;
        private bool ignoring;
        private int dataIndex;
        private bool latchActive;
        private long latchP;
        private long latchT;
        private int busyReads;
    }
}