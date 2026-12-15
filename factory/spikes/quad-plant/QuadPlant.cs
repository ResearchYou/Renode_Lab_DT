// QuadPlant: the sensor hub of SPEC.md section 3, the 1 kHz physics of section 4 and the flight
// script of section 5, for the qd-sp1 spike.
//
// Load with `include @QuadPlant.cs` and
//   machine LoadPlatformDescriptionFromString "hub: Miscellaneous.QuadPlant @ sysbus 0x50000000 { IRQ -> nvic@62 }"
//
// The physics runs from the hub's own 1 kHz LimitTimer on machine.ClockSource, so it advances
// with virtual time whether or not the firmware is awake.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class QuadPlant : IDoubleWordPeripheral, IWordPeripheral, IBytePeripheral, IKnownSize
    {
        public QuadPlant(IMachine machine)
        {
            this.machine = machine;
            systemBus = machine.GetSystemBus(this);

            physicsTimer = new LimitTimer(machine.ClockSource, (ulong)PhysicsHz, this, "physics", 1,
                Direction.Ascending, true, WorkMode.Periodic, true, true, 1);
            physicsTimer.LimitReached += OnPhysicsTick;
            physicsTimer.Enabled = false; // the .resc's `sysbus.hub Start 1` starts the run
        }

        /***** bus interface *****/

        public GPIO IRQ { get; private set; } = new GPIO();

        public long Size => 0x100;
        public int PhysHzProbe { get { return (int)PhysicsHz; } }

        // The system-bus caller can read TIM3 through the hub (Q2): bus address = Tim + register.
        public int Seed { get; set; }
        public int Line { get; set; }
        public string LogPath { get; set; }
        public string LatencyPath { get; set; }
        public int RunSeconds { get; set; }

        // A monitor backtick write that arrives while the machine is paused does not start the
        // timers by itself.
        public int Start
        {
            get { return startCount; }
            set
            {
                startCount++;
                try
                {
                    StartRun(true);
                    this.Log(LogLevel.Info, "SR ok end={0}", runEndTick);
                }
                catch(System.Exception ex)
                {
                    this.Log(LogLevel.Error, "SR FAILED {0}: {1}", ex.GetType(), ex.Message);
                }
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            switch((Registers)offset)
            {
            case Registers.Id:
                return Id;
            case Registers.Status:
                // A level IRQ (csharp-irq-probe, cz-tickirq1): high from an IMU sample until the
                // firmware's ISR reads STATUS.
                var status = pendingStatus;
                pendingStatus = 0;
                statusReads++;
                IRQ.Set(false);
                return status;
            case Registers.ImuSeq:
                return (uint)imuSeq;
            case Registers.AccZ:
                return unchecked((uint)accZ);
            case Registers.BaroSeq:
                return (uint)baroSeq;
            case Registers.BaroP:
                return baroP;
            case Registers.RangeSeq:
                return (uint)rangeSeq;
            case Registers.RangeMm:
                return rangeValid ? (uint)Math.Round(z * 1000.0) : uint.MaxValue;
            case Registers.RcSeq:
                return (uint)rcSeq;
            case Registers.RcArm:
                return armed ? 1u : 0u;
            case Registers.RcAltMm:
                return (uint)setpointMm;
            case Registers.Motor0:
            case Registers.Motor1:
            case Registers.Motor2:
            case Registers.Motor3:
                return motorRegUs[(int)((Registers)offset - Registers.Motor0)];
            }
            if(offset >= (long)Registers.Tim)
            {
                return ReadTimer(offset - (long)Registers.Tim);
            }
            if(offset >= (long)Registers.Tim3)
            {
                return ReadTimer(offset - (long)Registers.Tim3);
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch((Registers)offset)
            {
            case Registers.Mode:
                mode = value;
                break;
            case Registers.Loop:
                OnLoop(value);
                break;
            case Registers.Motor0:
            case Registers.Motor1:
            case Registers.Motor2:
            case Registers.Motor3:
                var slot = (offset - (long)Registers.Motor0) / 4;
                if(slot >= 0 && slot < 4)
                {
                    motorRegUs[slot] = value;
                    motorWritten = true;
                }
                break;
            default:
                if(offset >= (long)Registers.Tim)
                {
                    var baseAddr = offset >= (long)Registers.Tim3 ? (long)Registers.Tim3 : (long)Registers.Tim;
                    var rel = offset - baseAddr;
                    if(rel == (long)TimerRegisters.Psc || rel == (long)TimerRegisters.Arr
                        || (rel >= (long)TimerRegisters.Ccr1 && rel <= (long)TimerRegisters.Ccr4))
                    {
                        MirrorTimer(rel, value);
                    }
                }
                break;
            }
        }

        public void WriteWord(long offset, ushort value)
        {
            WriteDoubleWord(offset, value);
        }

        public void WriteByte(long offset, byte value)
        {
            WriteDoubleWord(offset, value);
        }

        public ushort ReadWord(long offset)
        {
            return (ushort)ReadDoubleWord(offset);
        }

        public byte ReadByte(long offset)
        {
            return (byte)ReadDoubleWord(offset);
        }

        public void Reset()
        {
            physicsTimer.Enabled = false;
            IRQ.Set(false);
        }

        /***** physics clock *****/

        private void OnPhysicsTick()
        {
            if(finished)
            {
                return;
            }
            tick++;
            StepPhysics(); // the sensor clock runs the physics, as on a real craft

            // The hub reads the pulse set from the fallback MOTOR0..3 registers the firmware
            // writes beside pwm_set (plan Q2); Renode's TIM3 bus read answers stale values after
            // the first write (q4-26, q4-44), so the pure bus read is only used when MOTOR0..3
            // are unwritten. Each source yields one pulse set; a change is a new command.
            var shown = motorWritten
                ? new PwmSample(motorRegUs[0], motorRegUs[1], motorRegUs[2], motorRegUs[3])
                : ReadPwm();
            var changed = !shown.Unchanged(prevPwm);
            DrawPwm(shown, changed);
            prevPwm = shown;

            if(tick % ImuDivider == 0)
            {
                UpdateImu();
            }
            if(tick % BaroDivider == 0)
            {
                UpdateBaro();
            }
            if(tick % RangeDivider == 0)
            {
                UpdateRange();
            }
            RunScript();
            if(tick % LogDivider == 0)
            {
                WriteLogLine();
            }
            if(tick >= runEndTick && !finished)
            {
                EndRun();
            }
        }

        private void StartRun(bool fromReset)
        {
            physicsTimer.Enabled = false;
            random = new Random(Seed);
            p0 = BaroP0MinPa + (BaroP0MaxPa - BaroP0MinPa) * NextUniform();
            biasMs2 = BiasMinMs2 + (BiasMaxMs2 - BiasMinMs2) * NextUniform();
            z = 0;
            vz = 0;
            massKg = MassWithBuoyKg;
            armed = false;
            mode = 0;
            tick = 0;
            imuSeq = 0;
            baroSeq = 0;
            rangeSeq = 0;
            rcSeq = 0;
            setpointMm = 0;
            pendingStatus = 0;
            rangeValid = false;
            accZ = (int)Math.Round(GravityMs2 * 1000);
            baroP = EncodeBaro(0);
            motorLoopUs = OffPulseUs;
            motorTarget = new double[MotorCount];
            motorThrottle = new double[MotorCount];
            pwmPulseUs = new long[MotorCount];
            busReady = false;
            ramping = true;
            prevPwm = new PwmSample(UndrivenUs, UndrivenUs, UndrivenUs, UndrivenUs);
            timerPsc = 0;
            timerArr = 0;
            timerCcr = new uint[4];
            motorRegUs = new uint[4];
            motorWritten = false;
            flightSeconds = 0;
            windMs = 0;
            maxThrustN = MaxThrustPerMotorN;
            loopLatenciesUs = new List<long>();
            sampleTimeUs = new Dictionary<uint, long>();
            scriptIndex = 0;
            worstAltitude = 0;
            touchdownSpeed = 0;
            finished = false;
            this.Log(LogLevel.Info, "PLANT: start p0={0:F0} bias={1:F2}", p0, biasMs2);
            runEndTick = (ulong)Math.Max(1, RunSeconds) * (ulong)PhysicsHz;
            this.Log(LogLevel.Info, "PLANT: start");
            if(!string.IsNullOrEmpty(LogPath))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(LogPath)));
                logWriter = new StreamWriter(LogPath, false);
                logWriter.WriteLine(LogHeader);
            }
            physicsTimer.Enabled = true;
        }

        private void EndRun()
        {
            finished = true;
            physicsTimer.Enabled = false;
            if(logWriter != null)
            {
                logWriter.Flush();
                logWriter.Close();
                logWriter = null;
            }
            this.Log(LogLevel.Info, "PLANT: end {0} imu={1} loops={2} status_reads={3} worst_altitude_mm={4:0} touchdown_mm_s={5:0}",
                tick, imuSeq, isrLoops, statusReads, worstAltitude * 1000.0, touchdownSpeed * 1000.0);
            PrintLatency();
        }

        // Spec section 4, explicit Euler at 1 kHz. The motor command is held between LOOP writes.
        private void StepPhysics()
        {
            // Arming alone starts the physics; MODE is only the firmware's claim (and gets logged).
            if(armed)
            {
                var onGround = z <= 0 && vz <= 0;
                if(!onGround)
                {
                    flightSeconds += 1.0 / PhysicsHz;
                }
                var thrust = 0.0;
                var battery = Math.Max(0.0, BatteryStartV - BatteryDropVPerS * flightSeconds);
                var volume = (battery / BatteryStartV) * (battery / BatteryStartV);
                for(var i = 0; i < MotorCount; i++)
                {
                    motorThrottle[i] += (motorTarget[i] - motorThrottle[i]) * (1.0 / PhysicsHz) / MotorLagS;
                    var u = motorThrottle[i];
                    thrust += maxThrustN * (0.3 * u + 0.7 * u * u) * volume;
                }

                var rel = vz - windMs;
                var dragN = -DragNPerS2 * rel * Math.Abs(rel);
                var accel = (thrust + dragN) / massKg - GravityMs2;
                angularThrottleDbg = thrust;

                var newVz = vz + accel / PhysicsHz;
                var newZ = z + newVz / PhysicsHz;
                if(newZ <= 0)
                {
                    touchdownSpeed = Math.Max(touchdownSpeed, -newVz);
                    newZ = 0;
                    newVz = Math.Max(newVz, 0);
                    groundForceN = newVz <= 0 ? 0 : -accel * massKg;
                    if(newVz == 0 && thrust < massKg * GravityMs2)
                    {
                        groundForceN = 0;
                    }
                }
                else
                {
                    groundForceN = 0;
                }
                z = newZ;
                vz = newVz;
                worstAltitude = Math.Max(worstAltitude, z);

                var specificN = thrust + dragN + groundForceN;
                accZ = (int)Math.Round((specificN / massKg + biasMs2 + Gaussian() * AccNoiseMs2) * 1000);
            }

            UpdateBaroDelay();
        }

        private void UpdateBaroDelay()
        {
            baroDelay.Insert(0, z);
            if(baroDelay.Count > BaroDelayCount)
            {
                baroDelay.RemoveAt(baroDelay.Count - 1);
            }
        }

        private void UpdateImu()
        {
            imuSeq++;
            sampleTimeUs[(uint)imuSeq] = VirtualUs();
            pendingStatus |= StatusImu;
            EncodeAccZ();
            IRQ.Set(true);
        }

        private void UpdateBaro()
        {
            baroSeq++;
            if(!baroStuck)
            {
                // The barometer measures 20 ms ago.
                var delayed = baroDelay.Count > 0 ? baroDelay[0] : z;
                baroRegister = EncodeBaro(p0 - PaPerM * delayed + Gaussian() * BaroNoisePa);
                baroP = baroRegister;
            }
            pendingStatus |= StatusBaro;
        }

        private void UpdateRange()
        {
            rangeSeq++;
            var metres = z + Gaussian() * RangeNoiseM;
            rangeValid = metres >= RangeMinM && metres <= RangeMaxM;
        }

        // One raw read of the four real TIM3 CCR channels through the system bus (Q2). The period is
        // fixed (400 Hz, spec section 2); Renode's TIM3 ticks far faster than the overlay's 84 MHz,
        // so the pulse is CCR / TIM3ClockHz, the clock measured from a 1000 us write. Reading
        // CCR1..4 once is as close to one sample as a multi-channel timer allows.
        private PwmSample ReadPwm()
        {
            return new PwmSample(systemBus.ReadDoubleWord(Tim3Ccr1, this) & 0xFFFF,
                systemBus.ReadDoubleWord(Tim3Ccr2, this) & 0xFFFF, systemBus.ReadDoubleWord(Tim3Ccr3, this) & 0xFFFF,
                systemBus.ReadDoubleWord(Tim3Ccr4, this) & 0xFFFF);
        }

        // The pulse a sample shows in us: the MOTOR0..3 registers hold microseconds; the TIM3
        // CCRs are counts at Tim3ClockHz. 0 and 0xFFFF are "not written yet". A set is applied
        // whole when it changes (the firmware writes the four channels one by one, the hub reads
        // them all in one physics tick).
        private void DrawPwm(PwmSample sample, bool changed)
        {
            for(var i = 0; i < MotorCount; i++)
            {
                var counts = sample.Ccr(i);
                var pulseUs = counts == 0 || counts == UndrivenUs
                    ? PendingUs
                    : (motorWritten ? (long)counts : (long)Math.Round(counts * 1e6 / Tim3ClockHz));
                if(!busReady && pulseUs != PendingUs)
                {
                    busReady = true; // the channels answer now
                    this.Log(LogLevel.Info, "PLANT: values up at tick={0}", tick);
                }
                if(changed && pulseUs != PendingUs)
                {
                    pwmPulseUs[i] = pulseUs;
                    motorTarget[i] = pulseUs < OffPulseUs ? 0.0 : Math.Min(1.0, (pulseUs - OffPulseUs) / 1000.0);
                }
            }
            UpdateLatency();
        }

        // The window the firmware's own TIM3 driver writes: the PWM calls land here as well as on
        // the real timer (MirrorTimer), so the block is a working second source of the same bits.
        private void MirrorTimer(long offset, uint value)
        {
            switch((TimerRegisters)offset)
            {
            case TimerRegisters.Psc:
                timerPsc = value;
                break;
            case TimerRegisters.Arr:
                timerArr = value;
                break;
            case TimerRegisters.Ccr1:
            case TimerRegisters.Ccr2:
            case TimerRegisters.Ccr3:
            case TimerRegisters.Ccr4:
                timerCcr[(int)((TimerRegisters)offset - TimerRegisters.Ccr1)] = value;
                break;
            }
        }

        // SYSTEM-BUS: TIM3 registers 0x00-0x2C relative, the blocks the firmware writes are
        // 0x28 PSC, 0x2C ARR, 0x34..0x40 CCR1..4 (see FINDINGS.md for the real calls tried).
        private uint ReadTimer(long offset)
        {
            switch((TimerRegisters)offset)
            {
            case TimerRegisters.Psc:
                return timerPsc;
            case TimerRegisters.Arr:
                return timerArr;
            case TimerRegisters.Ccr1:
            case TimerRegisters.Ccr2:
            case TimerRegisters.Ccr3:
            case TimerRegisters.Ccr4:
                return timerCcr[(int)((TimerRegisters)offset - TimerRegisters.Ccr1)];
            }
            return timerReads(offset);
        }

        private uint timerReads(long offset)
        {
            return 0;
        }

        /***** firmware interface *****/

        private void OnLoop(uint seq)
        {
            // Q5: the LOOP write is what the plant is told, so its arrival is the measurement, at
            // the write's own virtual time. Bit 31 marks the last step of the Q2 ramp, which is all
            // the plant does in the q2 run.
            lastLoopSeq = seq;
            if((seq & RampOverFlag) != 0) // bit 31: the Q2 ramp's last write
            {
                seq &= ~RampOverFlag;
                ramping = false;
            }
            else if(seq != 0)
            {
                ramping = false; // a control step (mode 4 writes a plain LOOP each 2 ms)
            }
            if(seq != 0 && sampleTimeUs.TryGetValue(seq, out var sampledAt))
            {
                loopLatenciesUs.Add(VirtualUs() - sampledAt);
            }
        }

        // The firmware's loop counter (LOOP writes) and the last LOOP value it wrote.
        private void UpdateLatency()
        {
            if(loopLatencySeen < isrLoops)
            {
                loopLatencySeen++;
                this.Log(LogLevel.Info, "PLANT: {0} LOOP seq={1} latency_us={2} loops={3}", Stamp(), lastLoopSeq,
                    loopLatenciesUs.Count > 0 && loopLatenciesUs.Count == loopLatencySeen ? loopLatenciesUs[loopLatenciesUs.Count - 1] : -1,
                    loopLatencySeen);
            }
        }

        /***** noise and log *****/

        private double NextUniform()
        {
            return random.NextDouble();
        }

        // Box-Muller: a seeded Random replays every run.
        private double Gaussian()
        {
            if(haveSpare)
            {
                haveSpare = false;
                return spare;
            }
            var u1 = 1.0 - NextUniform();
            var u2 = NextUniform();
            var radius = Math.Sqrt(-2.0 * Math.Log(u1));
            spare = radius * Math.Sin(2.0 * Math.PI * u2);
            haveSpare = true;
            return radius * Math.Cos(2.0 * Math.PI * u2);
        }

        private uint EncodeBaro(double pascals)
        {
            var value = pascals * 16.0;
            if(value < 0)
            {
                return 0;
            }
            if(value > uint.MaxValue)
            {
                return uint.MaxValue;
            }
            return (uint)Math.Round(value);
        }

        private void EncodeAccZ()
        {
        }

        // Virtual time in whole microseconds: latency must resolve below the 1 ms tick (Q5).
        private long VirtualUs()
        {
            return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
        }

        private string Stamp()
        {
            return (tick / (double)PhysicsHz).ToString("0.000", CultureInfo.InvariantCulture) + "s";
        }

        private void WriteLogLine()
        {
            if(logWriter == null)
            {
                return;
            }
            logWriter.Write(VirtualUs()); // t_us
            logWriter.Write(',');
            logWriter.Write(z.ToString("F4", CultureInfo.InvariantCulture));
            logWriter.Write(',');
            logWriter.Write(vz.ToString("F4", CultureInfo.InvariantCulture));
            for(var i = 0; i < MotorCount; i++)
            {
                logWriter.Write(',');
                logWriter.Write(pwmPulseUs[i]);
            }
            logWriter.Write(',');
            logWriter.Write(accZ);
            logWriter.Write(',');
            logWriter.WriteLine(baroP);
        }

        private void PrintLatency()
        {
            if(loopLatenciesUs.Count == 0)
            {
                this.Log(LogLevel.Info, "PLANT: LATENCY n=0");
                return;
            }
            loopLatenciesUs.Sort();
            var median = loopLatenciesUs[loopLatenciesUs.Count / 2];
            var line = string.Format(CultureInfo.InvariantCulture, "n={0} min={1} median={2} max={3}",
                loopLatenciesUs.Count, loopLatenciesUs[0], median, loopLatenciesUs[loopLatenciesUs.Count - 1]);
            this.Log(LogLevel.Info, "PLANT: LATENCY {0} us", line);
            if(!string.IsNullOrEmpty(LatencyPath))
            {
                File.WriteAllText(LatencyPath, line.Replace(' ', '\t') + "\n");
            }
        }

        private void RunScript()
        {
            // The events of second N fire at the start of tick N, not one tick late.
            while(scriptIndex < (int)((tick - 1) / PhysicsHz) + 1 && scriptIndex < RunSeconds)
            {
                ApplyScriptEvent(scriptIndex);
                scriptIndex++;
            }
        }

        private void ApplyScriptEvent(int second)
        {
            switch(second)
            {
            case 1:
                Arm(1500);
                break;
            case 8:
                Setpoint(6000);
                break;
            case 14:
                windMs = -3.0 * (1.0 + 0.2 * (2.0 * NextUniform() - 1.0));
                this.Log(LogLevel.Info, "PLANT: {0} gust w={1:F2} m/s", Stamp(), windMs);
                break;
            case 17:
                windMs = 0;
                break;
            case 20:
                massKg = MassWithoutBuoyKg + MassSpreadKg * (2.0 * NextUniform() - 1.0);
                this.Log(LogLevel.Info, "PLANT: {0} buoy dropped, mass={1:F3} kg", Stamp(), massKg);
                break;
            case 26:
                maxThrustN = MaxThrustPerMotorN * BrownoutThrust;
                this.Log(LogLevel.Info, "PLANT: {0} brownout", Stamp());
                break;
            case 28:
                maxThrustN = MaxThrustPerMotorN;
                this.Log(LogLevel.Info, "PLANT: {0} brownout over", Stamp());
                break;
            case 32:
                Setpoint(2000);
                break;
            case 38:
                baroStuck = true;
                this.Log(LogLevel.Info, "PLANT: {0} barometer stuck", Stamp());
                break;
            }
        }

        private void Arm(uint altitudeMm)
        {
            armed = true;
            rcSeq++;
            setpointMm = altitudeMm;
            this.Log(LogLevel.Info, "PLANT: {0} RC_ARM=1 RC_ALT_MM={1}", Stamp(), altitudeMm);
        }

        private void Setpoint(uint altitudeMm)
        {
            rcSeq++;
            setpointMm = altitudeMm;
            this.Log(LogLevel.Info, "PLANT: {0} RC_ALT_MM={1}", Stamp(), altitudeMm);
        }

        private enum Registers : long
        {
            Id = 0x00,
            Status = 0x04,
            ImuSeq = 0x08,
            AccZ = 0x0C,
            BaroSeq = 0x10,
            BaroP = 0x14,
            RangeSeq = 0x18,
            RangeMm = 0x1C,
            RcSeq = 0x20,
            RcArm = 0x24,
            RcAltMm = 0x28,
            // The fallback motor registers a plant may add.
            Motor0 = 0x30,
            Motor1 = 0x34,
            Motor2 = 0x38,
            Motor3 = 0x3C,
            Mode = 0x40,
            Loop = 0x44,
            // Timer mirrors: bus address = Tim or Tim3 + the TIM3 register.
            Tim = 0x80,
            Tim3 = 0x180,
        }

        private enum TimerRegisters : long
        {
            Psc = 0x28,
            Arr = 0x2C,
            Ccr1 = 0x34,
            Ccr2 = 0x38,
            Ccr3 = 0x3C,
            Ccr4 = 0x40,
        }

        private const uint Id = 0x51484231;
        private const uint StatusImu = 1 << 0;
        private const uint StatusBaro = 1 << 1;
        private const uint Disarmed = 0;

        private const int MotorCount = 4;
        private const int BaroDelayCount = 20;
        private const ulong ImuDivider = 2;
        private const ulong BaroDivider = 20;
        private const ulong RangeDivider = 40;
        private const ulong LogDivider = 10;
        private const long OffPulseUs = 1000;
        private const double Tim3ClockHz = 241795000.0; // measured, see DrawPwm
        private const uint UndrivenUs = 0xFFFF;
        private const int PendingUs = -1;
        private const uint RampOverFlag = 0x80000000; // LOOP bit 31: the Q2 ramp ended
        private const ulong Tim3Psc = 0x40000428;
        private const ulong Tim3Arr = 0x4000042C;
        private const ulong Tim3Ccr1 = 0x40000434;
        private const ulong Tim3Ccr2 = 0x40000438;
        private const ulong Tim3Ccr3 = 0x4000043C;
        private const ulong Tim3Ccr4 = 0x40000440;
        private const double GravityMs2 = 9.81;
        private const double MassWithBuoyKg = 1.40;
        private const double MassWithoutBuoyKg = 1.15;
        private const double MassSpreadKg = 0.03;
        private const double MotorLagS = 0.040;
        private const double MaxThrustPerMotorN = 8.0;
        private const double DragNPerS2 = 0.25;
        private const double BatteryStartV = 16.8;
        private const double BatteryDropVPerS = 0.012;
        private const double AccNoiseMs2 = 0.15;
        private const double BaroNoisePa = 4.0;
        private const double RangeNoiseM = 0.010;
        private const double PaPerM = 11.9;
        private const double BaroP0MinPa = 99000;
        private const double BaroP0MaxPa = 103000;
        private const double BiasMinMs2 = -0.30;
        private const double BiasMaxMs2 = 0.30;
        private const double RangeMinM = 0.050;
        private const double RangeMaxM = 4.000;
        private const double BrownoutThrust = 0.30;
        private const double PhysicsHz = 1000;
        private const string LogHeader = "t_us,z,vz,u0,u1,u2,u3,acc_z_reg,baro_reg";

        private readonly IMachine machine;
        private readonly IBusController systemBus;
        private readonly LimitTimer physicsTimer;
        private readonly List<double> baroDelay = new List<double>();

        private double p0 = BaroP0MinPa;
        private double biasMs2;
        private double z;
        private double vz;
        private double massKg;
        private double windMs;
        private double maxThrustN = MaxThrustPerMotorN;
        private double groundForceN;
        private double spare;
        private bool haveSpare;
        private double worstAltitude;
        private double touchdownSpeed;
        private double flightSeconds;
        private double angularThrottleDbg;
        private double[] motorTarget = new double[MotorCount];
        private double[] motorThrottle = new double[MotorCount];
        private long motorLoopUs = OffPulseUs;
        private long[] pwmPulseUs = new long[MotorCount]; // what the CSV shows
        private bool busReady; // the channels answer with their own values now
        private PwmSample prevPwm = new PwmSample(UndrivenUs, UndrivenUs, UndrivenUs, UndrivenUs);

        private uint lastLoopSeq;
        private bool ramping; // LOOP writes come from the Q2 ramp, not from a control step
        private int loopLatencySeen;
        private uint timerPsc;
        private uint timerArr;
        private uint[] timerCcr = new uint[4];
        private uint[] motorRegUs = new uint[4]; // MOTOR0..3 fallback read-back, 0 = unwritten
        private bool motorWritten; // a MOTOR0..3 register was written since Start

        private struct PwmSample
        {
            public PwmSample(uint c1, uint c2, uint c3, uint c4)
            {
                Ccr1 = c1;
                Ccr2 = c2;
                Ccr3 = c3;
                Ccr4 = c4;
            }

            public uint Ccr(int i)
            {
                switch(i)
                {
                case 0:
                    return Ccr1;
                case 1:
                    return Ccr2;
                case 2:
                    return Ccr3;
                default:
                    return Ccr4;
                }
            }

            // At least two channels jump at once: a new write, not the tail of a settling one.
            public bool JumpsFrom(PwmSample other)
            {
                var n = 0;
                for(var i = 0; i < MotorCount; i++)
                {
                    if(Ccr(i) != other.Ccr(i))
                    {
                        n++;
                    }
                }
                return n > 1;
            }

            public bool Unchanged(PwmSample other)
            {
                return Ccr1 == other.Ccr1 && Ccr2 == other.Ccr2 && Ccr3 == other.Ccr3 && Ccr4 == other.Ccr4;
            }

            public void CopyFrom(PwmSample other)
            {
                Ccr1 = other.Ccr1;
                Ccr2 = other.Ccr2;
                Ccr3 = other.Ccr3;
                Ccr4 = other.Ccr4;
            }

            public uint Ccr1 { get; private set; }
            public uint Ccr2 { get; private set; }
            public uint Ccr3 { get; private set; }
            public uint Ccr4 { get; private set; }
        }

        private Random random = new Random(0);
        private ulong tick; // physics ticks (1 ms) since Start
        private ulong runEndTick;
        private int imuSeq;
        private int baroSeq;
        private int rangeSeq;
        private int rcSeq;
        private int accZ;
        private uint baroP;
        private uint baroRegister;
        private bool rangeValid;
        private bool armed;
        private bool baroStuck;
        private bool finished;
        private int statusReads;
        private uint pendingStatus;
        private uint mode;
        private uint setpointMm;
        private int isrLoops;
        private int startCount;
        private int scriptIndex;
        private StreamWriter logWriter;
        private List<long> loopLatenciesUs = new List<long>();
        private Dictionary<uint, long> sampleTimeUs = new Dictionary<uint, long>();
    }
}