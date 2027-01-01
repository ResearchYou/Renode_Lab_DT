// SlideStage trusted plant: the stage (true positions, rotor, home switches with bounce,
// reference mark, slip), the bench (plan, request/answer registers, STOP, timeouts) and the
// one evidence log stage.log.  The host model stage.py is the reference; StagePlant plays its
// Triangle: stage.Stage + stage.Sim (bench) and logs as SPEC section 2 lists.
//
//   machine LoadPlatformDescriptionFromString "plant: Miscellaneous.StagePlant @ sysbus 0x50000000 { IRQ -> nvic@62; HomeX -> gpioPortC@6; HomeY -> gpioPortC@7; Mark -> gpioPortC@8 }"
//   machine LoadPlatformDescriptionFromString "gpioPortD: { 0 -> plant@0; 1 -> plant@1; 2 -> plant@2; 3 -> plant@3; 4 -> plant@4; 5 -> plant@5 }"
//   sysbus.plant LogPath "/path/stage.log"
//   sysbus.plant Plan "/path/plan.txt"
// Log: "<t_us> LOAD <instructions the processor has executed> <its PerformanceInMips>" right after
// the first REQ line and right before END; a sleeping processor executes none.
//
// Registers (32-bit, 0x50000000):
//   0x00 OP (1 move, 2 home; written by the model when a request is offered)
//   0x04 X_UM, 0x08 Y_UM (signed; written by the model)
//   0x0C STOP (1 = the bench asks a stop during a move; cleared with the answer)
//   0x10 ANS_ST, 0x14 ANS_X, 0x18 ANS_Y (written by the firmware before the commit)
//   0x1C REQ_ID (the open request's number; write the request number to commit the answer,
//        write 0 to acknowledge the request interrupt)
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class StagePlant : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        // Constants of stage.py (trusted plant matches the host model, tolerances included).
        private const int StepNum = 83, StepDen = 8;
        private const int VStart = 100, VMax = 1900, Accel = 20000;
        private const double FStartPhys = 115.0, FMaxPhys = 2090.0, APhys = 23000.0;
        private const double WTimeUs = 20000.0, QuantMaxUs = 10.0;
        private const int BackoffSteps = 20;
        private const long BounceMaxUs = 2000, BounceClusterUs = 2500, StampUs = 100000;
        private const long GapUs = 1000, TimeoutUs = 12000000, StopFallbackUs = 2500000;
        private const int GiveUp = 3;
        private const int MarkSteps = 578;

        private class Op
        {
            public string Kind = "move";
            public int X, Y;
            public string Stop = "";
            public long SlipUs;
            public int SlipSteps;
            public bool Line;
        }

        private class Ev
        {
            public long T;
            public long Seq;
            public string Kind;
            public object Data;
        }

        private class BounceData
        {
            public string Axis, Name;
            public int Val, Tok;
        }

        public StagePlant(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "stage", 1000,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
            cpu = machine.SystemBus.GetCPUs().First();
            syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            haltProp = cpu.GetType().GetProperty("IsHalted");
            instructions = cpu.GetType().GetProperty("ExecutedInstructions");
            rate = cpu.GetType().GetProperty("PerformanceInMips");
            if(instructions == null || rate == null) throw new InvalidDataException("the processor model counts no instructions");
            mips = Convert.ToUInt64(rate.GetValue(cpu, null), CultureInfo.InvariantCulture);
        }

        public GPIO IRQ { get; } = new GPIO();
        public GPIO HomeX { get; } = new GPIO();
        public GPIO HomeY { get; } = new GPIO();
        public GPIO Mark { get; } = new GPIO();
        public long Size => 0x100;

        public string LogPath { get; set; }

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    LoadPlan(value);
                    log = new StreamWriter(LogPath, false, new UTF8Encoding(false)) { AutoFlush = true };
                    StartRun();
                }
                catch(Exception e)
                {
                    Console.Error.WriteLine("STAGE PLANT ERROR " + e);
                    Console.Error.Flush();
                    Environment.Exit(4);
                }
                Console.WriteLine("STAGE_PLANT_READY");
                Console.Out.Flush();
            }
        }

        public void Reset() { IRQ.Set(false); }

        public void Finish()
        {
            if(log != null)
            {
                log.Flush();
                log.Close();
                log = null;
            }
            Console.WriteLine(ended ? "STAGE_PLANT_FINISHED" : "STAGE_PLANT_NOT_ENDED");
        }

        // ---- registers -------------------------------------------------------------------------
        public uint ReadDoubleWord(long offset)
        {
            Sync();
            switch(offset)
            {
            case 0x00: return (uint)opReg;
            case 0x04: return unchecked((uint)xUm);
            case 0x08: return unchecked((uint)yUm);
            case 0x0C: return stopReg ? 1u : 0u;
            case 0x1C: return (uint)reqIdReg;
            case 0x20: return 0x53530001u;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(log == null || ended) return;
            var t = Sync();
            switch(offset)
            {
            case 0x10: ansSt = (int)value; break;
            case 0x14: ansX = unchecked((int)value); break;
            case 0x18: ansY = unchecked((int)value); break;
            case 0x1C:
                if(value == 0) { IRQ.Set(false); return; }
                CommitAnswer(t, (long)value);
                break;
            }
        }

        // ---- pins from the board (PD0..PD5) ----------------------------------------------------
        public void OnGPIO(int number, bool value)
        {
            if(log == null || ended || number < 0 || number >= 6) return;
            var t = Sync();
            var v = value ? 1 : 0;
            var axis = number < 3 ? "x" : "y";
            var which = number % 3;       // 0 STEP, 1 DIR, 2 ENABLE
            if(which == 0)
            {
                if(prevStep[number] == value) return;
                prevStep[number] = value;
                if(value)
                {
                    StepEdge(t, axis);
                }
            }
            else if(which == 1)
            {
                if(prevDir[number] == value) return;
                prevDir[number] = value;
                var dv = value ? 1 : -1;
                st.dir[axis] = dv;
                Log(t, "DIR axis=" + axis + " val=" + dv);
            }
            else
            {
                if(prevEn[number] == value) return;
                prevEn[number] = value;
                st.en[axis] = value;
                Log(t, "EN axis=" + axis + " val=" + v);
                if(value)
                {
                    ts[axis] = new List<long> { t };
                    moving[axis] = true;
                }
                else
                {
                    var list = ts[axis];
                    if(list.Count >= 2)
                    {
                        double dt = list[list.Count - 1] - list[list.Count - 2];
                        double vMid = 1000000.0 / dt;
                        double vEnd = vMid - 0.5 * APhys * dt / 1000000.0;
                        if(vEnd > FStartPhys)
                        {
                            int d = lastDir[axis];
                            st.truePos[axis] -= d;
                            Log(t, "LOST axis=" + axis + " reason=stop dir=" + d + " back=1");
                            st.lostCount++;
                        }
                    }
                    moving[axis] = false;
                }
            }
        }

        private void StepEdge(long t, string axis)
        {
            var en = st.en[axis];
            var d = st.dir[axis];
            if(!en || !st.en[axis])
            {
                Log(t, "STEP axis=" + axis + " dir=" + d + " en=0");
                return;
            }
            var reason = CheckStep(axis, t);
            if(reason != null)
            {
                // stage.py logs LOST instead of STEP for a pulse the rotor could not follow
                Log(t, "LOST axis=" + axis + " reason=" + reason + " dir=" + d);
                st.lostCount++;
                return;
            }
            lastDir[axis] = d;
            st.truePos[axis] += d;
            Log(t, "STEP axis=" + axis + " dir=" + d + " en=1");
            UpdateSwitches(axis, t);
            ObserveStep(t, axis);
        }

        private string CheckStep(string axis, long t)
        {
            var list = ts[axis];
            if(list.Count == 0) return "speed";
            var dt = t - list[list.Count - 1];
            if(dt <= 0) return "speed";
            double vMid = 1000000.0 / dt;
            if(vMid > FMaxPhys) return "speed";
            if(list.Count == 1)
            {
                if(vMid > VStart + 0.5 * APhys * dt / 1000000.0) return "start";
                list.Add(t);
                return null;
            }
            double elapsed = t - list[0];
            double W = Math.Min(WTimeUs, elapsed / 2.0);
            if(W < 50.0) { list.Add(t); return null; }
            list.Add(t);
            int n = list.Count - 1;
            Func<double, double> posAt = x =>
            {
                if(x <= list[0]) return 0.0;
                if(x >= list[list.Count - 1]) return (double)n;
                int lo = 0, hi = list.Count - 1;
                while(hi - lo > 1)
                {
                    int mid = (lo + hi) / 2;
                    if(list[mid] <= x) lo = mid; else hi = mid;
                }
                return lo + (x - list[lo]) / (double)(list[hi] - list[lo]);
            };
            double p2 = (double)n;
            double p1 = posAt(t - W);
            double p0 = posAt(t - 2.0 * W);
            double v2 = (p2 - p1) / W * 1000000.0;
            double v1 = (p1 - p0) / W * 1000000.0;
            if(Math.Abs(v2 - v1) / (W / 1000000.0) > APhys)
            {
                list.RemoveAt(list.Count - 1);
                return "accel";
            }
            return null;
        }

        // ---- switches, mark, slip --------------------------------------------------------------
        private void UpdateSwitches(string axis, long t)
        {
            if(level != 2) return;
            var target = st.truePos[axis] <= homePos[axis] ? 1 : 0;
            if(target != sw[axis + ":" + "home"])
            {
                SwitchEdge(axis, "home", target, t, true);
            }
            if(axis == "x")
            {
                target = st.truePos["x"] >= markPos ? 1 : 0;
                if(target != sw["x" + ":" + "mark"])
                {
                    SwitchEdge("x", "mark", target, t, false);
                }
            }
        }

        private void SwitchEdge(string axis, string name, int val, long t, bool bounce)
        {
            sw[axis + ":" + name] = val;
            Log(t, "SWITCH axis=" + axis + " name=" + name + " val=" + val);
            DriveSwitches();
            if(bounce && name == "home" && level == 2)
            {
                bounceTok[axis + ":" + name]++;
                var token = bounceTok[axis + ":" + name];
                var rng = new Random(unchecked(seed * 7919 + level + bounceTok[axis + ":" + name] * 131));
                int nExtra = 2 * (1 + rng.Next(0, 2));
                var offsets = new List<long>();
                for(int i = 0; i < nExtra; i++) offsets.Add(120 + rng.Next(0, 340));
                offsets.Sort();
                long total = offsets[offsets.Count - 1];
                if(total > BounceMaxUs)
                    offsets = offsets.Select(o => (long)(o * BounceMaxUs / total)).ToList();
                int state = val;
                for(int k = 0; k < offsets.Count; k++)
                {
                    state = 1 - state;
                    int v = (k < offsets.Count - 1) ? state : val;
                    var bd = new BounceData { Axis = axis, Name = name, Val = v, Tok = token };
                    Sched(t + Math.Max(1, offsets[k]), "bounce", bd);
                }
            }
        }

        private void OnBounce(long t, BounceData bd)
        {
            if(bd.Tok != bounceTok[bd.Axis + ":" + bd.Name]) return;
            if(sw[bd.Axis + ":" + bd.Name] != bd.Val)
            {
                sw[bd.Axis + ":" + bd.Name] = bd.Val;
                Log(t, "SWITCH axis=" + bd.Axis + " name=" + bd.Name + " val=" + bd.Val);
                DriveSwitches();
            }
        }

        private void DriveSwitches()
        {
            HomeX.Set(sw["x" + ":" + "home"] == 1);
            HomeY.Set(sw["y" + ":" + "home"] == 1);
            Mark.Set(sw["x" + ":" + "mark"] == 1);
        }

        private void Slip(string axis, int steps, long t)
        {
            st.truePos[axis] += steps;
            Log(t, "SLIP axis=" + axis + " steps=" + steps);
            UpdateSwitches(axis, t);
        }

        // ---- bench: plan, loop, log ------------------------------------------------------------
        private void LoadPlan(string path)
        {
            var lines = File.ReadAllLines(path);
            if(lines.Length < 10 || lines[0] != "SSPLAN 1" || lines[lines.Length - 1] != "END")
                throw new InvalidDataException("not a complete SSPLAN 1 plan");
            for(int i = 1; i < lines.Length - 1; i++)
            {
                var line = lines[i];
                if(line.Length == 0) continue;
                var w = line.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                switch(w[0])
                {
                case "level": level = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "seed": seed = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "home_x": homePos["x"] = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "home_y": homePos["y"] = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "init_x": st.truePos["x"] = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "init_y": st.truePos["y"] = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "mark_steps": markSteps = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "slip_index": slipIndex = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "op":
                    {
                        var op = new Op { Kind = w[1] };
                        for(int k = 2; k < w.Length; k++)
                        {
                            var kv = w[k].Split('=');
                            if(kv.Length != 2) throw new InvalidDataException(line);
                            switch(kv[0])
                            {
                            case "x": op.X = int.Parse(kv[1], CultureInfo.InvariantCulture); break;
                            case "y": op.Y = int.Parse(kv[1], CultureInfo.InvariantCulture); break;
                            case "stop": op.Stop = kv[1] == "-" ? "" : kv[1]; break;
                            case "slip_us": op.SlipUs = long.Parse(kv[1], CultureInfo.InvariantCulture); break;
                            case "slip_steps": op.SlipSteps = int.Parse(kv[1], CultureInfo.InvariantCulture); break;
                            case "line": op.Line = kv[1] == "1"; break;
                            }
                        }
                        ops.Add(op);
                        break;
                    }
                default: throw new InvalidDataException("unknown plan line: " + line);
                }
            }
            markPos = homePos["x"] + markSteps;
            if(level == 2)
            {
                sw["x" + ":" + "home"] = st.truePos["x"] <= homePos["x"] ? 1 : 0;
                sw["y" + ":" + "home"] = st.truePos["y"] <= homePos["y"] ? 1 : 0;
                sw["x" + ":" + "mark"] = st.truePos["x"] >= markPos ? 1 : 0;
            }
            for(int i = 0; i < 6; i++) { prevStep[i] = false; prevDir[i] = false; prevEn[i] = false; }
            st.en["x"] = st.en["y"] = false;
            st.dir["x"] = st.dir["y"] = -1;
            lastDir["x"] = lastDir["y"] = 1;
            ts["x"] = new List<long>();
            ts["y"] = new List<long>();
            moving["x"] = moving["y"] = false;
        }

        private void StartRun()
        {
            Log(0, "MODEL slidestage 1 level=" + level + " seed=" + seed);
            DriveSwitches();
            Sched(200000, "bench_next", null);
            Sched(StampUs, "stamp", null);
            Arm();
        }

        private void Sched(long t, string kind, object data)
        {
            if(t < Now()) t = Now();
            events.Add(new Ev { T = t, Seq = seq++, Kind = kind, Data = data });
            if(!inTimer) Arm();
        }

        private void Arm()
        {
            if(ended || events.Count == 0) { timer.Enabled = false; return; }
            var next = events.Min(e => e.T);
            var delay = Math.Max(1, next - Now());
            timer.Enabled = false;
            timer.Limit = (ulong)delay;
            timer.Value = 0;
            timer.Enabled = true;
        }

        private void OnTimer()
        {
            if(ended) { timer.Enabled = false; return; }
            inTimer = true;
            var t = Now();
            while(events.Count > 0)
            {
                var e = events.OrderBy(x => x.T).ThenBy(x => x.Seq).First();
                if(e.T > t) break;
                events.Remove(e);
                Apply(e, e.T);
                if(ended) { inTimer = false; timer.Enabled = false; return; }
                t = Now();
            }
            inTimer = false;
            Arm();
        }

        private void Apply(Ev e, long t)
        {
            switch(e.Kind)
            {
            case "stamp":
                if(t >= nextStamp)
                {
                    Log(t, "STAMP", true);
                    nextStamp = t + StampUs;
                }
                Sched(nextStamp, "stamp", null);
                break;
            case "bench_next":
                IssueNext(t);
                break;
            case "bench_timeout":
                OnTimeout(t, (int)e.Data);
                break;
            case "stop_fallback":
                {
                    int n = (int)e.Data;
                    if(openN == n && openOp != null && openOp.Kind == "move" && openOp.Stop != "" && !stopFired)
                    {
                        stopFired = true;
                        Log(t, "STOP n=" + n + " phase=missed");
                        stopReg = true;
                    }
                    break;
                }
            case "slip":
                {
                    Slip("x", (int)e.Data, t);
                    pendingSlips--;
                    if(pendingSlips == 0 && finishWhenSlips && !ended) FinishRun(Math.Max(t, finishT), t);
                    break;
                }
            case "bounce":
                OnBounce(t, (BounceData)e.Data);
                break;
            }
        }

        private void IssueNext(long t)
        {
            if(idx >= ops.Count) { FinishRun(t, t); return; }
            var op = ops[idx];
            int i = idx++;
            reqN++;
            int n = reqN;
            openN = n;
            openOp = op;
            openI = i;
            stopFired = false;
            stopPrev = null;
            stopCount = 0;
            stopDts.Clear();
            if(op.Kind == "home")
                Log(t, "REQ n=" + n + " i=" + i + " op=home x=0 y=0");
            else
                Log(t, "REQ n=" + n + " i=" + i + " op=move x=" + op.X + " y=" + (level == 2 ? op.Y : 0));
            if(n == 1)
                Log(t, "LOAD " + Count() + " " + mips);
            Sched(t + TimeoutUs, "bench_timeout", n);
            if(op.SlipUs > 0)
            {
                pendingSlips++;
                Sched(t + op.SlipUs, "slip", op.SlipSteps);
            }
            if(op.Stop != "") Sched(t + StopFallbackUs, "stop_fallback", n);
            // offer the request to the firmware
            opReg = op.Kind == "home" ? 2 : 1;
            xUm = op.X;
            yUm = level == 2 ? op.Y : 0;
            reqIdReg = n;
            IRQ.Set(true);
        }

        private void OnTimeout(long t, int n)
        {
            if(openN != n) return;
            openN = -1;
            openOp = null;
            unanswered++;
            if(unanswered >= GiveUp)
            {
                Log(t, "GIVEUP");
                giveup = true;
                FinishRun(t, t);
                return;
            }
            IRQ.Set(false);
            Sched(t + GapUs, "bench_next", null);
        }

        private void CommitAnswer(long t, long n)
        {
            var stName = ansSt == 0 ? "done" : ansSt == 1 ? "refused" : "fault";
            Log(t, "ANS n=" + n + " st=" + stName + " x=" + ansX + " y=" + (level == 2 ? ansY : 0));
            var isOpen = openN == n;
            stopReg = false;
            IRQ.Set(false);
            reqIdReg = 0;
            if(isOpen)
            {
                if(openOp != null && openOp.Kind == "move" && openOp.Stop != "" && !stopFired)
                {
                    Log(t, "STOP n=" + n + " phase=missed");
                    stopFired = true;
                }
                openN = -1;
                openOp = null;
                unanswered = 0;
                Sched(t + GapUs, "bench_next", null);
            }
        }

        private void ObserveStep(long t, string ax)
        {
            var op = openOp;
            if(op == null || op.Kind != "move" || op.Stop == "" || stopFired || ax != "x") return;
            if(stopPrev == null) { stopPrev = t; return; }
            var dt = t - stopPrev.Value;
            stopPrev = t;
            stopCount++;
            stopDts.Add(dt);
            if(stopDts.Count > 12) stopDts.RemoveAt(0);
            bool fire = false;
            var phase = op.Stop;
            if(phase == "accel")
            {
                if(stopCount >= 4)
                {
                    var recent = stopDts[stopDts.Count - 1];
                    long earlier = 0;
                    int from = Math.Max(0, stopDts.Count - 6);
                    for(int k = from; k < stopDts.Count - 1; k++) earlier = Math.Max(earlier, stopDts[k]);
                    if(recent < 0.92 * earlier) fire = true;
                }
            }
            else if(phase == "cruise")
            {
                if(stopCount >= 12)
                {
                    var w = stopDts.Skip(Math.Max(0, stopDts.Count - 8)).ToList();
                    double avg = w.Average();
                    double mn = w.Min(), mx = w.Max();
                    if(mx - mn <= Math.Max(25.0, 0.03 * avg) && avg <= 1000) fire = true;
                }
            }
            else if(phase == "decel")
            {
                if(stopCount >= 6)
                {
                    if(stopDts.Count >= 3 && stopDts[stopDts.Count - 1] > 1.08 * stopDts[stopDts.Count - 2]
                       && stopDts[stopDts.Count - 2] > 1.04 * stopDts[stopDts.Count - 3]) fire = true;
                }
            }
            if(fire)
            {
                stopFired = true;
                Log(t, "STOP n=" + reqN + " phase=" + phase);
                stopReg = true;
            }
        }

        private void FinishRun(long t, long now)
        {
            if(ended) return;
            if(pendingSlips > 0)
            {
                finishWhenSlips = true;
                finishT = t;
                return;
            }
            long endT = (t / StampUs + 1) * StampUs;
            // flush stamps up to endT-? write STAMPs then END
            while(nextStamp <= endT)
            {
                Log(nextStamp, "STAMP", true);
                nextStamp += StampUs;
            }
            Log(endT, "LOAD " + Count() + " " + mips, true);
            Log(endT, "END", true);
            ended = true;
            timer.Enabled = false;
            IRQ.Set(false);
            log.Flush();
            Console.WriteLine("STAGE_PLANT_END t=" + endT + " requests=" + reqN);
            Console.Out.Flush();
            try { haltProp.SetValue(cpu, true, null); } catch { }
        }

        private long Sync()
        {
            if(cpu != null && (haltProp == null || !(bool)haltProp.GetValue(cpu, null)))
            {
                if(syncTime != null) syncTime.Invoke(cpu, null);
            }
            return Now();
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private ulong Count()
        {
            return Convert.ToUInt64(instructions.GetValue(cpu, null), CultureInfo.InvariantCulture);
        }

        private void Log(long t, string text, bool exact = false)
        {
            if(log == null || ended) return;
            // STAMP lines of the model's own clock, inserted before the first line at or after them
            if(!exact)
            {
                while(nextStamp <= t)
                {
                    log.Write(nextStamp.ToString(CultureInfo.InvariantCulture) + " STAMP\n");
                    nextStamp += StampUs;
                }
            }
            log.Write(t.ToString(CultureInfo.InvariantCulture) + " " + text + "\n");
        }

        // state
        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly ICPU cpu;
        private readonly MethodInfo syncTime;
        private readonly PropertyInfo haltProp;
        private readonly PropertyInfo instructions;
        private readonly PropertyInfo rate;
        private readonly ulong mips;
        private StreamWriter log;
        private string planPath;
        private bool ended, inTimer;
        private long seq, nextStamp = StampUs;
        private int level, seed, markSteps, slipIndex = -1, markPos;
        private readonly List<Op> ops = new List<Op>();
        private readonly List<Ev> events = new List<Ev>();
        private readonly Dictionary<string, int> homePos = new Dictionary<string, int> { { "x", 0 }, { "y", 0 } };
        private readonly Dictionary<string, int> lastDir = new Dictionary<string, int> { { "x", 1 }, { "y", 1 } };
        private readonly Dictionary<string, List<long>> ts = new Dictionary<string, List<long>>();
        private readonly Dictionary<string, bool> moving = new Dictionary<string, bool>();
        private readonly Dictionary<string, int> sw = new Dictionary<string, int>
            { { "x:home", 0 }, { "y:home", 0 }, { "x:mark", 0 } };
        private readonly Dictionary<string, int> bounceTok = new Dictionary<string, int>
            { { "x:home", 0 }, { "y:home", 0 } };
        private readonly bool[] prevStep = new bool[6], prevDir = new bool[6], prevEn = new bool[6];
        private readonly StageState st = new StageState();
        private class StageState
        {
            public Dictionary<string, int> truePos = new Dictionary<string, int> { { "x", 0 }, { "y", 0 } };
            public Dictionary<string, bool> en = new Dictionary<string, bool> { { "x", false }, { "y", false } };
            public Dictionary<string, int> dir = new Dictionary<string, int> { { "x", -1 }, { "y", -1 } };
            public int lostCount;
        }
        // bench state
        private int idx, reqN, openN = -1, openI = -1, unanswered;
        private Op openOp;
        private bool stopFired, stopReg, giveup, finishWhenSlips;
        private long finishT;
        private long? stopPrev;
        private int stopCount;
        private readonly List<long> stopDts = new List<long>();
        private int pendingSlips;
        private int opReg, xUm, yUm, ansSt, ansX, ansY, reqIdReg;
    }
}
