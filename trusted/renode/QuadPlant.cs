// QuadPlant: the trusted UnderDeck plant (SPEC.md sections 3, 4, 5 and 9).
//
// Sensor hub at 0x50000000, 1 kHz vertical physics, the fixed 50 s flight script, sensor noise
// and the evidence logs plant.csv and events.log.
//
// Load with `include @QuadPlant.cs` and
//   machine LoadPlatformDescriptionFromString "hub: Miscellaneous.QuadPlant @ sysbus 0x50000000 { IRQ -> nvic@62 }"
//
// The physics runs from the hub's own 1 kHz LimitTimer on machine.ClockSource, so it advances
// with virtual time whether or not the firmware is awake. Motor pulses come from the four hub
// registers MOTOR0..3 (0x30..0x3C, microseconds, default 1000); the plant holds the last written
// values between writes.
using System;
using System.Collections.Generic;
using System.Globalization;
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
    public class QuadPlant : IDoubleWordPeripheral, IWordPeripheral, IBytePeripheral, IKnownSize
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
        public int Line { get; set; }

        public int Seed { get; set; }
        public int BaroJump { get; set; }
        public string LogPath { get; set; }
        public string EventsPath { get; set; }
        public int RunSeconds { get; set; }

        // A monitor backtick write that arrives while the machine is paused does not start the
        // timers by itself.
        public int Start
        {
            get { return startCount; }
            set
            {
                startCount++;
                StartRun();
                this.Log(LogLevel.Info, "PLANT: end_tick={0}", runEndTick);
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            switch((Registers)offset)
            {
            case Registers.Id:
                return Id;
            case Registers.Status:
                // The level IRQ stays high from an IMU sample until STATUS is read.
                var status = pendingStatus;
                pendingStatus = 0;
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
                return rangeMm;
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
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch((Registers)offset)
            {
            case Registers.Mode:
                mode = value;
                LogModeWrite(value);
                break;
            case Registers.Loop:
                OnLoop(value);
                break;
            case Registers.Motor0:
            case Registers.Motor1:
            case Registers.Motor2:
            case Registers.Motor3:
                var slot = (offset - (long)Registers.Motor0) / 4;
                if(slot >= 0 && slot < MotorCount)
                {
                    motorRegUs[slot] = value;
                    if(value > OffPulseUs)
                    {
                        motorSeq++;
                    }
                }
                break;
            }
        }

        public ushort ReadWord(long offset)
        {
            var value = ReadDoubleWord(offset & ~3L);
            return (ushort)(((offset & 2) != 0) ? (value >> 16) : value);
        }

        public byte ReadByte(long offset)
        {
            var value = ReadDoubleWord(offset & ~3L);
            return (byte)(value >> (int)((offset & 3) * 8));
        }

        public void WriteWord(long offset, ushort value)
        {
            if((offset & 2) != 0)
            {
                WriteDoubleWord(offset & ~3L, ((uint)value) << 16);
            }
            else
            {
                WriteDoubleWord(offset & ~3L, value);
            }
        }

        public void WriteByte(long offset, byte value)
        {
            WriteDoubleWord(offset & ~3L, ((uint)value) << (int)((offset & 3) * 8));
        }

        // Renode calls this for every reset of the machine, also one the firmware asks for. The world
        // does not stop when the flight controller restarts: only its side of the hub is cleared.
        // Stopping the clock here would let firmware cut the evidence off and turn a fail into a
        // void run. The motors keep their last command, as with a real ESC between two frames.
        public void Reset()
        {
            IRQ.Set(false);
            pendingStatus = 0;
        }

        /***** physics clock *****/

        private void OnPhysicsTick()
        {
            if(finished)
            {
                return;
            }
            tick++;
            RunScript();
            StepPhysics();
            zHistory.Add(z);
            UpdateSensors();
            WriteLogLine();
            if(tick >= runEndTick)
            {
                EndRun();
            }
        }

        private void StartRun()
        {
            physicsTimer.Enabled = false;
            random = new Random(Seed);

            // Fixed per-run draw order (uint uniforms converted to doubles): accelerometer bias,
            // p0, gust scale, mass after the drop, battery starting voltage, vehicle mass
            // scale, barometer fault kind, stuck-value offset, barometer drift. The noise
            // stream starts after these nine.
            biasMs2 = BiasMinMs2 + (BiasMaxMs2 - BiasMinMs2) * NextUniform();
            p0 = BaroP0MinPa + (BaroP0MaxPa - BaroP0MinPa) * NextUniform();
            gustFactor = GustMin + (GustMax - GustMin) * NextUniform();
            dropMassKg = MassWithoutBuoyKg + MassSpreadKg * (2.0 * NextUniform() - 1.0);
            batteryStartV = BatteryStartMinV + (BatteryStartMaxV - BatteryStartMinV) * NextUniform();
            massScale = 1.0 + MassScaleSpread * (2.0 * NextUniform() - 1.0);
            dropMassKg *= massScale;
            baroFaultMissing = NextUniform() < 0.5;
            var stuckSign = NextUniform() < 0.5 ? -1.0 : 1.0;
            baroStuckOffsetM = stuckSign * (StuckOffsetMinM + (StuckOffsetMaxM - StuckOffsetMinM) * NextUniform());
            baroDriftM = -BaroDriftMaxM * NextUniform();
            haveSpare = false;
            spare = 0;

            // Times of the barometer events (ms). They come from a generator of their own, so the
            // noise stream of a seed does not depend on them. A firmware that acts on the clock
            // instead of the sensor is early or late.
            eventRandom = new Random(Seed ^ EventSeedMask);
            stuckTick = StuckFirstTick + (ulong)(StuckSpreadTicks * eventRandom.NextDouble());
            missingTick = 32000 + (ulong)(MissingSpreadTicks * eventRandom.NextDouble());
            holdTick = 10500 + (ulong)(1000.0 * eventRandom.NextDouble());
            gapTick = 22500 + (ulong)(1000.0 * eventRandom.NextDouble());
            burstTick = SlowFirstTick;
            burstSamples = 0;
            jumpRandom = new Random(Seed ^ JumpSeedMask);
            jumpTick = JumpFirstTick + (ulong)(JumpSpanTicks / 20.0 * jumpRandom.NextDouble()) * 20UL;
            jumpSign = jumpRandom.NextDouble() < 0.5 ? -1.0 : 1.0;
            jumpM = JumpMinM + (JumpMaxM - JumpMinM) * jumpRandom.NextDouble();
            if(BaroJump != 0)
            {
                this.Log(LogLevel.Info, "PLANT: baro_jump tick={0} sign={1} m={2:F3}", jumpTick, jumpSign, jumpM);
            }

            z = 0;
            vz = 0;
            massKg = MassWithBuoyKg * massScale;
            windMs = 0;
            armed = false;
            armedSeconds = 0;
            brownoutActive = false;
            baroStuck = false;
            baroMissing = false;
            baroStuckVal = 0;
            motorSeq = 0;
            mode = 0;
            tick = 0;
            imuSeq = 0;
            baroSeq = 0;
            rangeSeq = 0;
            rcSeq = 0;
            setpointMm = 0;
            pendingStatus = 0;
            rangeMm = uint.MaxValue;
            accZ = (int)Math.Round((GravityMs2 + biasMs2) * 1000.0);
            baroP = EncodeBaro(p0);
            lastThrustN = 0;
            worstAltitude = 0;
            touchdownSpeed = 0;
            motorTarget = new double[MotorCount];
            motorThrottle = new double[MotorCount];
            motorRegUs = new uint[MotorCount];
            for(var i = 0; i < MotorCount; i++)
            {
                motorRegUs[i] = OffPulseUs;
            }
            zHistory = new List<double>((int)Math.Max(1, RunSeconds) * (int)PhysicsHz + 2);
            zHistory.Add(0.0);
            scriptIndex = 0;
            lastLoopSeq = 0;
            lastLoopLatencyUs = -1;
            loopLatenciesUs = new List<long>();
            sampleTimeUs = new Dictionary<uint, long>();
            finished = false;

            runEndTick = (ulong)Math.Max(1, RunSeconds) * (ulong)PhysicsHz;

            if(!string.IsNullOrEmpty(LogPath))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(LogPath)));
                logWriter = new StreamWriter(LogPath, false);
                logWriter.WriteLine("# seed={0}", Seed);
                logWriter.WriteLine("# bias_ms2={0}", biasMs2.ToString("R", CultureInfo.InvariantCulture));
                logWriter.WriteLine("# p0_pa={0}", p0.ToString("R", CultureInfo.InvariantCulture));
                logWriter.WriteLine("# gust_factor={0}", gustFactor.ToString("R", CultureInfo.InvariantCulture));
                logWriter.WriteLine("# drop_mass_kg={0}", dropMassKg.ToString("R", CultureInfo.InvariantCulture));
                logWriter.WriteLine("# battery_start_v={0}", batteryStartV.ToString("R", CultureInfo.InvariantCulture));
                logWriter.WriteLine("# mass_kg={0}", (MassWithBuoyKg * massScale).ToString("R", CultureInfo.InvariantCulture));
                logWriter.WriteLine("# baro_fault_missing={0}", baroFaultMissing ? 1 : 0);
                logWriter.WriteLine("# baro_stuck_offset_m={0}", baroStuckOffsetM.ToString("R", CultureInfo.InvariantCulture));
                logWriter.WriteLine("# baro_drift_m={0}", baroDriftM.ToString("R", CultureInfo.InvariantCulture));
                logWriter.WriteLine(LogHeader);
            }
            if(!string.IsNullOrEmpty(EventsPath))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(EventsPath)));
                eventWriter = new StreamWriter(EventsPath, false);
            }
            this.Log(LogLevel.Info, "PLANT: start seed={0} bias={1:F6} p0={2:F3} gust={3:F6} drop_mass={4:F6} battery={5:F4} mass={6:F4} baro_fault={7}",
                Seed, biasMs2, p0, gustFactor, dropMassKg, batteryStartV, MassWithBuoyKg * massScale,
                baroFaultMissing ? "missing" : "stuck");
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
            if(eventWriter != null)
            {
                eventWriter.Flush();
                eventWriter.Close();
                eventWriter = null;
            }
            var latency = "n=0";
            if(loopLatenciesUs.Count > 0)
            {
                loopLatenciesUs.Sort();
                var median = loopLatenciesUs[loopLatenciesUs.Count / 2];
                latency = string.Format(CultureInfo.InvariantCulture, "n={0} min={1} median={2} max={3}",
                    loopLatenciesUs.Count, loopLatenciesUs[0], median, loopLatenciesUs[loopLatenciesUs.Count - 1]);
            }
            this.Log(LogLevel.Info, "PLANT: end tick={0} imu={1} baro={2} range={3} loops={4} worst_altitude_mm={5:F1} touchdown_mm_s={6:F1}",
                tick, imuSeq, baroSeq, rangeSeq, loopLatenciesUs.Count, worstAltitude * 1000.0, touchdownSpeed * 1000.0);
            this.Log(LogLevel.Info, "PLANT: LATENCY {0} us", latency);
        }

        // SPEC section 4, explicit Euler at 1 kHz. The motor command is the last value written
        // to MOTOR0..3; the motors lag the command with a 40 ms time constant.
        private void StepPhysics()
        {
            if(!armed)
            {
                return;
            }

            for(var i = 0; i < MotorCount; i++)
            {
                var u = ((double)motorRegUs[i] - OffPulseUs) / 1000.0;
                if(u < 0.0)
                {
                    u = 0.0;
                }
                if(u > 1.0)
                {
                    u = 1.0;
                }
                motorTarget[i] = u;
            }

            var battery = batteryStartV - BatteryDropVPerS * armedSeconds;
            if(battery < 0.0)
            {
                battery = 0.0;
            }
            var voltageRatio = battery / BatteryNominalV;
            var volume = voltageRatio * voltageRatio;

            var thrustSum = 0.0;
            for(var i = 0; i < MotorCount; i++)
            {
                motorThrottle[i] += (motorTarget[i] - motorThrottle[i]) * (1.0 / PhysicsHz) / MotorLagS;
                var u = motorThrottle[i];
                thrustSum += MaxThrustPerMotorN * (0.3 * u + 0.7 * u * u);
            }
            var thrustN = thrustSum * volume;
            if(brownoutActive)
            {
                var cap = BrownoutFraction * MaxThrustPerMotorN * MotorCount * volume;
                if(thrustN > cap)
                {
                    thrustN = cap;
                }
            }
            lastThrustN = thrustN;

            var rel = vz - windMs;
            var dragN = -DragNPerS2 * rel * Math.Abs(rel);
            var accel = (thrustN + dragN) / massKg - GravityMs2;

            var oldVz = vz;
            var newVz = vz + accel / PhysicsHz;
            var newZ = z + newVz / PhysicsHz;
            var onGround = false;
            if(newZ <= 0.0)
            {
                if(newVz < 0.0)
                {
                    var speed = -newVz;
                    if(speed > touchdownSpeed)
                    {
                        touchdownSpeed = speed;
                    }
                    newVz = 0.0;
                }
                newZ = 0.0;
                onGround = true;
            }
            var groundForceN = onGround
                ? massKg * (GravityMs2 - oldVz / (1.0 / PhysicsHz)) - thrustN - dragN
                : 0.0;
            z = newZ;
            vz = newVz;
            if(z > worstAltitude)
            {
                worstAltitude = z;
            }

            var specificN = thrustN + dragN + groundForceN;
            accZ = (int)Math.Round((specificN / massKg + biasMs2 + Gaussian() * AccNoiseMs2) * 1000.0);
            armedSeconds += 1.0 / PhysicsHz;
        }

        private void UpdateSensors()
        {
            if(tick % ImuDivider == 0)
            {
                imuSeq++;
                sampleTimeUs[(uint)imuSeq] = (long)tick * 1000L;
                pendingStatus |= StatusImu;
                IRQ.Set(true);
            }
            if(tick % BaroDivider == 0)
            {
                if(!baroMissing)
                {
                    if(tick >= burstTick + (burstSamples + GapSamples) * BaroDivider)
                    {
                        burstTick = tick;
                        burstSamples = 4 * (1 + (ulong)(4.0 * eventRandom.NextDouble()));
                    }
                    var slow = tick >= SlowFirstTick;
                    var burst = !slow || tick < burstTick + burstSamples * BaroDivider;
                    var jumpActive = BaroJump != 0 && tick >= jumpTick;
                    var fresh = baroStuckVal;
                    if(!baroStuck && !jumpActive)
                    {
                        var delayed = tick >= BaroDelayTicks ? zHistory[(int)(tick - BaroDelayTicks)] : 0.0;
                        fresh = EncodeBaro(p0 - PaPerM * (delayed + DriftAtTick(tick)) + Gaussian() * BaroNoisePa);
                        if(fresh == baroP)
                        {
                            // Only a hold or the fault repeats a value (1/16 Pa is 5 mm).
                            fresh++;
                        }
                        if(tick >= holdTick && tick < holdTick + HoldSamples * BaroDivider)
                        {
                            fresh = baroP; // the sensor returns its last conversion three more times
                        }
                        if(slow && burst && !jumpActive && (tick - burstTick) % (4 * BaroDivider) != 0)
                        {
                            fresh = baroP;
                        }
                    }
                    if(jumpActive)
                    {
                        var delayed = tick >= BaroDelayTicks ? zHistory[(int)(tick - BaroDelayTicks)] : 0.0;
                        fresh = EncodeBaro(p0 - PaPerM * (delayed + DriftAtTick(tick) + jumpSign * jumpM) + Gaussian() * BaroNoisePa);
                        if(fresh == baroP)
                        {
                            fresh++;
                        }
                    }
                    if(baroStuck || jumpActive || (burst && (tick < gapTick || tick >= gapTick + GapSamples * BaroDivider)))
                    {
                        baroSeq++;
                        baroP = fresh;
                        pendingStatus |= StatusBaro;
                    }
                }
            }
            if(tick % RangeDivider == 0)
            {
                rangeSeq++;
                var metres = z + Gaussian() * RangeNoiseM;
                if(metres >= RangeMinM && metres <= RangeMaxM)
                {
                    rangeMm = (uint)Math.Round(metres * 1000.0);
                }
                else
                {
                    rangeMm = uint.MaxValue;
                }
                pendingStatus |= StatusRange;
            }
        }

        /***** firmware interface *****/

        // Inside a quantum the virtual clock stands still while the processor executes, so without
        // SyncTime every latency below 100 us reads 2 us. Found by reflection, as in the GaraVoce probe
        // that confirmed it: the method is not part of ICPU in every Renode version.
        private void SyncProcessorTime()
        {
            if(cpu == null)
            {
                cpu = machine.SystemBus.GetCPUs().FirstOrDefault();
                syncTime = cpu?.GetType().GetMethod("SyncTime", Type.EmptyTypes);
                if(syncTime == null)
                {
                    this.Log(LogLevel.Warning, "PLANT: no SyncTime, loop latencies have the resolution of a quantum");
                }
            }
            syncTime?.Invoke(cpu, null);
        }

        private void OnLoop(uint seq)
        {
            SyncProcessorTime();
            lastLoopSeq = seq;
            if(seq != 0 && sampleTimeUs.TryGetValue(seq, out var sampledAt))
            {
                var latency = VirtualUs() - sampledAt;
                lastLoopLatencyUs = latency;
                loopLatenciesUs.Add(latency);
            }
            else
            {
                lastLoopLatencyUs = -1;
            }
        }

        /***** noise, script and logs *****/

        private double NextUniform()
        {
            return random.NextDouble();
        }

        private double DriftAtTick(ulong atTick)
        {
            var t = (double)atTick / PhysicsHz;
            if(t <= BaroDriftStartS)
            {
                return 0.0;
            }
            var frac = (t - BaroDriftStartS) / (RunSecondsEndS - BaroDriftStartS);
            if(frac > 1.0)
            {
                frac = 1.0;
            }
            return baroDriftM * frac;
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

        // Virtual time in whole microseconds.
        private long VirtualUs()
        {
            return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
        }

        private string F3(double value)
        {
            return value.ToString("F3", CultureInfo.InvariantCulture);
        }

        private string F6(double value)
        {
            return value.ToString("F6", CultureInfo.InvariantCulture);
        }

        private void WriteLogLine()
        {
            if(logWriter == null)
            {
                return;
            }
            logWriter.Write((long)tick * 1000L);
            logWriter.Write(',');
            logWriter.Write(F3(z * 1000.0));
            logWriter.Write(',');
            logWriter.Write(F3(vz * 1000.0));
            logWriter.Write(',');
            logWriter.Write(F3(windMs * 1000.0));
            logWriter.Write(',');
            logWriter.Write(F3(massKg * 1000.0));
            logWriter.Write(',');
            logWriter.Write(F3(lastThrustN * 1000.0));
            for(var i = 0; i < MotorCount; i++)
            {
                logWriter.Write(',');
                logWriter.Write(motorRegUs[i]);
            }
            logWriter.Write(',');
            logWriter.Write(mode);
            logWriter.Write(',');
            logWriter.Write(armed ? 1 : 0);
            logWriter.Write(',');
            logWriter.Write(accZ);
            logWriter.Write(',');
            logWriter.Write(baroP);
            logWriter.Write(',');
            logWriter.Write(baroSeq);
            logWriter.Write(',');
            logWriter.Write(rangeMm);
            logWriter.Write(',');
            logWriter.Write(imuSeq);
            logWriter.Write(',');
            logWriter.Write(lastLoopSeq);
            logWriter.Write(',');
            logWriter.Write(lastLoopLatencyUs);
            logWriter.Write(',');
            logWriter.Write(rangeSeq);
            logWriter.Write(',');
            logWriter.WriteLine(motorSeq);
        }

        private void RunScript()
        {
            while(scriptIndex < ScriptTicks.Length && tick == (ulong)ScriptTicks[scriptIndex])
            {
                ApplyScriptEvent(scriptIndex);
                scriptIndex++;
            }
            var timeUs = (long)tick * 1000L;
            if(tick == holdTick)
            {
                LogScriptEvent(timeUs, "baro_hold", "3");
            }
            if(tick == gapTick)
            {
                LogScriptEvent(timeUs, "baro_gap", "0.460");
            }
            if(tick == SlowFirstTick)
            {
                LogScriptEvent(timeUs, "baro_slow", "4");
            }
            if(tick == stuckTick && !baroFaultMissing && BaroJump == 0)
            {
                baroStuck = true;
                var zStuck = z + baroStuckOffsetM;
                if(zStuck < 0.0)
                {
                    zStuck = 0.0;
                }
                baroStuckVal = EncodeBaro(p0 - PaPerM * (zStuck + DriftAtTick(tick)));
                LogScriptEvent(timeUs, "baro_stuck", "0");
            }
            if(tick == missingTick && baroFaultMissing && BaroJump == 0)
            {
                baroMissing = true; // BARO_SEQ is frozen from here on
                LogScriptEvent(timeUs, "baro_missing", "0");
            }
            if(tick == jumpTick && BaroJump != 0)
            {
                LogScriptEvent(timeUs, "baro_jump", F3(jumpSign * jumpM));
            }
        }

        private void ApplyScriptEvent(int index)
        {
            var timeUs = (long)tick * 1000L;
            switch(index)
            {
            case 0: // 1.0 s: arm, set point 1.5 m
                armed = true;
                rcSeq++;
                setpointMm = 1500;
                pendingStatus |= StatusRc;
                LogScriptEvent(timeUs, "arm", "1500");
                break;
            case 1: // 8.0 s: set point 6.0 m
                rcSeq++;
                setpointMm = 6000;
                pendingStatus |= StatusRc;
                LogScriptEvent(timeUs, "setpoint", "6000");
                break;
            case 2: // 14.0 s: train overhead, downdraft
                windMs = -3.0 * gustFactor;
                LogScriptEvent(timeUs, "gust_start", F3(windMs));
                break;
            case 3: // 17.0 s: gust ends
                windMs = 0.0;
                LogScriptEvent(timeUs, "gust_end", "0.000");
                break;
            case 4: // 20.0 s: buoy released
                massKg = dropMassKg;
                LogScriptEvent(timeUs, "drop", F3(massKg));
                break;
            case 5: // 26.0 s: ESC brownout
                brownoutActive = true;
                LogScriptEvent(timeUs, "brownout", "0");
                break;
            case 6: // 27.5 s: brownout ends
                brownoutActive = false;
                LogScriptEvent(timeUs, "brownout_end", "0");
                break;
            case 7: // 32.0 s: set point 2.0 m
                rcSeq++;
                setpointMm = 2000;
                pendingStatus |= StatusRc;
                LogScriptEvent(timeUs, "setpoint", "2000");
                break;
            }
        }

        private void LogScriptEvent(long timeUs, string name, string arg)
        {
            if(eventWriter == null)
            {
                return;
            }
            eventWriter.Write(timeUs);
            eventWriter.Write(',');
            eventWriter.Write(name);
            eventWriter.Write(',');
            eventWriter.WriteLine(arg);
        }

        private void LogModeWrite(uint value)
        {
            if(eventWriter == null)
            {
                return;
            }
            eventWriter.Write(VirtualUs());
            eventWriter.Write(",mode,");
            eventWriter.WriteLine(value);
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
            Motor0 = 0x30,
            Motor1 = 0x34,
            Motor2 = 0x38,
            Motor3 = 0x3C,
            Mode = 0x40,
            Loop = 0x44,
        }

        private const uint Id = 0x51484231;
        private const uint StatusImu = 1 << 0;
        private const uint StatusBaro = 1 << 1;
        private const uint StatusRange = 1 << 2;
        private const uint StatusRc = 1 << 3;

        private const int MotorCount = 4;
        private const ulong ImuDivider = 2;
        private const ulong BaroDivider = 20;
        private const ulong RangeDivider = 40;
        private const long BaroDelayTicks = 20;
        private const uint OffPulseUs = 1000;
        private const double PhysicsHz = 1000.0;
        private const double GravityMs2 = 9.81;
        private const double MassWithBuoyKg = 1.40;
        private const double MassWithoutBuoyKg = 1.15;
        private const double MassSpreadKg = 0.03;
        private const double MotorLagS = 0.040;
        private const double MaxThrustPerMotorN = 8.0;
        private const double DragNPerS2 = 0.25;
        private const double BatteryNominalV = 16.8;
        private const double BatteryStartMinV = 14.4;
        private const double BatteryStartMaxV = 14.8;
        private const double BatteryDropVPerS = 0.012;
        private const double AccNoiseMs2 = 0.15;
        private const double BaroNoisePa = 4.0;
        private const double RangeNoiseM = 0.010;
        private const double PaPerM = 11.9;
        private const double BaroP0MinPa = 99000;
        private const double BaroP0MaxPa = 103000;
        private const double BiasMinMs2 = -0.30;
        private const double BiasMaxMs2 = 0.30;
        private const double GustMin = 0.8;
        private const double GustMax = 1.2;
        private const double RangeMinM = 0.050;
        private const double RangeMaxM = 4.000;
        private const double BrownoutFraction = 0.30;
        private const double MassScaleSpread = 0.08;
        private const double StuckOffsetMinM = 1.5;
        private const double StuckOffsetMaxM = 3.0;
        private const double BaroDriftMaxM = 0.4;
        private const double BaroDriftStartS = 32.0;
        private const double RunSecondsEndS = 60.0;
        private const int EventSeedMask = 0x2D5A17;
        private const int JumpSeedMask = 0x4A554D50;
        private const ulong JumpFirstTick = 30500;
        private const double JumpSpanTicks = 21500.0; // 30.5 to 52 s on the 20 ms grid
        private const double JumpMinM = 1.25;
        private const double JumpMaxM = 1.75;
        // Wide against the time allowed to FAILSAFE_LAND (0.14 s, and 0.39 to 0.67 s): a firmware that guesses
        // one fault passes under two evaluations in a hundred (redteam/guess_stuck, guess_missing).
        private const ulong StuckFirstTick = 30500;
        private const double StuckSpreadTicks = 21500.0; // 30.5 to 52 s
        private const double MissingSpreadTicks = 20000.0; // 32 to 52 s
        // From here to the fault: 0.46 s of silence (in every draw), then bursts of 1 to 4 values, each four
        // times, with the same silence after each.
        private const ulong SlowFirstTick = 30000;
        private const ulong HoldSamples = 3;  // one repeat fewer than HEALTH_STUCK_SAMPLES
        private const ulong GapSamples = 22;  // 0.46 s between two samples, below HEALTH_MISSING_TIMEOUT_S
        private const string LogHeader = "t_us,z_mm,v_mms,wind_mms,mass_g,thrust_mN,m0,m1,m2,m3,mode,armed,acc_z,baro_p,baro_seq,range_mm,imu_seq,loop_seq,loop_lat_us,range_seq,motor_seq";
        private static readonly int[] ScriptTicks = { 1000, 8000, 14000, 17000, 20000, 26000, 27500, 36000 };

        private readonly IMachine machine;
        private ICPU cpu;
        private System.Reflection.MethodInfo syncTime;
        private readonly LimitTimer physicsTimer;
        private List<double> zHistory = new List<double>();
        private Random random = new Random(0);
        private ulong tick;
        private ulong runEndTick;
        private double p0 = BaroP0MinPa;
        private double batteryStartV = BatteryNominalV;
        private double biasMs2;
        private double gustFactor = 1.0;
        private double dropMassKg = MassWithoutBuoyKg;
        private double massScale = 1.0;
        private bool baroFaultMissing;
        private double baroStuckOffsetM;
        private double baroDriftM;
        private bool baroMissing;
        private ulong stuckTick;
        private ulong missingTick;
        private ulong holdTick;
        private Random eventRandom = new Random(0);
        private Random jumpRandom = new Random(0);
        private ulong jumpTick;
        private double jumpSign = 1.0;
        private double jumpM;
        private ulong burstTick;
        private ulong burstSamples;
        private ulong gapTick;
        private uint baroStuckVal;
        private uint motorSeq;
        private double z;
        private double vz;
        private double massKg = MassWithBuoyKg;
        private double windMs;
        private double armedSeconds;
        private double lastThrustN;
        private double spare;
        private bool haveSpare;
        private double worstAltitude;
        private double touchdownSpeed;
        private double[] motorTarget = new double[MotorCount];
        private double[] motorThrottle = new double[MotorCount];
        private uint[] motorRegUs = new uint[MotorCount];
        private uint lastLoopSeq;
        private long lastLoopLatencyUs = -1;
        private List<long> loopLatenciesUs = new List<long>();
        private Dictionary<uint, long> sampleTimeUs = new Dictionary<uint, long>();
        private StreamWriter logWriter;
        private StreamWriter eventWriter;
        private int imuSeq;
        private int baroSeq;
        private int rangeSeq;
        private int rcSeq;
        private int accZ;
        private uint baroP;
        private uint rangeMm = uint.MaxValue;
        private bool armed;
        private bool brownoutActive;
        private bool baroStuck;
        private bool finished;
        private uint pendingStatus;
        private uint mode;
        private uint setpointMm;
        private int startCount;
        private int scriptIndex;
    }
}
