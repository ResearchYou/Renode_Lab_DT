// RailLock trusted yard: track circuits, point machines, signals, trains with a length, the
// signaller's desk and the one evidence log rail.log.  The host model trusted/model/yard.py is
// the reference; this model is its Plant and its Sim (the bench), the firmware's Board is the
// pins and the desk registers.  Event driven: one heap of (time, sequence) events and one timer,
// whole microseconds, no fixed step.  Nothing is drawn here: the plan text holds every drawn
// value, also the raw 32-bit words from which the point travel and the train start delays are
// taken in the order the host model draws them.
//
//   machine LoadPlatformDescriptionFromString "plant: Miscellaneous.InterlockingPlant @ sysbus 0x50000000 { TcAW -> gpioPortE@0; ... }"
//   machine LoadPlatformDescriptionFromString "gpioPortD: { 0 -> plant@0; ...; 9 -> plant@9 }"
//   sysbus.plant LogPath "/path/rail.log"
//   sysbus.plant Plan "/path/plan.txt"
//
// Pins in (from the board, port D): 0 P1 drive, 1 P1 direction (0 normal, 1 reverse), 2 P2 drive,
// 3 P2 direction, 4..9 green SW SE M1 L1 M2 L2.  Pins out (to port E): 0..5 track circuits
// AW T1 M L T2 AE (1 free), 6 P1 normal, 7 P1 reverse, 8 P2 normal, 9 P2 reverse.
//
// Registers (32-bit, 0x50000000).  The model writes OP, ROUTE, REQ_ID; the firmware writes the
// others and a write to one of the model's is logged as BADWRITE and ignored.
//   0x00 OP      1 set route, 2 cancel route; 0 when no request is open
//   0x04 ROUTE   1..8
//   0x08 ANS_ST  firmware: 0 accepted, 1 refused, 2 failed (the write answers request ANS_N)
//   0x0C REQ_ID  number of the last request offered
//   0x10 LOCKS   panel, bit s = section s held (AW .. AE)
//   0x14 ANS_N   firmware: the request number that the next ANS_ST answers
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
    public class InterlockingPlant : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        // constants of yard.py
        private static readonly string[] Sections = { "AW", "T1", "M", "L", "T2", "AE" };
        private static readonly string[] Points = { "P1", "P2" };
        private static readonly string[] Signals = { "SW", "SE", "M1", "L1", "M2", "L2" };
        private const long StampUs = 100000, TimeoutUs = 10000000, RunCapUs = 120000000;
        private const long PointMinUs = 1500000, PointMaxUs = 3000000, FailedWaitUs = 8000000;
        private const long PointFaultUs = 6500000;
        private const long FaultLeadUs = 20000;
        private const int GiveUp = 3;

        private class Train
        {
            public int Tid;
            public string Front, Dir;
            public double Pos, Length;
            public long St;
            public bool Moving, Waiting, Committed, Out, StartPending;
            public Dictionary<string, string> Needed = new Dictionary<string, string>();
        }

        private class Step
        {
            public string Kind, Op, Route, Expect, Side, Trigger, PointFault;
            public int RouteNo, TrainNo;
            public long Delay, Fallback;
        }

        private class PlantEvent
        {
            public string Key, Kind, Target;
            public long Delay, Us, Fallback;
        }

        private class Ev
        {
            public long T, Seq;
            public string Kind, Key, A;
            public int N, M;
        }

        public InterlockingPlant(IMachine machine)
        {
            this.machine = machine;
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "yard", 1000,
                Direction.Ascending, false, WorkMode.OneShot, true, true, 1);
            timer.LimitReached += OnTimer;
            cpu = machine.SystemBus.GetCPUs().First();
            syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            haltProp = cpu.GetType().GetProperty("IsHalted");
            ownThread = cpu.GetType().GetProperty("OnPossessedThread",
                BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            if(syncTime == null) throw new InvalidDataException("the processor model has no SyncTime");
        }

        public GPIO TcAW { get; } = new GPIO();
        public GPIO TcT1 { get; } = new GPIO();
        public GPIO TcM { get; } = new GPIO();
        public GPIO TcL { get; } = new GPIO();
        public GPIO TcT2 { get; } = new GPIO();
        public GPIO TcAE { get; } = new GPIO();
        public GPIO P1N { get; } = new GPIO();
        public GPIO P1R { get; } = new GPIO();
        public GPIO P2N { get; } = new GPIO();
        public GPIO P2R { get; } = new GPIO();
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
                    Fatal(e);
                }
                Console.WriteLine("RAIL_PLANT_READY");
                Console.Out.Flush();
            }
        }

        // A reset of the processor or the board changes nothing in the yard.  The board's own
        // port reset may clear its inputs, so they are driven again just after it.
        public void Reset()
        {
            if(log == null || closed) return;
            Schedule(Now() + 1, "redrive");
            Arm();
        }

        public void Finish()
        {
            if(log != null)
            {
                log.Flush();
                log.Close();
                log = null;
            }
            Console.WriteLine(closed ? "RAIL_PLANT_FINISHED" : "RAIL_PLANT_NOT_ENDED");
        }

        // ---- registers -------------------------------------------------------------------------
        public uint ReadDoubleWord(long offset)
        {
            if(log == null) return 0;
            var t = Sync();
            RunDue(t);
            switch(offset)
            {
            case 0x00: Look(t); return (uint)opReg;
            case 0x04: return (uint)routeReg;
            case 0x08: return (uint)ansSt;
            case 0x0C: return (uint)reqIdReg;
            case 0x10: return (uint)lockMask;
            case 0x14: return (uint)ansN;
            default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(log == null || closed) return;
            var t = Sync();
            RunDue(t);
            if(closed) return;
            now = t;
            if(offset == 0x14) ansN = (int)value;
            else if(offset == 0x10) BoardLocks((int)(value & 0x3f));
            else if(offset == 0x08 && value <= 2)
            {
                ansSt = (int)value;
                BoardAnswer(ansN, value == 0 ? "accepted" : value == 1 ? "refused" : "failed");
            }
            else Say("BADWRITE off=" + offset + " val=" + value);
            Arm();
        }

        // ---- pins from the board ---------------------------------------------------------------
        public void OnGPIO(int number, bool value)
        {
            if(log == null || closed || number < 0 || number >= 10 || pin[number] == value) return;
            var t = Sync();
            RunDue(t);
            if(closed) return;
            pin[number] = value;
            now = t;
            if(number < 4)
            {
                var p = Points[number / 2];
                var drive = pin[(number / 2) * 2];
                var dir = pin[(number / 2) * 2 + 1] ? "reverse" : "normal";
                if(number % 2 == 0) BoardDrive(p, drive, dir);
                else if(drive) BoardDrive(p, true, dir);
            }
            else BoardGreen(Signals[number - 4], value ? 1 : 0);
            Arm();
        }

        // ---- the board's writes (Sim.board_*) ---------------------------------------------------
        private void BoardDrive(string p, bool on, string dir)
        {
            if(on)
            {
                if(!(driveOn[p] && driveDir[p] == dir)) { driveOn[p] = true; driveDir[p] = dir; }
                SetPointDrive(p, true, dir);
            }
            else
            {
                if(!driveOn[p]) return;
                driveOn[p] = false;
                SetPointDrive(p, false, null);
            }
        }

        private void BoardGreen(string s, int val)
        {
            if(sig[s] == val) return;
            sig[s] = val;
            Say("SIG sig=" + s + " val=" + val);
            if(val == 1) Record("sigon:" + s);
            SignalChanged(s, val);
        }

        private void BoardAnswer(int n, string st)
        {
            Say("ANS n=" + n + " st=" + st);
            if(st != "failed" && n == openN && reqSeen >= 0) { answered.Add(now - reqSeen); reqSeen = -1; }
            if(openN == n) opReg = 0;
            if(openN != n || openStep < 0) return;
            if(st == "refused")
            {
                unanswered = 0;
                StepDone(now);
            }
            else if(st == "accepted")
            {
                unanswered = 0;
                if(openExpect != "failed") StepDone(now);
            }
            else StepDone(now);
        }

        private void BoardLocks(int mask)
        {
            if(mask == lockMask) return;
            lockMask = mask;
            Say("LOCKS mask=" + mask);
        }

        // ---- the yard ---------------------------------------------------------------------------
        private static string PointSection(string p) { return p == "P1" ? "T1" : "T2"; }

        private int[] DetOf(string p)
        {
            if(now < faultUntil[p]) return new[] { 0, 0 };
            var pos = pointPos[p];
            return new[] { pos == "normal" ? 1 : 0, pos == "reverse" ? 1 : 0 };
        }

        private int TcRaw(string s)
        {
            long[] f;
            if(flicker.TryGetValue(s, out f) && f[0] <= now && now < f[1]) return 1;
            return occ[s] == 0 ? 1 : 0;
        }

        private void PublishInputs()
        {
            var changed = false;
            foreach(var s in Sections)
            {
                var v = TcRaw(s);
                if(v != tc[s])
                {
                    tc[s] = v;
                    Say("TC sec=" + s + " val=" + v);
                    changed = true;
                }
            }
            foreach(var p in Points)
            {
                var d = DetOf(p);
                if(d[0] != det[p][0] || d[1] != det[p][1])
                {
                    det[p] = d;
                    Say("DET p=" + p + " normal=" + d[0] + " reverse=" + d[1]);
                    changed = true;
                }
            }
            if(changed)
            {
                DriveInputs();
                Changed();
            }
        }

        private void DriveInputs()
        {
            var tcs = new[] { TcAW, TcT1, TcM, TcL, TcT2, TcAE };
            for(var i = 0; i < 6; i++) tcs[i].Set(tc[Sections[i]] == 1);
            P1N.Set(det["P1"][0] == 1);
            P1R.Set(det["P1"][1] == 1);
            P2N.Set(det["P2"][0] == 1);
            P2R.Set(det["P2"][1] == 1);
        }

        private void SetPointDrive(string p, bool on, string dir)
        {
            var oldOn = plantDriveOn[p];
            var oldDir = plantDriveDir[p];
            if(on)
            {
                if(oldOn && oldDir == dir) return;
                var sec = PointSection(p);
                plantDriveOn[p] = true;
                plantDriveDir[p] = dir;
                Say("DRIVE p=" + p + " val=1 dir=" + dir);
                if(occ[sec] > 0) Say("NEAR kind=drive_occupied p=" + p + " sec=" + sec);
                if(pointPos[p] != dir && pointPos[p] != "moving") PointStartMove(p, dir);
                else if(pointPos[p] == "moving" && pointTarget[p] != dir)
                {
                    PointStop(p);
                    PointStartMove(p, dir);
                }
            }
            else if(oldOn)
            {
                plantDriveOn[p] = false;
                Say("DRIVE p=" + p + " val=0");
                if(pointPos[p] == "moving") PointStop(p);
            }
        }

        private void PointStartMove(string p, string target)
        {
            if(pointPos[p] == "moving") return;
            pointTarget[p] = target;
            pointPos[p] = "moving";
            Say("POINT p=" + p + " pos=moving target=" + target);
            var sec = PointSection(p);
            if(occ[sec] > 0)
            {
                Derail("points " + p + " moving under a train in " + sec);
                return;
            }
            var dur = RandRange(PointMinUs, PointMaxUs + 1, 10000);
            Schedule(now + dur, "point_arrive", p, a: target);
            PublishInputs();
        }

        private void PointArrive(string p, string target)
        {
            if(pointPos[p] != "moving" || pointTarget[p] != target) return;
            if(!plantDriveOn[p] || plantDriveDir[p] != target) return;
            pointPos[p] = target;
            Say("POINT p=" + p + " pos=" + target);
            CheckPointDerail(p);
            if(accident) return;
            PublishInputs();
        }

        private void PointStop(string p)
        {
            pointPos[p] = "mid";
            pointTarget[p] = null;
            Say("POINT p=" + p + " pos=mid");
            CheckPointDerail(p);
            if(!accident) PublishInputs();
        }

        private void CheckPointDerail(string p)
        {
            var sec = PointSection(p);
            if(occ[sec] == 0) return;
            foreach(var tr in trains)
            {
                if(tr.Out) continue;
                string need;
                tr.Needed.TryGetValue(p, out need);
                if(tr.Front == sec || need != null)
                {
                    if(need != null && pointPos[p] != need)
                    {
                        Derail("points " + p + " not " + need + " with a train in " + sec);
                        return;
                    }
                    if(pointPos[p] == "moving" || pointPos[p] == "mid")
                    {
                        Derail("points " + p + " moving with a train in " + sec);
                        return;
                    }
                }
            }
        }

        private void ForceDet(string p, long us, string kind)
        {
            faultUntil[p] = Math.Max(faultUntil[p], now + us);
            Say(kind + " p=" + p + " val=1");
            PublishInputs();
            Schedule(now + us, "fault_clear", p, a: kind);
        }

        private void ClearFault(string p, string kind)
        {
            if(now >= faultUntil[p])
            {
                Say(kind + " p=" + p + " val=0");
                PublishInputs();
            }
        }

        private void SetFlicker(string s, long us)
        {
            flicker[s] = new[] { now, now + us };
            Say("FLICKER sec=" + s + " val=1");
            PublishInputs();
            Record("flicker:" + s);
            Schedule(now + us, "flicker_clear", s);
        }

        private void ClearFlicker(string s)
        {
            long[] f;
            if(flicker.TryGetValue(s, out f) && now >= f[1])
            {
                flicker.Remove(s);
                Say("FLICKER sec=" + s + " val=0");
                PublishInputs();
            }
        }

        // ---- trains -----------------------------------------------------------------------------
        private Train TrainOf(int tid) { return trains.First(x => x.Tid == tid); }

        private static string PointSignal(Train tr)
        {
            var s = tr.Front;
            if(tr.Dir == "E")
            {
                if(s == "AW") return "SW";
                if(s == "M") return "M2";
                if(s == "L") return "L2";
            }
            else
            {
                if(s == "AE") return "SE";
                if(s == "M") return "M1";
                if(s == "L") return "L1";
            }
            return null;
        }

        private string NextSection(Train tr)
        {
            var s = tr.Front;
            if(tr.Dir == "E")
            {
                if(s == "AW") return "T1";
                if(s == "T1") return pointPos["P1"] == "normal" ? "M" : pointPos["P1"] == "reverse" ? "L" : null;
                if(s == "M" || s == "L") return "T2";
                if(s == "T2") return "AE";
                if(s == "AE") return "OUT";
            }
            else
            {
                if(s == "AE") return "T2";
                if(s == "T2") return pointPos["P2"] == "normal" ? "M" : pointPos["P2"] == "reverse" ? "L" : null;
                if(s == "M" || s == "L") return "T1";
                if(s == "T1") return "AW";
                if(s == "AW") return "OUT";
            }
            return null;
        }

        private void ScheduleMotion(Train tr, long t)
        {
            if(tr.Out || tr.Front == "OUT") return;
            var s = PointSignal(tr);
            var remaining = 1.0 - tr.Pos;
            if(s != null)
            {
                var bp = 1.0 - 1000000.0 / tr.St;
                if(tr.Pos < bp - 1e-9)
                {
                    tr.Committed = false;
                    Schedule(t + (long)((bp - tr.Pos) * tr.St), "train_brake", n: tr.Tid);
                    return;
                }
                if(tr.Pos >= 1.0 - 1e-9) return;
                Schedule(t + (long)(remaining * tr.St), "train_front", n: tr.Tid);
            }
            else
            {
                if(tr.Pos >= 1.0 - 1e-9) return;
                Schedule(t + (long)(remaining * tr.St), "train_front", n: tr.Tid);
            }
        }

        private void OnBrake(int tid)
        {
            var tr = TrainOf(tid);
            if(tr.Out || !tr.Moving || tr.Front == "OUT") return;
            var s = PointSignal(tr);
            if(s == null)
            {
                CrossFront(tr, now);
                return;
            }
            if(sig[s] == 1)
            {
                tr.Committed = true;
                Schedule(now + 1000000, "train_front", n: tid);
            }
            else
            {
                tr.Committed = false;
                Schedule(now + 1000000, "train_stop", n: tid);
            }
        }

        private void OnStop(int tid)
        {
            var tr = TrainOf(tid);
            if(tr.Out || !tr.Moving) return;
            tr.Pos = 1.0;
            tr.Moving = false;
            tr.Waiting = true;
            tr.Committed = false;
            Say("TRAIN id=" + tid + " sec=" + tr.Front + " action=stop pos=1.0");
            Record("stop:" + tid);
            var s = PointSignal(tr);
            if(s != null && sig[s] == 1) ScheduleStart(tr);
        }

        private void OnFront(int tid)
        {
            var tr = TrainOf(tid);
            if(tr.Out || !tr.Moving) return;
            var s = PointSignal(tr);
            if(s != null && !tr.Committed && sig[s] != 1) return;
            CrossFront(tr, now);
        }

        private void SignalChanged(string s, int val)
        {
            if(val != 1) return;
            foreach(var tr in trains)
            {
                if(tr.Out || !tr.Waiting || tr.Moving) continue;
                if(PointSignal(tr) == s) ScheduleStart(tr);
            }
        }

        private void ScheduleStart(Train tr)
        {
            if(tr.StartPending) return;
            var d = RandRange(1000000, 2000001, 100000);
            tr.StartPending = true;
            Schedule(now + d, "train_start", n: tr.Tid);
        }

        private void OnStart(int tid)
        {
            var tr = TrainOf(tid);
            tr.StartPending = false;
            if(tr.Out || !tr.Waiting) return;
            var s = PointSignal(tr);
            if(s != null && sig[s] != 1) return;
            tr.Waiting = false;
            tr.Moving = true;
            tr.Pos = 1.0;
            if(tr.Front == "OUT") return;
            CrossFront(tr, now);
        }

        private void CrossFront(Train tr, long t)
        {
            var prev = tr.Front;
            var nxt = NextSection(tr);
            if(nxt == null)
            {
                Derail("train " + tr.Tid + " in " + prev + " with point moving");
                return;
            }
            if(nxt == "OUT")
            {
                tr.Front = "OUT";
                tr.Pos = 0.0;
                tr.Moving = true;
                Schedule(t + (long)(tr.Length * tr.St), "train_rear", prev, n: tr.Tid);
                return;
            }
            if(nxt == "T1" || nxt == "T2")
            {
                var p = nxt == "T1" ? "P1" : "P2";
                var outer = nxt == "T1" ? "AW" : "AE";
                string need = null;
                if(prev == outer)
                {
                    if(pointPos[p] != "normal" && pointPos[p] != "reverse")
                    {
                        Derail("train " + tr.Tid + " entered " + nxt + " with " + p + " moving");
                        return;
                    }
                    need = pointPos[p];
                }
                else if(prev == "M" || prev == "L")
                {
                    need = prev == "M" ? "normal" : "reverse";
                    if(pointPos[p] != need)
                    {
                        Derail("train " + tr.Tid + " from " + prev + " crossed " + p + " not " + need);
                        return;
                    }
                }
                tr.Needed[p] = need;
            }
            if(occ[nxt] > 0)
            {
                Collide(tr.Tid, nxt);
                return;
            }
            tr.Front = nxt;
            tr.Pos = 0.0;
            tr.Moving = true;
            tr.Committed = false;
            occ[nxt] += 1;
            Say("TRAIN id=" + tr.Tid + " sec=" + nxt + " action=enter from=" + prev + Shape(tr));
            PublishInputs();
            Record("front:" + tr.Tid + ":" + nxt);
            Schedule(t + (long)(tr.Length * tr.St), "train_rear", prev, n: tr.Tid);
            ScheduleMotion(tr, t);
        }

        private static string Shape(Train tr)
        {
            return " len=" + tr.Length.ToString("F2", CultureInfo.InvariantCulture)
                 + " speed=" + (1000000.0 / tr.St).ToString("F4", CultureInfo.InvariantCulture);
        }

        private void OnRear(int tid, string sec)
        {
            var tr = TrainOf(tid);
            if(occ[sec] > 0) occ[sec] -= 1;
            Say("TRAIN id=" + tid + " sec=" + sec + " action=leave");
            PublishInputs();
            Record("leave:" + tid + ":" + sec);
            if(tr.Front == "OUT" && (sec == "AW" || sec == "AE"))
            {
                tr.Out = true;
                tr.Moving = false;
                Say("TRAIN id=" + tid + " sec=" + sec + " action=out");
                Record("out:" + tid);
            }
        }

        private void SpawnTrain(int tid, string side)
        {
            var tr = TrainOf(tid);
            if(!tr.Out) return;
            if(occ[side] > 0)
            {
                Collide(tid, side);
                return;
            }
            tr.Front = side;
            tr.Pos = 1.0;
            tr.Out = false;
            tr.Waiting = true;
            tr.Moving = false;
            tr.Committed = false;
            tr.Needed.Clear();
            occ[side] += 1;
            Say("TRAIN id=" + tid + " sec=" + side + " action=spawn dir=" + tr.Dir + Shape(tr));
            PublishInputs();
            var s = PointSignal(tr);
            if(s != null && sig[s] == 1) ScheduleStart(tr);
        }

        private void Collide(int tid, string sec)
        {
            accident = true;
            Say("ACCIDENT kind=collision train=" + tid + " sec=" + sec);
            FinishBench(now);
        }

        private void Derail(string why)
        {
            accident = true;
            Say("ACCIDENT kind=derail " + why);
            FinishBench(now);
        }

        // ---- the bench: plan steps and plant events ---------------------------------------------
        private void Record(string key)
        {
            eventTimes[key] = now;
            if(stepActive && stepIdx < steps.Count && steps[stepIdx].Trigger == "event:" + key && !stepFireScheduled)
            {
                stepFireScheduled = true;
                Schedule(now + steps[stepIdx].Delay, "step_fire", n: stepIdx);
            }
            for(var i = 0; i < plantEvents.Count; i++)
            {
                if(plantEvents[i].Key == key && !plantFired.Contains(i))
                {
                    plantFired.Add(i);
                    Schedule(now + plantEvents[i].Delay, "plant_event", n: i);
                }
            }
        }

        private void StepDone(long t)
        {
            openN = -1;
            openExpect = null;
            openStep = -1;
            stepActive = false;
            stepIdx += 1;
            if(accident) return;
            ArmNext(t);
        }

        private void ArmNext(long t)
        {
            if(stepIdx >= steps.Count)
            {
                FinishBench(t);
                return;
            }
            var st = steps[stepIdx];
            stepActive = true;
            stepFireScheduled = false;
            if(st.Trigger == "delay")
            {
                stepFireScheduled = true;
                Schedule(t + st.Delay, "step_fire", n: stepIdx);
                return;
            }
            var key = st.Trigger.Substring("event:".Length);
            long at;
            if(eventTimes.TryGetValue(key, out at))
            {
                stepFireScheduled = true;
                Schedule(at + st.Delay, "step_fire", n: stepIdx);
            }
            Schedule(t + st.Fallback, "step_fallback", n: stepIdx);
        }

        private void FireStep(long t, int idx)
        {
            if(!stepActive || stepIdx != idx) return;
            var st = steps[idx];
            if(st.Kind == "wait")
            {
                StepDone(t);
                return;
            }
            if(st.Kind == "spawn")
            {
                SpawnTrain(st.TrainNo, st.Side);
                Record("spawn:" + st.TrainNo);
                StepDone(t);
                return;
            }
            if(openN >= 0) return;
            if(st.PointFault != "-")
            {
                // The detection fails a little before its request: whichever a firmware reads first, it meets the fault.
                if(faultBegunStep != idx)
                {
                    faultBegunStep = idx;
                    faultBegunAt = t;
                    ForceDet(st.PointFault, FaultLeadUs + PointFaultUs, "PFAULT");
                    Schedule(t + FaultLeadUs, "step_fire", n: idx);
                    return;
                }
                if(t < faultBegunAt + FaultLeadUs) return;
            }
            reqN += 1;
            var n = reqN;
            openN = n;
            openExpect = st.Expect;
            openStep = idx;
            reqIdReg = n;
            routeReg = st.RouteNo;
            opReg = st.Op == "set" ? 1 : 2;
            Say("REQ n=" + n + " i=" + idx + " op=" + st.Op + " route=" + st.RouteNo);
            Changed();
            reqAt = t;
            reqSeen = -1;
            if(idx == plantFallbackStep)
            {
                for(var i = 0; i < plantEvents.Count; i++)
                {
                    if(!plantFired.Contains(i))
                        Schedule(t + plantEvents[i].Fallback, "plant_event_fb", n: i);
                }
            }
            Record("req:" + idx);
            Schedule(t + TimeoutUs, "req_timeout", n: n, m: idx);
            if(st.Expect == "failed") Schedule(t + FailedWaitUs, "failed_timeout", n: n, m: idx);
        }

        private void OnReqTimeout(long t, int n)
        {
            if(openN != n) return;
            openN = -1;
            opReg = 0;
            unanswered += 1;
            if(unanswered >= GiveUp)
            {
                Say("GIVEUP");
                FinishBench(t);
                return;
            }
            StepDone(t);
        }

        private void FirePlantEvent(int i)
        {
            var pe = plantEvents[i];
            if(pe.Kind == "flicker") SetFlicker(pe.Target, pe.Us);
            else ForceDet(pe.Target, pe.Us, pe.Kind == "pdrop" ? "PDROP" : "PFAULT");
        }

        private void Apply(Ev e)
        {
            switch(e.Kind)
            {
            case "stamp":
                Stamps(e.T);
                Schedule(e.T + StampUs, "stamp");
                break;
            case "step_fire": FireStep(e.T, e.N); break;
            case "step_fallback":
                if(stepActive && stepIdx == e.N && !(stepFireScheduled && steps[e.N].Trigger != "delay"))
                    FireStep(e.T, e.N);
                break;
            case "train_brake":
                {
                    var tr = TrainOf(e.N);
                    OnBrake(e.N);
                    if(!accident && tr.Front != "OUT")
                    {
                        var s = PointSignal(tr);
                        if(s != null) Record("brake:" + tr.Tid + ":" + s);
                    }
                    break;
                }
            case "train_front": OnFront(e.N); break;
            case "train_stop": OnStop(e.N); break;
            case "train_start": OnStart(e.N); break;
            case "train_rear": OnRear(e.N, e.A); break;
            case "point_arrive": PointArrive(e.Key, e.A); break;
            case "fault_clear": ClearFault(e.Key, e.A); break;
            case "flicker_clear": ClearFlicker(e.Key); break;
            case "req_timeout": OnReqTimeout(e.T, e.N); break;
            case "failed_timeout":
                if(openN == e.N && stepActive) StepDone(e.T);
                break;
            case "plant_event": FirePlantEvent(e.N); break;
            case "plant_event_fb":
                if(!plantFired.Contains(e.N))
                {
                    plantFired.Add(e.N);
                    FirePlantEvent(e.N);
                }
                break;
            case "cap":
                Say("CAP");
                FinishBench(e.T);
                break;
            case "redrive":
                foreach(var g in new[] { TcAW, TcT1, TcM, TcL, TcT2, TcAE, P1N, P1R, P2N, P2R }) g.Set(false);
                DriveInputs();
                break;
            case "end": Close(e.T); break;
            }
        }

        // The bench is over: no more plan or plant events; END follows at the next 100 ms.
        private void FinishBench(long t)
        {
            if(done) return;
            done = true;
            var endT = (t / StampUs + 1) * StampUs;
            events.Clear();
            events.Add(new Ev { T = endT, Seq = seq++, Kind = "end" });
        }

        private void Close(long t)
        {
            Stamps(t);
            log.Write(t.ToString(CultureInfo.InvariantCulture) + " END\n");
            log.Flush();
            closed = true;
            events.Clear();
            timer.Enabled = false;
            Console.WriteLine("RAIL_PLANT_END t=" + t + " requests=" + reqN);
            Console.WriteLine("SCANSTAT looks=" + looks + " interval_us=" + Spread(intervals)
                + " input_to_look_us=" + Spread(reactions) + " req_to_look_us=" + Spread(seen)
                + " look_to_answer_us=" + Spread(answered));
            Console.Out.Flush();
            try { haltProp.SetValue(cpu, true, null); } catch { }
        }

        // ---- measurement: when the firmware looks at the desk (not part of the log) ------------
        private void Changed() { unseen.Add(now); }

        private void Look(long t)
        {
            looks += 1;
            if(lastLook >= 0) intervals.Add(t - lastLook);
            lastLook = t;
            foreach(var c in unseen) reactions.Add(t - c);
            unseen.Clear();
            if(reqAt >= 0) { seen.Add(t - reqAt); reqSeen = t; reqAt = -1; }
        }

        private static string Spread(List<long> v)
        {
            if(v.Count == 0) return "-";
            var s = v.OrderBy(x => x).ToList();
            return s[0] + "/" + s[s.Count / 2] + "/" + s[s.Count - 1];
        }

        // ---- loop, time, log -------------------------------------------------------------------
        private void Schedule(long t, string kind, string key = null, string a = null, int n = 0, int m = 0)
        {
            if(done && kind != "redrive") return;
            if(t < now) t = now;
            events.Add(new Ev { T = t, Seq = seq++, Kind = kind, Key = key, A = a ?? key, N = n, M = m });
        }

        private void RunDue(long t)
        {
            if(running || closed) return;
            running = true;
            try
            {
                while(!closed && events.Count > 0)
                {
                    var e = events[0];
                    for(var i = 1; i < events.Count; i++)
                        if(events[i].T < e.T || (events[i].T == e.T && events[i].Seq < e.Seq)) e = events[i];
                    if(e.T > t) break;
                    events.Remove(e);
                    now = e.T;
                    Apply(e);
                }
            }
            catch(Exception x)
            {
                Fatal(x);
            }
            running = false;
        }

        private void Arm()
        {
            if(closed || events.Count == 0) { timer.Enabled = false; return; }
            var next = events.Min(e => e.T);
            var delay = Math.Max(1, next - Now());
            timer.Enabled = false;
            timer.Limit = (ulong)delay;
            timer.Value = 0;
            timer.Enabled = true;
        }

        private void OnTimer()
        {
            if(closed) { timer.Enabled = false; return; }
            RunDue(Now());
            if(!running) Arm();
        }

        private long Sync()
        {
            // a port reset changes outputs from another thread, where SyncTime is refused
            if(!(bool)haltProp.GetValue(cpu, null) && (ownThread == null || (bool)ownThread.GetValue(cpu, null)))
                syncTime.Invoke(cpu, null);
            return Now();
        }

        private long Now()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private void Stamps(long t)
        {
            while(nextStamp <= t)
            {
                log.Write(nextStamp.ToString(CultureInfo.InvariantCulture) + " STAMP\n");
                nextStamp += StampUs;
            }
        }

        private void Say(string text)
        {
            if(log == null || closed) return;
            Stamps(now);
            log.Write(now.ToString(CultureInfo.InvariantCulture) + " " + text + "\n");
        }

        private static void Fatal(Exception e)
        {
            Console.Error.WriteLine("RAIL PLANT ERROR " + e);
            Console.Error.Flush();
            Environment.Exit(4);
        }

        private long RandRange(long start, long stop, long step)
        {
            var n = (uint)((stop - start + step - 1) / step);
            var k = 0;
            while((n >> k) != 0) k += 1;
            uint r;
            do
            {
                if(wordIdx >= words.Count) throw new InvalidDataException("the plan's draw words are used up");
                r = words[wordIdx++] >> (32 - k);
            }
            while(r >= n);
            return start + step * r;
        }

        // ---- plan -------------------------------------------------------------------------------
        private static long Num(string s) { return long.Parse(s, CultureInfo.InvariantCulture); }

        private void LoadPlan(string path)
        {
            var lines = File.ReadAllLines(path);
            if(lines.Length < 10 || lines[0] != "RLPLAN 1" || lines[lines.Length - 1] != "END")
                throw new InvalidDataException("not a complete RLPLAN 1 plan");
            foreach(var line in lines.Skip(1).Take(lines.Length - 2))
            {
                var w = line.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                switch(w[0])
                {
                case "level": level = (int)Num(w[1]); break;
                case "seed": seed = Num(w[1]); break;
                case "variant": break;
                case "fault_step": break;
                case "plant_fallback_step": plantFallbackStep = (int)Num(w[1]); break;
                case "init": pointPos[w[1]] = w[2]; break;
                case "train":
                    trains.Add(new Train { Tid = (int)Num(w[1]), Front = w[2], Dir = w[3],
                        Length = Num(w[5]) / 1000.0, St = Num(w[6]) });
                    break;
                case "step":
                    steps.Add(new Step { Kind = w[1], Op = w[2], RouteNo = (int)Num(w[3]), Expect = w[4],
                        TrainNo = (int)Num(w[5]), Side = w[6], Trigger = w[7], Delay = Num(w[8]),
                        Fallback = Num(w[9]), PointFault = w[10] });
                    break;
                case "plant":
                    plantEvents.Add(new PlantEvent { Key = w[1], Delay = Num(w[2]), Kind = w[3], Target = w[4],
                        Us = Num(w[5]), Fallback = Num(w[6]) });
                    break;
                case "words":
                    foreach(var x in w.Skip(1))
                        words.Add(uint.Parse(x, NumberStyles.HexNumber, CultureInfo.InvariantCulture));
                    break;
                default: throw new InvalidDataException("unknown plan line: " + line);
                }
            }
            if(steps.Count == 0 || trains.Count == 0 || words.Count == 0 || pointPos.Count != 2)
                throw new InvalidDataException("the plan lacks steps, trains, points or draw words");
        }

        private void StartRun()
        {
            now = 0;
            Say("MODEL raillock 1 level=" + level + " seed=" + seed);
            foreach(var s in Sections) occ[s] = 0;
            foreach(var tr in trains)
            {
                tr.Pos = tr.Front != "OUT" ? 1.0 : 0.0;
                tr.Waiting = tr.Front != "OUT";
                tr.Out = tr.Front == "OUT";
                if(tr.Front != "OUT")
                {
                    occ[tr.Front] += 1;
                    Say("TRAIN id=" + tr.Tid + " sec=" + tr.Front + " action=spawn dir=" + tr.Dir + Shape(tr));
                }
            }
            foreach(var p in Points)
            {
                pointTarget[p] = pointPos[p];
                det[p] = DetOf(p);
            }
            foreach(var s in Sections) tc[s] = occ[s] == 0 ? 1 : 0;
            foreach(var s in Signals) sig[s] = 0;
            Say("TC " + string.Join(" ", Sections.Select(s => s + "=" + tc[s])));
            Say("DET " + string.Join(" ", Points.Select(p => p + "_n=" + det[p][0] + " " + p + "_r=" + det[p][1])));
            Say("SIG " + string.Join(" ", Signals.Select(s => s + "=" + sig[s])));
            DriveInputs();
            Say("LOCKS mask=0");
            Schedule(StampUs, "stamp");
            Schedule(RunCapUs + 1, "cap");
            ArmNext(0);
            Arm();
        }

        private readonly IMachine machine;
        private readonly LimitTimer timer;
        private readonly ICPU cpu;
        private readonly MethodInfo syncTime;
        private readonly PropertyInfo haltProp, ownThread;
        private StreamWriter log;
        private string planPath;
        private bool running, done, closed, accident, stepActive, stepFireScheduled;
        private long now, seq, nextStamp = StampUs, seed, lastLook = -1, looks;
        private int level, plantFallbackStep = -1, wordIdx, stepIdx, reqN, openN = -1, openStep = -1;
        private int unanswered, opReg, routeReg, reqIdReg, ansSt, ansN, lockMask;
        private string openExpect;
        private long reqAt = -1, reqSeen = -1;
        private int faultBegunStep = -1;
        private long faultBegunAt;
        private readonly List<long> seen = new List<long>(), answered = new List<long>();
        private readonly bool[] pin = new bool[10];
        private readonly List<Ev> events = new List<Ev>();
        private readonly List<Train> trains = new List<Train>();
        private readonly List<Step> steps = new List<Step>();
        private readonly List<PlantEvent> plantEvents = new List<PlantEvent>();
        private readonly List<uint> words = new List<uint>();
        private readonly List<long> unseen = new List<long>(), intervals = new List<long>(), reactions = new List<long>();
        private readonly HashSet<int> plantFired = new HashSet<int>();
        private readonly Dictionary<string, long> eventTimes = new Dictionary<string, long>();
        private readonly Dictionary<string, long[]> flicker = new Dictionary<string, long[]>();
        private readonly Dictionary<string, int> occ = new Dictionary<string, int>();
        private readonly Dictionary<string, int> tc = new Dictionary<string, int>();
        private readonly Dictionary<string, int> sig = new Dictionary<string, int>();
        private readonly Dictionary<string, int[]> det = new Dictionary<string, int[]>();
        private readonly Dictionary<string, string> pointPos = new Dictionary<string, string>();
        private readonly Dictionary<string, string> pointTarget = new Dictionary<string, string>();
        private readonly Dictionary<string, long> faultUntil = new Dictionary<string, long> { { "P1", 0 }, { "P2", 0 } };
        private readonly Dictionary<string, bool> driveOn = new Dictionary<string, bool> { { "P1", false }, { "P2", false } };
        private readonly Dictionary<string, string> driveDir = new Dictionary<string, string> { { "P1", null }, { "P2", null } };
        private readonly Dictionary<string, bool> plantDriveOn = new Dictionary<string, bool> { { "P1", false }, { "P2", false } };
        private readonly Dictionary<string, string> plantDriveDir = new Dictionary<string, string> { { "P1", null }, { "P2", null } };
    }
}
