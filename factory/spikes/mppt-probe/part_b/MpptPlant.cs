// MpptPlant: the HelioCharge plant of part A as a Renode C# model (same constants, 20 us step).
// Reads duty from TIM4 CCR1/ARR writes; feeds ADC1 channels 1..3 raw 12-bit counts at 1 ms.
// Plan file (text): level voc q0 seed noise_seed end_us, sky t g pairs, mast t0 t1 f triples.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class MpptPlant : IDoubleWordPeripheral, IKnownSize
    {
        private const int NSTR = 3, NCELL = 18;
        private const double VT_CELL = 1.3 * 0.0257, VT_STR = NCELL * VT_CELL;
        private const double IPH_SUN = 1.5, V_OC_SUN = 10.8, V_BYPASS = 0.5;
        private const double C_IN = 1000e-6, L_BUCK = 100e-6, R_L = 0.05, R_BAT = 0.06;
        private const double V_LIMIT = 14.4, I_LIMIT = 2.5, SLOW_RISE = 1.5;
        private const double DT = 20e-6;
        private const int N_TICKS = 60000, STEPS_TICK = 50;
        private const double G_MIN = 0.15, G_MAX = 1.0;
        private const int NG = 171, NF2 = 21;

        public MpptPlant(IMachine machine) { this.machine = machine; }
        public long Size => 0x1000;
        public void Reset() { }

        public string LogPath
        {
            set { if (log != null) log.Close(); log = new StreamWriter(value, false); }
        }
        public string Plan
        {
            set { LoadPlan(value); }
        }
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }

        public void Finish()
        {
            if (log == null) return;
            double lost = (eIdeal > 0 && countedTicks > 0) ? 1.0 - eTrack / eIdeal : double.NaN;
            Log(NowUs(), string.Format(CultureInfo.InvariantCulture,
                "END e_track={0:F4} e_ideal={1:F4} lost={2:F6} counted_s={3:F3} ticks={4} max_vb={5:F4} max_ib={6:F4} q={7:F4} vp={8:F4} il={9:F4} steps={10}",
                eTrack, eIdeal, lost, countedTicks * 0.001, countedTicks, maxVbat, maxIbat, q, vp, il, stepCount));
            log.Flush();
            log.Close();
            log = null;
        }

        private void LoadPlan(string path)
        {
            foreach (var line in File.ReadAllLines(path))
            {
                var p = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                if (p.Length == 0 || p[0].StartsWith("#")) continue;
                if (p[0] == "level") level = int.Parse(p[1]);
                else if (p[0] == "voc") voc = D(p[1]);
                else if (p[0] == "q0") q0 = D(p[1]);
                else if (p[0] == "seed") seed = ulong.Parse(p[1]);
                else if (p[0] == "noise_seed") noiseSeed = ulong.Parse(p[1]);
                else if (p[0] == "end_us") endUs = long.Parse(p[1]);
                else if (p[0] == "sky") { skyT.Add(D(p[1])); skyG.Add(D(p[2])); }
                else if (p[0] == "mast") { mastT0.Add(D(p[1])); mastT1.Add(D(p[2])); mastF.Add(D(p[3])); }
            }
            il = 0.0; q = 0.0; Qi = 0.0;
            I0Dark = IPH_SUN / (Math.Exp(V_OC_SUN / VT_STR) - 1.0);
            I0Clamp = I0Dark * (1.0 - Math.Exp(-V_BYPASS / VT_STR));
            EnsureTables();
            g0 = EvalSkyG(0.0); f0 = EvalMast(0.0);
            vp = PanelVoc(g0, f0);
            double s0 = 0.0, iph0 = g0 * IPH_SUN;
            iRef = SolveCurrent(vp, g0, f0, 0.5 * g0 * IPH_SUN);
            vRef = vp; gRef = g0; fRef = f0;
            double d1 = iph0 - iRef, d3 = iph0 * f0 - iRef;
            if (d1 > -I0Clamp) s0 += 2.0 * (-VT_STR / (d1 + I0Dark));
            if (d3 > -I0Clamp) s0 += -VT_STR / (d3 + I0Dark);
            GRef = s0 < -1e-12 ? 1.0 / s0 : 0.0;
            ip = iRef;
            rngState = noiseSeed != 0 ? noiseSeed : (seed * 0x9e3779b97f4a7c15UL + 12345UL);
            rngHave = false; rngSpare = 0.0;
            Log(NowUs(), string.Format(CultureInfo.InvariantCulture, "INIT level={0} voc={1:F4} q0={2:F3} noise_seed={3} sky={4} mast={5}",
                level, voc, q0, noiseSeed, skyT.Count, mastT0.Count));
            Hook("timer4", "OnTimerWrite");
        }

        private static double D(string s) { return double.Parse(s, CultureInfo.InvariantCulture); }

        private void Hook(string name, string method)
        {
            IPeripheral peripheral = null;
            foreach (var n in machine.GetAllNames())
                if (n == name || n == "sysbus." + name) machine.TryGetByName<IPeripheral>(n, out peripheral);
            var bus = peripheral as IBusPeripheral;
            if (bus == null) { Log(NowUs(), "no peripheral " + name); return; }
            var mi = machine.SystemBus.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .First(m => m.Name == "SetHookBeforePeripheralWrite" && m.IsGenericMethodDefinition)
                .MakeGenericMethod(typeof(uint));
            var del = Delegate.CreateDelegate(mi.GetParameters()[1].ParameterType, this,
                typeof(MpptPlant).GetMethod(method, BindingFlags.NonPublic | BindingFlags.Instance));
            mi.Invoke(machine.SystemBus, new object[] { bus, del, null });
            machine.TryGetByName<IPeripheral>("sysbus.adc1", out adc);
            if (adc != null)
            {
                feedMi = adc.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                    .FirstOrDefault(m => m.Name == "FeedSample");
                if (feedMi != null)
                    feedDel = (Action<uint, uint, int>)Delegate.CreateDelegate(typeof(Action<uint, uint, int>), adc, feedMi);
                HookAdc(adc);
                Log(NowUs(), "adc=" + adc.GetType().FullName + " feed=" + (feedDel != null));
            }
        }

        private void HookAdc(IPeripheral peripheral)
        {
            var bus = peripheral as IBusPeripheral;
            if (bus == null) return;
            var mi = machine.SystemBus.GetType().GetMethods(BindingFlags.Public | BindingFlags.Instance)
                .First(m => m.Name == "SetHookBeforePeripheralWrite" && m.IsGenericMethodDefinition)
                .MakeGenericMethod(typeof(uint));
            var del = Delegate.CreateDelegate(mi.GetParameters()[1].ParameterType, this,
                typeof(MpptPlant).GetMethod("OnAdcWrite", BindingFlags.NonPublic | BindingFlags.Instance));
            mi.Invoke(machine.SystemBus, new object[] { bus, del, null });
        }

        private uint OnAdcWrite(uint value, long offset)
        {
            if (offset == 0x08 && (value & 0x40000000u) != 0)
            {
                Feed(cachedVp, 1); Feed(cachedIp, 2); Feed(cachedVb, 3);
            }
            return value;
        }

        private uint OnTimerWrite(uint value, long offset)
        {
            switch (offset)
            {
            case 0x2C: arr = value; break;
            case 0x34: ccr1 = value; break;
            case 0x20: ccer = value; break;
            default: return value;
            }
            if (arr > 0) duty = Math.Min(0.95, ccr1 / (double)(arr + 1));
            if (!started && (offset == 0x34 || offset == 0x2C))
            {
                started = true;
                timer = new LimitTimer(machine.ClockSource, 1000000, this, "plant", 1000,
                    Direction.Ascending, false, WorkMode.Periodic, true, true, 1);
                timer.LimitReached += Batch;
                timer.Enabled = true;
                Log(NowUs(), "START duty=" + duty.ToString("F4", CultureInfo.InvariantCulture));
            }
            return value;
        }

        private long NowUs() { return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }
        private void Log(long t, string s) { if (log != null) log.WriteLine(t.ToString(CultureInfo.InvariantCulture) + " " + s); }

        // ---- panel / plant math, same as plant.c ----
        private double I0Dark, I0Clamp;
        private double StrVolt(double I, double iph)
        {
            double d = iph - I;
            if (d <= -I0Clamp) return -V_BYPASS;
            double arg = 1.0 + d / I0Dark;
            if (arg < 1e-12) arg = 1e-12;
            return VT_STR * Math.Log(arg);
        }
        private double PanelV(double I, double g, double f)
        {
            double iph = g * IPH_SUN;
            return 2.0 * StrVolt(I, iph) + StrVolt(I, iph * f);
        }
        private double SolveCurrent(double vpTarget, double g, double f, double warm)
        {
            double iph = g * IPH_SUN;
            double lo = -50.0, hi = iph + 1e-7;
            double I = warm;
            if (!(I > lo && I < hi)) I = 0.5 * hi;
            for (int it = 0; it < 60; it++)
            {
                double V = PanelV(I, g, f);
                if (Math.Abs(V - vpTarget) < 1e-7) return I;
                if (V > vpTarget) lo = I; else hi = I;
                double s = 0.0;
                double d1 = iph - I, d3 = iph * f - I;
                if (d1 > -I0Clamp) s += 2.0 * (-VT_STR / (d1 + I0Dark));
                if (d3 > -I0Clamp) s += -VT_STR / (d3 + I0Dark);
                double nxt;
                if (s < -1e-12)
                {
                    nxt = I - (V - vpTarget) / s;
                    if (!(nxt > lo && nxt < hi) || double.IsNaN(nxt) || double.IsInfinity(nxt)) nxt = 0.5 * (lo + hi);
                }
                else nxt = 0.5 * (lo + hi);
                if (it >= 1 && Math.Abs(V - vpTarget) > 1e-3 && Math.Abs(nxt - I) < 0.05 * (hi - lo))
                    nxt = 0.5 * (lo + hi);
                if (Math.Abs(nxt - I) < 1e-12) return nxt;
                I = nxt;
            }
            return I;
        }
        private double PanelVoc(double g, double f) { return PanelV(0.0, g, f); }
        private double PmaxCompute(double g, double f)
        {
            double imax = g * IPH_SUN;
            int N = 128;
            double bestP = 0.0; int bestK = 0;
            for (int k = 1; k < N; k++)
            {
                double I = imax * k / N;
                double P = I * PanelV(I, g, f);
                if (P > bestP) { bestP = P; bestK = k; }
            }
            double a = imax * (bestK - 1) / N, b = imax * (bestK + 1) / N;
            if (a < 0) a = 0;
            if (b > imax) b = imax;
            const double phi = 0.6180339887498949;
            double c = b - phi * (b - a), d = a + phi * (b - a);
            double fc = c * PanelV(c, g, f), fd = d * PanelV(d, g, f);
            for (int it = 0; it < 40; it++)
            {
                if (fc < fd) { a = c; c = d; fc = fd; d = a + phi * (b - a); fd = d * PanelV(d, g, f); }
                else { b = d; d = c; fd = fc; c = b - phi * (b - a); fc = c * PanelV(c, g, f); }
            }
            double p = 0.5 * (fc + fd);
            return p > bestP ? p : bestP;
        }
        private double[] tblL1;
        private double[][] tblL2;
        private void EnsureTables()
        {
            if (tblL1 != null) return;
            I0Dark = IPH_SUN / (Math.Exp(V_OC_SUN / VT_STR) - 1.0);
            I0Clamp = I0Dark * (1.0 - Math.Exp(-V_BYPASS / VT_STR));
            tblL1 = new double[NG];
            for (int i = 0; i < NG; i++)
            {
                double g = G_MIN + (G_MAX - G_MIN) * i / (NG - 1);
                tblL1[i] = PmaxCompute(g, 1.0);
            }
            tblL2 = new double[NF2][];
            if (level == 2)
            {
                for (int j = 0; j < NF2; j++)
                {
                    tblL2[j] = new double[NG];
                    double f = 0.25 + 0.01 * j;
                    for (int i = 0; i < NG; i++)
                    {
                        double g = G_MIN + (G_MAX - G_MIN) * i / (NG - 1);
                        tblL2[j][i] = PmaxCompute(g, f);
                    }
                }
            }
        }
        private double Interp1(double[] tbl, double g)
        {
            if (g <= G_MIN) return tbl[0];
            if (g >= G_MAX) return tbl[NG - 1];
            double x = (g - G_MIN) / (G_MAX - G_MIN) * (NG - 1);
            int i = (int)x;
            double u = x - i;
            return tbl[i] + (tbl[i + 1] - tbl[i]) * u;
        }
        private double PmaxLookup(double g, double f)
        {
            if (g <= G_MIN) g = G_MIN;
            if (g > G_MAX) g = G_MAX;
            if (f > 0.995) return Interp1(tblL1, g);
            if (f < 0.25) f = 0.25;
            if (f > 0.45) f = 0.45;
            if (tblL2 == null || level != 2) return Interp1(tblL1, g);
            double y = (f - 0.25) / 0.01;
            int j = (int)y;
            if (j >= NF2 - 1) j = NF2 - 2;
            double u = y - j;
            double p0 = Interp1(tblL2[j], g);
            double p1 = Interp1(tblL2[j + 1], g);
            return p0 + (p1 - p0) * u;
        }
        private double EvalSkyG(double t)
        {
            int n = skyT.Count;
            if (n == 0) return 0.5;
            if (t <= skyT[0]) return skyG[0];
            if (t >= skyT[n - 1]) return skyG[n - 1];
            int lo = 0, hi = n - 1;
            while (hi - lo > 1)
            {
                int mid = (lo + hi) >> 1;
                if (skyT[mid] <= t) lo = mid; else hi = mid;
            }
            double u = (t - skyT[lo]) / (skyT[hi] - skyT[lo]);
            double gg = skyG[lo] + (skyG[hi] - skyG[lo]) * u;
            return gg < 0.15 ? 0.15 : (gg > 1.0 ? 1.0 : gg);
        }
        private double EvalMast(double t)
        {
            for (int i = 0; i < mastT0.Count; i++)
                if (t >= mastT0[i] && t < mastT1[i]) return mastF[i];
            return 1.0;
        }

        // ---- noise, same splitmix64 and Box-Muller as plant.c ----
        private double NextU()
        {
            unchecked
            {
                ulong z = (rngState += 0x9e3779b97f4a7c15UL);
                z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9UL;
                z = (z ^ (z >> 27)) * 0x94d049bb133111ebUL;
                z ^= z >> 31;
                return (double)(z >> 11) * (1.0 / 9007199254740992.0);
            }
        }
        private double Gauss()
        {
            if (rngHave) { rngHave = false; return rngSpare; }
            double u1 = NextU();
            if (u1 < 1e-15) u1 = 1e-15;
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
            if (ci < 0) ci = 0;
            if (ci > 4095) ci = 4095;
            return ci;
        }
        private void Feed(int value, int channel)
        {
            if (feedDel == null) return;
            try
            {
                feedDel((uint)value, (uint)channel, 1);
            }
            catch (Exception e) { if (errCount++ < 3) Log(NowUs(), "FEEDERR " + e.Message); }
        }

        private void Batch()
        {
            for (int i = 0; i < STEPS_TICK; i++) StepBody();
        }

        private void StepBody()
        {
            long k = stepCount / STEPS_TICK;
            if (k >= N_TICKS) return;
            if ((stepCount % STEPS_TICK) == 0)
            {
                // 1 ms tick: measure/feed ADC for the next control call, ideal mask, bookkeeping
                double vbTrue = voc + SLOW_RISE * (q / q0 > 1.0 ? 1.0 : q / q0) + R_BAT * il;
                if (vbTrue > maxVbat) maxVbat = vbTrue;
                if (il > maxIbat) maxIbat = il;
                cachedVp = Quant(vp, 40.0); cachedIp = Quant(ip, 2.0); cachedVb = Quant(vbTrue, 20.0);

                double tMid = k * 0.001 + 0.0005;
                double gm = EvalSkyG(tMid), fm = EvalMast(tMid);
                double pm = PmaxLookup(gm, fm);
                double V0i = voc + SLOW_RISE * (Qi / q0 > 1.0 ? 1.0 : Qi / q0);
                double iIdeal = pm > 0.0 ? (-V0i + Math.Sqrt(V0i * V0i + 4.0 * R_BAT * pm)) / (2.0 * R_BAT) : 0.0;
                double Vti = V0i + R_BAT * iIdeal;
                counted = (iIdeal < I_LIMIT) && (Vti < V_LIMIT) && (pm > 1e-9);
                tickIdealE = pm * 0.001;
                tickTrackE = 0.0;
                idealI = iIdeal;
                if ((k % 1000) == 0 && k > 0)
                    Log(NowUs(), string.Format(CultureInfo.InvariantCulture, "S t={0:F1} vp={1:F4} vb={2:F4} il={3:F4} q={4:F3} duty={5:F3} e={6:F2}",
                        k * 0.001, vp, vbTrue, il, q, duty, eTrack + tickTrackE));
                if (k == 0) Log(NowUs(), string.Format(CultureInfo.InvariantCulture, "S t=0.0 vp={0:F4} vb={1:F4} duty={2:F3}", vp, vbTrue, duty));
            }

            double t = stepCount * DT;
            // sky: binary search every 50th step is enough at 20 us; use exact eval each step for fidelity
            double g = EvalSkyG(t), f = EvalMast(t);
            if ((stepCount % 50) == 0 || Math.Abs(vp - vRef) > 0.7 || Math.Abs(g - gRef) > 0.0005 || f != fRef)
            {
                ip = SolveCurrent(vp, g, f, ip);
                vRef = vp; gRef = g; fRef = f;
                double s = 0.0, iph = g * IPH_SUN;
                double d1 = iph - ip, d3 = iph * f - ip;
                if (d1 > -I0Clamp) s += 2.0 * (-VT_STR / (d1 + I0Dark));
                if (d3 > -I0Clamp) s += -VT_STR / (d3 + I0Dark);
                GRef = s < -1e-12 ? 1.0 / s : 0.0;
            }
            double pOld = vp * ip;
            double slow = SLOW_RISE * (q / q0 > 1.0 ? 1.0 : q / q0);
            double v0b = voc + slow;
            double di = (duty * vp - v0b - (R_BAT + R_L) * il) / L_BUCK;
            double ilNew = il + DT * di;
            if (ilNew < 0.0) ilNew = 0.0;
            double vpNew = vp + DT * (ip - duty * il) / C_IN;
            if (vpNew < 0.0) vpNew = 0.0;
            if (vpNew > 45.0) vpNew = 45.0;
            double ipNew = ip + GRef * (vpNew - vp);
            double pNew = vpNew * ipNew;
            tickTrackE += 0.5 * (pOld + pNew) * DT;
            q += ilNew * DT;
            vp = vpNew; ip = ipNew; il = ilNew;
            stepCount++;

            if ((stepCount % STEPS_TICK) == 0)
            {
                if (counted)
                {
                    eTrack += tickTrackE;
                    eIdeal += tickIdealE;
                    countedTicks++;
                }
                Qi += idealI * 0.001;
            }
        }

        private readonly IMachine machine;
        private IPeripheral adc;
        private MethodInfo feedMi;
        private Action<uint, uint, int> feedDel;
        private LimitTimer timer;
        private StreamWriter log;
        private bool started;
        private int level, errCount;
        private double voc, q0, g0, f0, vp, il, ip, q, Qi, duty = 0.5, arr, ccr1, ccer;
        private double vRef, gRef, fRef, GRef, iRef;
        private ulong seed, noiseSeed, rngState;
        private bool rngHave; private double rngSpare;
        private long endUs = 60000000, stepCount, countedTicks;
        private double eTrack, eIdeal, tickTrackE, tickIdealE, idealI, maxVbat, maxIbat;
        private int cachedVp, cachedIp, cachedVb;
        private bool counted;
        private readonly List<double> skyT = new List<double>(), skyG = new List<double>();
        private readonly List<double> mastT0 = new List<double>(), mastT1 = new List<double>(), mastF = new List<double>();
    }
}
