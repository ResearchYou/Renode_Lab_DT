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
    public class QuadPlant : IDoubleWordPeripheral, IKnownSize
    {
        public QuadPlant(IMachine machine)
        {
            this.machine = machine;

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
                return (uint)((Registers)offset - Registers.Motor0 + motorFallbackUs);
            }
            if(offset >= (long)Registers.Tim)
            {
                return ReadTimer(offset - (long)Registers.Tim);
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch((Registers)offset)
            {
            case Registers.Mode:
                mode = value;
                this.Log(LogLevel.Info, "PLANT: {0} MODE {1}", Stamp(), value);
                break;
            case Registers.Loop:
                OnLoop(value);
                break;
            }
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

            StepPhysics();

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
            motorFallbackUs = -1;
            motorTarget = new double[MotorCount];
            motorThrottle = new double[MotorCount];
            flightSeconds = 0;
            windMs = 0;
            maxThrustN = MaxThrustPerMotorN;
            loopLatenciesUs = new List<long>();
            sampleTimeUs = new Dictionary<uint, long>();
            scriptIndex = 0;
            worstAltitude = 0;
            touchdownSpeed = 0;
            finished = false;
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
            this.Log(LogLevel.Info, "PLANT: end {0} imu={1} loops={2} status_reads={3} worst_altitude_mm={4:0} touchdown_mm_s={5:0}",
                tick, imuSeq, isrLoops, statusReads, worstAltitude * 1000.0, touchdownSpeed * 1000.0);
            PrintLatency();
        }

        // Spec section 4, explicit Euler at 1 kHz. The motor command is held between LOOP writes.
        private void StepPhysics()
        {
            if(!(!armed || mode == Disarmed))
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
            sampleTimeUs[(uint)imuSeq] = (long)tick;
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
            if(loopLatenciesUs.Count == 0)
            {
                pendingStatus |= StatusBaro;
            }
        }

        private void UpdateRange()
        {
            rangeSeq++;
            var metres = z + Gaussian() * RangeNoiseM;
            rangeValid = metres >= RangeMinM && metres <= RangeMaxM;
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
            isrLoops++;
            if(seq != 0 && sampleTimeUs.TryGetValue(seq, out var sampledAt))
            {
                loopLatenciesUs.Add((long)tick - sampledAt);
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
            logWriter.Write(tick * 1000000 / (ulong)PhysicsHz); // t_us
            logWriter.Write(',');
            logWriter.Write(z.ToString("F4", CultureInfo.InvariantCulture));
            logWriter.Write(',');
            logWriter.Write(vz.ToString("F4", CultureInfo.InvariantCulture));
            for(var i = 0; i < MotorCount; i++)
            {
                logWriter.Write(',');
                logWriter.Write(motorLoopUs);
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
            while(scriptIndex < (int)(tick / PhysicsHz) && scriptIndex < RunSeconds)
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
            // Timer mirror: bus address = Tim + the TIM3 register.
            Tim = 0x80,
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
        private double[] motorTarget = new double[MotorCount];
        private double[] motorThrottle = new double[MotorCount];
        private long motorLoopUs = OffPulseUs;
        private long motorFallbackUs = -1;
        private uint timerPsc;
        private uint timerArr;
        private uint[] timerCcr = new uint[4];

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