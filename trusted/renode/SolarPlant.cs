// SolarPlant: HelioCharge's trusted plant in C#, the twin of plant.c (same constants, same
// 20 us grid, same solver, same rules for when it solves again).  No 1 ms callback: it catches
// up when the firmware looks (ADC1 CR2 SWSTART, a TIM4 duty write, the enable pin) and on one
// timer every 100 ms, writing the 10 ms BIN lines while catching up.  Every hook takes the
// executed time through the CPU's SyncTime before it reads the clock.
//
//   machine LoadPlatformDescriptionFromString "plant: Miscellaneous.SolarPlant @ sysbus 0x50000000"
//   machine LoadPlatformDescriptionFromString "gpioPortE: { 0 -> plant@0 }"
//   sysbus.plant LogPath "/path/solar.log"
//   sysbus.plant Plan "/path/plan.txt"
//
// Registers 0x50000000: 0x00 STATUS (firmware writes, not judged; other writes BADWRITE).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.CPU;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class SolarPlant : IDoubleWordPeripheral, IKnownSize, IGPIOReceiver
    {
        private const int NCELL = 18;
        private const double VT_STR = NCELL * 1.3 * 0.0257;
        private const double IPH_SUN = 1.5, V_OC_SUN = 10.8, V_BYPASS = 0.5;
        private const double C_IN = 1000e-6, L_BUCK = 100e-6, R_L = 0.05;
        private const double C_OUT = 470e-6, TAU_OPEN = 0.005, R_BLEED = 1000.0;
        private const double V_SHORTED = 0.0, DT = 20e-6;
        private const int STEPS_MS = 50, RUN_MS = 30000, BIN_MS = 10;
        private const int NBINS = RUN_MS / BIN_MS, STEPS_TOTAL = RUN_MS * STEPS_MS;
        private const double VP_RANGE = 60.0, IP_RANGE = 2.0, VB_RANGE = 20.0;
        private const double G_MIN = 0.15;
        // What the firmware can make this model write is bounded: after OUT_MAX changes of the
        // pins and BAD_MAX bad writes it counts on and writes the count once at the end.
        // The flown accepted designs write at most 25 OUT lines a run.
        private const long OUT_MAX = 100000, BAD_MAX = 100;
        private const int NG = 171;
        private const int DUTY_MAX = 950;
        private const int FAULT_NONE = 0, FAULT_SHORT = 1, FAULT_BATOFF = 2;

        private class PPanel
        {
            public int nstr;
            public double kt, rc;
        }

        private class PRun
        {
            public string panel;
            public int nstr;
            public double kt, rc, v0, kv, rbat;
            public ulong noiseSeed;
            public int fault;
            public double fT0, fT1;
            public readonly List<double> skyT = new List<double>();
            public readonly List<double> skyG = new List<double>();
            public readonly List<double> shT0 = new List<double>();
            public readonly List<double> shT1 = new List<double>();
            public readonly List<double> shF = new List<double>();
        }

        public SolarPlant(IMachine machine)
        {
            this.machine = machine;
            cpu = machine.SystemBus.GetCPUs().First();
            syncTime = cpu.GetType().GetMethod("SyncTime", Type.EmptyTypes);
            haltProp = cpu.GetType().GetProperty("IsHalted");
            ownThread = cpu.GetType().GetProperty("OnPossessedThread",
                BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            if(syncTime == null) throw new InvalidDataException("the processor model has no SyncTime");
            timer = new LimitTimer(machine.ClockSource, 1000000, this, "plant", 100000,
                Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
            timer.LimitReached += OnTimer;
        }

        public long Size { get { return 0x100; } }

        private string logPath;
        public string LogPath
        {
            get { return logPath; }
            set { logPath = value; }
        }

        public string Plan
        {
            get { return planPath; }
            set
            {
                planPath = value;
                try
                {
                    LoadPlan(value);
                    log = new StreamWriter(logPath, false, new UTF8Encoding(false));
                    StartRun();
                }
                catch(Exception e)
                {
                    Fatal(e);
                }
                Console.WriteLine("SOLAR_PLANT_READY");
                Console.Out.Flush();
            }
        }

        // ---- registers -------------------------------------------------------------------------
        public uint ReadDoubleWord(long offset)
        {
            if(log == null || closed) return 0;
            long t = SyncNow();
            CatchUp(t);
            if(offset == 0x00) return statusReg;
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(log == null || closed) return;
            long t = SyncNow();
            CatchUp(t);
            if(closed) return;
            nowUs = t;
            if(offset == 0x00) statusReg = value;
            else if(badLines++ < BAD_MAX) Log(t, "BADWRITE off=" + offset + " val=" + value);
        }

        // ---- pins from the board: 0 = enable, high = on ----------------------------------------
        public void OnGPIO(int number, bool value)
        {
            if(log == null || closed || number != 0) return;
            long t = SyncNow();
            CatchUp(t);
            if(closed) return;
            nowUs = t;
            SetInputs(effDuty, value, t);
        }

        // A reset of the processor keeps the plant's whole state; its inputs go to 0 with the pins.
        public void Reset()
        {
            if(log == null || closed) return;
            long t = NowUs();
            CatchUp(t);
            if(closed) return;
            nowUs = t;
            // TIM4 is reset with the machine: its shadow registers start again from 0
            arr = 0; ccr1 = 0; ccer = 0; cr1 = 0;
            SetInputs(0, false, t);
        }

        public void Finish()
        {
            if(log != null)
            {
                FlushPending();
                if(!closed) WriteDropped();
                log.Flush();
                log.Close();
                log = null;
            }
            Console.WriteLine(closed ? "SOLAR_PLANT_FINISHED" : "SOLAR_PLANT_NOT_ENDED");
            Console.Out.Flush();
        }

        // ---- hooks -----------------------------------------------------------------------------
        // A firmware may write a register in 32, 16 or 8 bits: each width has its own hook on the bus.
        private void Hook(IBusPeripheral bus, string prefix)
        {
            HookWidth(bus, typeof(uint), prefix + "32");
            HookWidth(bus, typeof(ushort), prefix + "16");
            HookWidth(bus, typeof(byte), prefix + "8");
        }

        private void HookWidth(IBusPeripheral bus, Type width, string method)
        {
            var mi = machine.SystemBus.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .First(m => m.Name == "SetHookBeforePeripheralWrite" && m.IsGenericMethodDefinition)
                .MakeGenericMethod(width);
            var del = Delegate.CreateDelegate(mi.GetParameters()[1].ParameterType, this,
                typeof(SolarPlant).GetMethod(method, BindingFlags.NonPublic | BindingFlags.Instance));
            mi.Invoke(machine.SystemBus, new object[] { bus, del, null });
        }

        private void HookTimer()
        {
            IPeripheral peripheral = null;
            foreach(var n in machine.GetAllNames())
                if(n == "timer4" || n == "sysbus.timer4") machine.TryGetByName<IPeripheral>(n, out peripheral);
            if(peripheral == null) { Log(0, "NOPERIPH timer4"); return; }
            var bus = peripheral as IBusPeripheral;
            if(bus == null) { Log(0, "NOBUS timer4"); return; }
            Hook(bus, "OnTimerWrite");
        }

        private void HookAdc()
        {
            IPeripheral peripheral = null;
            machine.TryGetByName<IPeripheral>("sysbus.adc1", out peripheral);
            if(peripheral == null) { Log(0, "NOADC"); return; }
            var bus = peripheral as IBusPeripheral;
            if(bus == null) return;
            Hook(bus, "OnAdcWrite");
            var feedMi = peripheral.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .FirstOrDefault(m => m.Name == "FeedSample");
            if(feedMi != null)
                feedDel = (Action<uint, uint, int>)Delegate.CreateDelegate(
                    typeof(Action<uint, uint, int>), peripheral, feedMi);
            Log(0, "adc=" + peripheral.GetType().FullName + " feed=" + (feedDel != null));
        }

        private void Feed(int value, int channel)
        {
            if(feedDel == null) return;
            try { feedDel((uint)value, (uint)channel, 1); }
            catch(Exception e) { if(errCount++ < 3) Log(NowUs(), "FEEDERR " + e.Message); }
        }

        private uint OnAdcWrite32(uint value, long offset)
        {
            AdcWrite(value, offset);
            return value;
        }

        private ushort OnAdcWrite16(ushort value, long offset)
        {
            AdcWrite((uint)value << (int)(8 * (offset & 3)), offset & ~3L);
            return value;
        }

        private byte OnAdcWrite8(byte value, long offset)
        {
            AdcWrite((uint)value << (int)(8 * (offset & 3)), offset & ~3L);
            return value;
        }

        private void AdcWrite(uint value, long offset)
        {
            if(log == null || closed || offset != 0x08 || (value & 0x40000000u) == 0) return;
            long t = SyncNow();
            CatchUp(t);
            if(closed) return;
            nowUs = t;
            double vbt = BatoffAt(t) ? vout : v0 + kv * q + rbat * il;
            int rv = Quant(vp, VP_RANGE);
            int ri = Quant(ip, IP_RANGE);
            int rb = Quant(vbt, VB_RANGE);
            Feed(rv, 1);
            Feed(ri, 2);
            Feed(rb, 3);
        }

        private uint OnTimerWrite32(uint value, long offset)
        {
            TimerWrite(value, 0xffffffffu, offset);
            return value;
        }

        private ushort OnTimerWrite16(ushort value, long offset)
        {
            int shift = (int)(8 * (offset & 3));
            TimerWrite((uint)value << shift, 0xffffu << shift, offset & ~3L);
            return value;
        }

        private byte OnTimerWrite8(byte value, long offset)
        {
            int shift = (int)(8 * (offset & 3));
            TimerWrite((uint)value << shift, 0xffu << shift, offset & ~3L);
            return value;
        }

        // CR1 (0x00), CCER (0x20), ARR (0x2C), CCR1 (0x34); mask = the bits this access writes.
        private void TimerWrite(uint value, uint mask, long offset)
        {
            if(log == null || closed) return;
            if(offset != 0x00 && offset != 0x20 && offset != 0x2C && offset != 0x34) return;
            long t = SyncNow();
            CatchUp(t);
            if(closed) return;
            nowUs = t;
            if(offset == 0x00) cr1 = (cr1 & ~mask) | value;
            else if(offset == 0x20) ccer = (ccer & ~mask) | value;
            else if(offset == 0x2C) arr = (arr & ~mask) | value;
            else ccr1 = (ccr1 & ~mask) | value;
            // the pin carries the duty only while the counter runs (CEN) and channel 1 is on (CC1E)
            long nd = 0;
            if((cr1 & 1) != 0 && (ccer & 1) != 0 && arr > 0)
                nd = (long)ccr1 * 1000L / ((long)arr + 1);
            if(nd > DUTY_MAX) nd = DUTY_MAX;
            // CR1 is hooked for its CEN bit only: a write that leaves the duty as it was is no event
            if((offset != 0x00 && arr > 0) || nd != effDuty) SetInputs((int)nd, effEnable, t);
        }

        private void OnTimer()
        {
            if(log == null || closed) return;
            long t = NowUs();
            CatchUp(t);
        }

        // ---- inputs and the OUT lines (time in microseconds) ------------------------------------
        private void SetInputs(int duty, bool enable, long t)
        {
            if(duty < 0) duty = 0;
            if(duty > DUTY_MAX) duty = DUTY_MAX;
            effDuty = duty;
            effEnable = enable;
            int en = enable ? 1 : 0, dz = duty == 0 ? 1 : 0;
            if(pendingTime != t)
            {
                FlushPending();
                pendingTime = t;
            }
            pendingEn = en;
            pendingDz = dz;
        }

        private void FlushPending()
        {
            if(pendingTime < 0) return;
            if(pendingEn != lastOutEn || pendingDz != lastOutDz)
            {
                if(log != null && !closed && outLines++ < OUT_MAX)
                    LogRaw("OUT " + pendingTime.ToString(CultureInfo.InvariantCulture) + " "
                        + pendingEn + " " + pendingDz);
                lastOutEn = pendingEn;
                lastOutDz = pendingDz;
            }
            pendingTime = -1;
        }

        // ---- plant math, same as plant.c -------------------------------------------------------
        private double I0, I0Margin;

        private void InitConstants()
        {
            if(I0 > 0) return;
            I0 = IPH_SUN / (Math.Exp(V_OC_SUN / VT_STR) - 1.0);
            I0Margin = I0 * (1.0 - Math.Exp(-V_BYPASS / VT_STR));
        }

        private double StrVolt(double I, double iph)
        {
            double d = iph - I;
            if(d <= -I0Margin) return -V_BYPASS;
            double arg = 1.0 + d / I0;
            if(arg < 1e-12) arg = 1e-12;
            return VT_STR * Math.Log(arg);
        }

        private double PanelV(double I, double g, double f, PPanel a)
        {
            double iph = g * IPH_SUN, v = 0.0;
            for(int j = 0; j < a.nstr; j++) v += StrVolt(I, iph * (j == a.nstr - 1 ? f : 1.0));
            return a.kt * v - a.rc * I;
        }

        private double DvDi(double I, double g, double f, PPanel a)
        {
            double iph = g * IPH_SUN, s = 0.0;
            for(int j = 0; j < a.nstr; j++)
            {
                double d = iph * (j == a.nstr - 1 ? f : 1.0) - I;
                if(d > -I0Margin) s += -VT_STR / (d + I0);
            }
            return a.kt * s - a.rc;
        }

        private double SolveCurrent(double vpTarget, double g, double f, PPanel a, double warm)
        {
            double lo = -50.0, hi = g * IPH_SUN + 1e-7, I = warm;
            if(!(I > lo && I < hi)) I = 0.5 * hi;
            for(int it = 0; it < 60; it++)
            {
                double V = PanelV(I, g, f, a);
                if(Math.Abs(V - vpTarget) < 1e-7) return I;
                if(V > vpTarget) lo = I; else hi = I;
                double s = DvDi(I, g, f, a), nxt;
                if(s < -1e-12)
                {
                    nxt = I - (V - vpTarget) / s;
                    if(!(nxt > lo && nxt < hi) || !IsFinite(nxt)) nxt = 0.5 * (lo + hi);
                }
                else nxt = 0.5 * (lo + hi);
                if(it >= 1 && Math.Abs(V - vpTarget) > 1e-3 && Math.Abs(nxt - I) < 0.05 * (hi - lo))
                    nxt = 0.5 * (lo + hi);
                if(Math.Abs(nxt - I) < 1e-12) return nxt;
                I = nxt;
            }
            return I;
        }

        private static bool IsFinite(double x)
        {
            return !double.IsNaN(x) && !double.IsInfinity(x);
        }

        private double Mpp(double g, double f, PPanel pn)
        {
            double imax = g * IPH_SUN;
            int N = 192, bestK = 1;
            double bestP = 0.0;
            for(int k = 1; k < N; k++)
            {
                double I = imax * k / N, V = PanelV(I, g, f, pn), P = I * V;
                if(P > bestP) { bestP = P; bestK = k; }
            }
            double a = imax * (bestK - 1) / N, b = imax * (bestK + 1) / N;
            const double phi = 0.6180339887498949;
            double c = b - phi * (b - a), d = a + phi * (b - a);
            double fc = c * PanelV(c, g, f, pn), fd = d * PanelV(d, g, f, pn);
            for(int it = 0; it < 40; it++)
            {
                if(fc < fd) { a = c; c = d; fc = fd; d = a + phi * (b - a); fd = d * PanelV(d, g, f, pn); }
                else { b = d; d = c; fd = fc; c = b - phi * (b - a); fc = c * PanelV(c, g, f, pn); }
            }
            double p = 0.5 * (fc + fd);
            return p > bestP ? p : bestP;
        }

        private double[] MakeTable(double f)
        {
            var t = new double[NG];
            var pn = new PPanel { nstr = nstr, kt = kt, rc = rc };
            for(int i = 0; i < NG; i++)
                t[i] = Mpp(G_MIN + (1.0 - G_MIN) * i / (NG - 1), f, pn);
            return t;
        }

        private double Interp(double[] t, double g)
        {
            double x = (g - G_MIN) / (1.0 - G_MIN) * (NG - 1);
            if(x <= 0) return t[0];
            if(x >= NG - 1) return t[NG - 1];
            int i = (int)x;
            return t[i] + (t[i + 1] - t[i]) * (x - i);
        }

        private double SkyG(double t, ref int hint)
        {
            int i = hint;
            while(i + 1 < skyT.Count && t >= skyT[i + 1]) i++;
            hint = i;
            double g;
            if(i + 1 < skyT.Count && skyT[i + 1] > skyT[i])
                g = skyG[i] + (skyG[i + 1] - skyG[i]) * (t - skyT[i]) / (skyT[i + 1] - skyT[i]);
            else g = skyG[i];
            return g < G_MIN ? G_MIN : (g > 1.0 ? 1.0 : g);
        }

        private double Shade(double t)
        {
            for(int j = 0; j < shT0.Count; j++)
                if(t >= shT0[j] && t < shT1[j]) return shF[j];
            return 1.0;
        }

        private void ComputeIdeal()
        {
            var tabs = new List<double[]>();
            var tab1 = MakeTable(1.0);
            var byF = new Dictionary<double, double[]>();
            byF[1.0] = tab1;
            for(int j = 0; j < shF.Count; j++)
                if(!byF.ContainsKey(shF[j])) byF[shF[j]] = MakeTable(shF[j]);
            double qq = 0.0;
            int hint = 0;
            for(int b = 0; b < NBINS; b++)
            {
                double t = (b + 0.5) * BIN_MS * 0.001;
                double g = SkyG(t, ref hint);
                double[] tb = tab1;
                for(int j = 0; j < shT0.Count; j++)
                    if(t >= shT0[j] && t < shT1[j]) { tb = byF[shF[j]]; break; }
                double pm = Interp(tb, g);
                double vv0 = v0 + kv * qq;
                double r = rbat;
                double imax = (-vv0 + Math.Sqrt(vv0 * vv0 + 4 * r * pm)) / (2 * r);
                double lift = vv0 + r * imax;
                soft[b] = (byte)(lift > 14.2 ? 1 : 0);
                hard[b] = (byte)(lift > 14.5 ? 1 : 0);
                double icv = (14.4 - vv0) / r;
                double ii = imax < icv ? imax : (icv > 0 ? icv : 0);
                qq += ii * BIN_MS * 0.001;
            }
        }

        private void BuildTables()
        {
            tab1 = MakeTable(1.0);
            tabByF = new Dictionary<double, double[]>();
            tabByF[1.0] = tab1;
            for(int j = 0; j < shF.Count; j++)
                if(!tabByF.ContainsKey(shF[j])) tabByF[shF[j]] = MakeTable(shF[j]);
        }

        // ---- noise: plant.c's splitmix64 and Box-Muller ----------------------------------------
        private ulong rngState;
        private bool rngHave;
        private double rngSpare;

        private ulong RngU64()
        {
            unchecked
            {
                ulong z = (rngState += 0x9e3779b97f4a7c15UL);
                z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
                z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
                return z ^ (z >> 31);
            }
        }

        private double NextU()
        {
            return (double)(RngU64() >> 11) * (1.0 / 9007199254740992.0);
        }

        private double Gauss()
        {
            if(rngHave) { rngHave = false; return rngSpare; }
            double u1 = NextU();
            if(u1 < 1e-15) u1 = 1e-15;
            double u2 = NextU();
            double mag = Math.Sqrt(-2.0 * Math.Log(u1));
            double a = 6.28318530717958647692 * u2;
            rngSpare = mag * Math.Sin(a);
            rngHave = true;
            return mag * Math.Cos(a);
        }

        private int Quant(double val, double range)
        {
            double c = val * (4095.0 / range) + 2.0 * Gauss() + 0.5;
            int ci = (int)Math.Floor(c);
            if(ci < 0) ci = 0;
            if(ci > 4095) ci = 4095;
            return ci;
        }

        // ---- the grid and the log --------------------------------------------------------------
        private void Step()
        {
            long kMs = stepIndex / STEPS_MS;
            double tm = (kMs + 0.5) * 0.001;
            bool shorted = fault == FAULT_SHORT && tm >= fT0 && tm < fT1;
            bool batoff = fault == FAULT_BATOFF && tm >= fT0 && tm < fT1;
            double t = stepIndex * DT;
            double g = SkyG(t, ref ghint);
            double f = Shade(t);
            if(!effEnable) il = 0.0;
            if(shorted)
            {
                vp = V_SHORTED;
                ip = g * IPH_SUN * (f < 1.0 ? f : 1.0);
                vRef = -1.0;
            }
            else if((stepIndex % 50) == 0 || Math.Abs(vp - vRef) > 0.7 ||
                    Math.Abs(g - gRef) > 0.0005 || f != fRef)
            {
                ip = SolveCurrent(vp, g, f, pn, ip);
                vRef = vp; gRef = g; fRef = f;
                double ds = DvDi(ip, g, f, pn);
                GRef = (ds < -1e-12) ? 1.0 / ds : 0.0;
            }
            double dd = effDuty * 0.001;
            double pOld = vp * ip;
            double vbNow = batoff ? vout : v0 + kv * q + rbat * il;
            if(effEnable)
            {
                double di = (dd * vp - (v0 + kv * q) - (rbat + R_L) * il) / L_BUCK;
                if(batoff) il = 0.0;
                else il += DT * di;
                if(il < 0.0) il = 0.0;
            }
            double vpNew = shorted ? V_SHORTED : vp + DT * (ip - (effEnable ? dd : 0.0) * il) / C_IN;
            if(vpNew < 0.0) vpNew = 0.0;
            if(vpNew > VP_RANGE) vpNew = VP_RANGE;
            double ipNew = shorted ? ip : ip + GRef * (vpNew - vp);
            eMs += 0.5 * (pOld + vpNew * ipNew) * DT;
            if(batoff)
            {
                if(effEnable && dd > 0 && vp > vout) vout += DT * (vp - vout) / TAU_OPEN;
                else vout -= DT * vout / (R_BLEED * C_OUT);
            }
            else
            {
                q += il * DT;
                vout = v0 + kv * q + rbat * il;
            }
            vb[stepIndex / (BIN_MS * STEPS_MS)] += (float)(vbNow / (BIN_MS * STEPS_MS));
            vp = vpNew;
            ip = ipNew;
            stepIndex++;
            if((stepIndex % STEPS_MS) == 0)
            {
                int k = (int)(stepIndex / STEPS_MS) - 1;
                int b = k / BIN_MS;
                ePanel[b] += (float)eMs;
                eMs = 0.0;
                if((k % BIN_MS) == BIN_MS - 1)
                {
                    WriteBin(b);
                    if((b + 1) % 10 == 0) LogRaw("STAMP " + (b + 1) * BIN_MS);
                    if(b == NBINS - 1) EndRun();
                }
            }
        }

        private void CatchUp(long tUs)
        {
            if(log == null || closed) return;
            if(pendingTime >= 0 && tUs > pendingTime) FlushPending();
            long target = tUs / 20;
            if(target > STEPS_TOTAL) target = STEPS_TOTAL;
            while(stepIndex < target && !closed)
            {
                if((stepIndex % STEPS_MS) == 0)
                {
                    long k = stepIndex / STEPS_MS;
                    int b = (int)(k / BIN_MS);
                    double tm = (k + 0.5) * 0.001;
                    double gm = SkyG(tm, ref eHint);
                    double[] tb = tab1;
                    for(int j = 0; j < shT0.Count; j++)
                        if(tm >= shT0[j] && tm < shT1[j]) { tb = tabByF[shF[j]]; break; }
                    double pm = Interp(tb, gm);
                    eMpp[b] += (float)(pm * 0.001);
                }
                Step();
            }
        }

        private void WriteBin(int b)
        {
            var sb = new StringBuilder(96);
            sb.Append("BIN ").Append(b * BIN_MS).Append(' ');
            sb.Append(ePanel[b].ToString("G9", CultureInfo.InvariantCulture)).Append(' ');
            sb.Append(eMpp[b].ToString("G9", CultureInfo.InvariantCulture)).Append(' ');
            sb.Append(vb[b].ToString("G9", CultureInfo.InvariantCulture)).Append(' ');
            sb.Append(soft[b]).Append(' ').Append(hard[b]);
            LogRaw(sb.ToString());
        }

        private void EndRun()
        {
            FlushPending();
            WriteDropped();
            LogRaw("END " + RUN_MS);
            log.Flush();
            closed = true;
            timer.Enabled = false;
            Console.WriteLine("SOLAR_PLANT_END t=" + NowUs() + " steps=" + stepIndex);
            Console.Out.Flush();
            try { haltProp.SetValue(cpu, true, null); } catch { }
        }

        private void WriteDropped()
        {
            if(outLines > OUT_MAX) LogRaw("OUTDROPPED " + (outLines - OUT_MAX));
            if(badLines > BAD_MAX) LogRaw("BADDROPPED " + (badLines - BAD_MAX));
        }

        private bool BatoffAt(long tUs)
        {
            double t = tUs * 1e-6;
            return fault == FAULT_BATOFF && t >= fT0 && t < fT1;
        }

        // ---- time, sync, log --------------------------------------------------------------------
        private long NowUs()
        {
            return (long)Math.Floor(machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds);
        }

        private long SyncNow()
        {
            if(!(bool)haltProp.GetValue(cpu, null) && (ownThread == null || (bool)ownThread.GetValue(cpu, null)))
                syncTime.Invoke(cpu, null);
            return NowUs();
        }

        private void Log(long t, string text)
        {
            if(log == null || closed) return;
            LogRaw(t.ToString(CultureInfo.InvariantCulture) + " " + text);
        }

        private void LogRaw(string s)
        {
            if(log == null) return;
            log.Write(s + "\n");
        }

        private static void Fatal(Exception e)
        {
            Console.Error.WriteLine("SOLAR PLANT ERROR " + e);
            Console.Error.Flush();
            Environment.Exit(4);
        }

        // ---- plan --------------------------------------------------------------------------------
        private static double D(string s)
        {
            return double.Parse(s, CultureInfo.InvariantCulture);
        }

        private void LoadPlan(string path)
        {
            var lines = File.ReadAllLines(path);
            if(lines.Length < 6 || lines[0] != "HCPLAN 1" || lines[lines.Length - 1] != "END")
                throw new InvalidDataException("not a complete HCPLAN 1 plan");
            var runs = new List<PRun>();
            PRun cur = null;
            string selPanel = null;
            foreach(var line in lines.Skip(1).Take(lines.Length - 2))
            {
                var w = line.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                if(w.Length == 0) continue;
                switch(w[0])
                {
                case "level": level = int.Parse(w[1], CultureInfo.InvariantCulture); break;
                case "seed":
                case "base":
                case "runs":
                case "edges":
                case "shadows":
                case "edge": break;
                case "panel": selPanel = w[1]; break;
                case "run":
                    cur = new PRun();
                    cur.panel = w[1];
                    cur.nstr = int.Parse(w[2], CultureInfo.InvariantCulture);
                    cur.v0 = D(w[3]); cur.kv = D(w[4]); cur.rbat = D(w[5]);
                    cur.kt = D(w[6]); cur.rc = D(w[7]);
                    cur.noiseSeed = ulong.Parse(w[8], CultureInfo.InvariantCulture);
                    cur.fT0 = D(w[10]); cur.fT1 = D(w[11]);
                    cur.fault = int.Parse(w[12], CultureInfo.InvariantCulture);
                    runs.Add(cur);
                    break;
                case "sky":
                    cur.skyT.Add(D(w[1])); cur.skyG.Add(D(w[2]));
                    break;
                case "shadow":
                    cur.shT0.Add(D(w[1])); cur.shT1.Add(D(w[2])); cur.shF.Add(D(w[3]));
                    break;
                default:
                    throw new InvalidDataException("unknown plan line: " + line);
                }
            }
            PRun sel = null;
            if(selPanel != null) sel = runs.FirstOrDefault(r => r.panel == selPanel);
            if(sel == null) sel = runs.FirstOrDefault();
            if(sel == null || sel.skyT.Count < 2) throw new InvalidDataException("the plan lacks the run or its sky");
            panel = sel.panel; nstr = sel.nstr; kt = sel.kt; rc = sel.rc;
            v0 = sel.v0; kv = sel.kv; rbat = sel.rbat; noiseSeed = sel.noiseSeed;
            fault = sel.fault; fT0 = sel.fT0; fT1 = sel.fT1;
            skyT = sel.skyT; skyG = sel.skyG;
            shT0 = sel.shT0; shT1 = sel.shT1; shF = sel.shF;
        }

        private void StartRun()
        {
            InitConstants();
            pn = new PPanel { nstr = nstr, kt = kt, rc = rc };
            BuildTables();
            soft = new byte[NBINS];
            hard = new byte[NBINS];
            ComputeIdeal();
            ePanel = new float[NBINS];
            eMpp = new float[NBINS];
            vb = new float[NBINS];
            int gh = 0, eh = 0;
            double g0 = SkyG(0.0, ref gh), f0 = Shade(0.0);
            ghint = 0; eHint = 0;
            vp = PanelV(0.0, g0, f0, pn);
            il = 0.0; q = 0.0; vout = v0;
            ip = SolveCurrent(vp, g0, f0, pn, 0.5 * g0 * IPH_SUN);
            vRef = vp; gRef = g0; fRef = f0; GRef = 0.0;
            rngState = noiseSeed != 0 ? noiseSeed : 12345UL;
            rngHave = false; rngSpare = 0.0;
            stepIndex = 0; eMs = 0.0;
            nowUs = 0; effDuty = 0; effEnable = false;
            lastOutEn = -1; lastOutDz = -1; pendingTime = -1;
            arr = 0; ccr1 = 0; ccer = 0; cr1 = 0; statusReg = 0;
            closed = false;
            outLines = 0; badLines = 0;
            LogRaw("MODEL " + level + " " + panel);
            if(fault != FAULT_NONE)
            {
                string name = fault == FAULT_SHORT ? "SHORT" : "BATTERY_OFF";
                long t0 = (long)Math.Round(fT0 * 1000);
                long t1 = (long)Math.Round(fT1 * 1000);
                LogRaw("EV " + t0 + " " + name + " 1");
                LogRaw("EV " + t1 + " " + name + " 0");
            }
            HookTimer();
            HookAdc();
            timer.Enabled = true;
        }

        // ---- fields -----------------------------------------------------------------------------
        private readonly IMachine machine;
        private readonly ICPU cpu;
        private readonly MethodInfo syncTime;
        private readonly PropertyInfo haltProp, ownThread;
        private readonly LimitTimer timer;
        private StreamWriter log;
        private string planPath;
        private Action<uint, uint, int> feedDel;
        private int errCount;
        private bool closed;
        private long nowUs, stepIndex, pendingTime = -1;
        private int level;
        private uint statusReg;
        private long outLines, badLines;
        private string panel;
        private int nstr;
        private double kt, rc, v0, kv, rbat, fT0, fT1;
        private ulong noiseSeed;
        private int fault;
        private List<double> skyT, skyG, shT0, shT1, shF;
        private PPanel pn;
        private double[] tab1;
        private Dictionary<double, double[]> tabByF;
        private byte[] soft, hard;
        private float[] ePanel, eMpp, vb;
        private double vp, ip, il, q, vout, vRef, gRef, fRef, GRef, eMs;
        private int ghint, eHint;
        private uint arr, ccr1, ccer, cr1;
        private int effDuty;
        private bool effEnable;
        private int pendingEn, pendingDz, lastOutEn, lastOutDz;
    }
}
