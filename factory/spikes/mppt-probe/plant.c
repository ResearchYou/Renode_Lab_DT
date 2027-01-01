/* plant.c: HelioCharge probe plant (part A), fixed step 20 us.
 * Constants are the one table in README.md; the study, the C# model and README compare them. */
#include <math.h>
#include <stdint.h>
#include <string.h>
#include "mppt.h"

#define NSTR        3
#define NCELL       18
#define VT_CELL     (1.3 * 0.0257)
#define VT_STR      (NCELL * VT_CELL)
#define IPH_SUN     1.5
#define V_OC_SUN    10.8
#define V_BYPASS    0.5
#define C_IN        1000e-6
#define L_BUCK      100e-6
#define R_L         0.05
#define R_BAT       0.06
#define V_LIMIT     14.4
#define I_LIMIT     2.5
#define SLOW_RISE   1.5
#define T_END       60.0
#define DT          20e-6
#define N_TICKS     ((int)(T_END * 1000.0 + 0.5))
#define STEPS_TICK  50

static double I0_DARK, I0_CLAMP_MARGIN;

static const double G_MIN = 0.15, G_MAX = 1.0;
#define NG 171
#define NF2 21
static double tbl_l1[NG];
static double tbl_l2[NF2][NG];
static int tables_ready = 0;

static inline double str_volt(double I, double iph)
{
    double d = iph - I;
    if(d <= -I0_CLAMP_MARGIN) return -V_BYPASS;
    double arg = 1.0 + d / I0_DARK;
    if(arg < 1e-12) arg = 1e-12;
    return VT_STR * log(arg);
}

static inline double panel_v_at_i(double I, double g, double f)
{
    double iph = g * IPH_SUN;
    return 2.0 * str_volt(I, iph) + str_volt(I, iph * f);
}



static double solve_current(double vp, double g, double f, double warm)
{
    double iph = g * IPH_SUN;
    double lo = -50.0;
    double hi = iph + 1e-7;
    double I = warm;
    if(!(I > lo && I < hi)) I = 0.5 * hi;
    for(int it = 0; it < 60; it++)
    {
        double V = panel_v_at_i(I, g, f);
        if(fabs(V - vp) < 1e-7) return I;
        if(V > vp) lo = I; else hi = I;
        /* derivative sum */
        double s = 0.0;
        {
            double iph1 = iph;
            double d1 = iph1 - I;
            if(d1 > -I0_CLAMP_MARGIN) s += -VT_STR / (d1 + I0_DARK);
            double d2 = iph1 - I;
            if(d2 > -I0_CLAMP_MARGIN) s += -VT_STR / (d2 + I0_DARK);
            double d3 = iph * f - I;
            if(d3 > -I0_CLAMP_MARGIN) s += -VT_STR / (d3 + I0_DARK);
        }
        double nxt;
        if(s < -1e-12)
        {
            nxt = I - (V - vp) / s;
            if(!(nxt > lo && nxt < hi) || !isfinite(nxt)) nxt = 0.5 * (lo + hi);
        }
        else nxt = 0.5 * (lo + hi);
        if(it >= 1 && fabs(V - vp) > 1e-3 && fabs(nxt - I) < 0.05 * (hi - lo))
            nxt = 0.5 * (lo + hi);
        if(fabs(nxt - I) < 1e-12) return nxt;
        I = nxt;
    }
    return I;
}

double panel_current_exact(double vp, double g, double f)
{
    return solve_current(vp, g, f, 0.5 * g * IPH_SUN);
}

double panel_current_warm(double vp, double g, double f, double warm)
{
    return solve_current(vp, g, f, warm);
}

double panel_voc(double g, double f)
{
    return panel_v_at_i(0.0, g, f);
}

static double pmax_compute(double g, double f)
{
    double imax = g * IPH_SUN;
    int N = 128;
    double best_i = 0.0, best_p = 0.0;
    int best_k = 0;
    for(int k = 1; k < N; k++)
    {
        double I = imax * (double)k / (double)N;
        double V = panel_v_at_i(I, g, f);
        double P = I * V;
        if(P > best_p) { best_p = P; best_i = I; best_k = k; }
    }
    double a = imax * (double)(best_k - 1) / (double)N;
    double b = imax * (double)(best_k + 1) / (double)N;
    if(a < 0) a = 0;
    if(b > imax) b = imax;
    /* golden section */
    const double phi = 0.6180339887498949;
    double c = b - phi * (b - a);
    double d = a + phi * (b - a);
    double fc = c * panel_v_at_i(c, g, f);
    double fd = d * panel_v_at_i(d, g, f);
    for(int it = 0; it < 40; it++)
    {
        if(fc < fd) { a = c; c = d; fc = fd; d = a + phi * (b - a); fd = d * panel_v_at_i(d, g, f); }
        else { b = d; d = c; fd = fc; c = b - phi * (b - a); fc = c * panel_v_at_i(c, g, f); }
    }
    double p = 0.5 * (fc + fd);
    return p > best_p ? p : best_p;
}

double panel_pmax(double g, double f)
{
    if(g < 0.0) g = 0.0;
    return pmax_compute(g, f);
}

void init_tables(void)
{
    if(tables_ready) return;
    I0_DARK = IPH_SUN / (exp(V_OC_SUN / VT_STR) - 1.0);
    I0_CLAMP_MARGIN = I0_DARK * (1.0 - exp(-V_BYPASS / VT_STR));
    for(int i = 0; i < NG; i++)
    {
        double g = G_MIN + (G_MAX - G_MIN) * i / (NG - 1);
        tbl_l1[i] = pmax_compute(g, 1.0);
    }
    for(int j = 0; j < NF2; j++)
    {
        double f = 0.25 + 0.01 * j;
        for(int i = 0; i < NG; i++)
        {
            double g = G_MIN + (G_MAX - G_MIN) * i / (NG - 1);
            tbl_l2[j][i] = pmax_compute(g, f);
        }
    }
    tables_ready = 1;
}

static inline double interp1(const double *tbl, double g)
{
    if(g <= G_MIN) return tbl[0];
    if(g >= G_MAX) return tbl[NG - 1];
    double x = (g - G_MIN) / (G_MAX - G_MIN) * (NG - 1);
    int i = (int)x;
    double u = x - i;
    return tbl[i] + (tbl[i + 1] - tbl[i]) * u;
}

double pmax_lookup(double g, double f)
{
    if(g <= G_MIN) g = G_MIN;
    if(g > G_MAX) g = G_MAX;
    if(f > 0.995) return interp1(tbl_l1, g);
    if(f < 0.25) f = 0.25;
    if(f > 0.45) f = 0.45;
    double y = (f - 0.25) / 0.01;
    int j = (int)y;
    if(j >= NF2 - 1) j = NF2 - 2;
    double u = y - j;
    double p0 = interp1(tbl_l2[j], g);
    double p1 = interp1(tbl_l2[j + 1], g);
    return p0 + (p1 - p0) * u;
}

static inline void eval_sky(const Draw *d, double t, double *g, double *f)
{
    double gg;
    int n = d->nsky;
    if(n <= 0) gg = 0.5;
    else if(t <= d->sky_t[0]) gg = d->sky_g[0];
    else if(t >= d->sky_t[n - 1]) gg = d->sky_g[n - 1];
    else
    {
        int lo = 0, hi = n - 1;
        while(hi - lo > 1)
        {
            int mid = (lo + hi) >> 1;
            if(d->sky_t[mid] <= t) lo = mid; else hi = mid;
        }
        double t0 = d->sky_t[lo], t1 = d->sky_t[hi];
        double u = (t1 > t0) ? (t - t0) / (t1 - t0) : 0.0;
        gg = d->sky_g[lo] + (d->sky_g[hi] - d->sky_g[lo]) * u;
    }
    if(gg < 0.15) gg = 0.15;
    if(gg > 1.0) gg = 1.0;
    double ff = 1.0;
    for(int i = 0; i < d->nmast; i++)
    {
        if(t >= d->mast_t0[i] && t < d->mast_t1[i]) { ff = d->mast_f[i]; break; }
    }
    *g = gg;
    *f = ff;
}

/* noise */
typedef struct { uint64_t s; int have; double spare; } Rng;

static inline uint64_t rng_next_u64(Rng *r)
{
    uint64_t z = (r->s += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}
static inline double rng_u(Rng *r)
{
    return (double)(rng_next_u64(r) >> 11) * (1.0 / 9007199254740992.0);
}
static inline double rng_gauss(Rng *r)
{
    if(r->have) { r->have = 0; return r->spare; }
    double u1 = rng_u(r);
    if(u1 < 1e-15) u1 = 1e-15;
    double u2 = rng_u(r);
    double mag = sqrt(-2.0 * log(u1));
    double a = 6.28318530717958647692 * u2;
    r->spare = mag * sin(a);
    r->have = 1;
    return mag * cos(a);
}

static inline double quant(double val, double range, double noise_counts, Rng *r)
{
    double counts = val * (4095.0 / range) + noise_counts * rng_gauss(r) + 0.5;
    int c = (int)floor(counts);
    if(c < 0) c = 0;
    if(c > 4095) c = 4095;
    return (double)c * (range / 4095.0);
}

void sim_run(const Draw *d, const Cfg *c, Result *r)
{
    init_tables();
    memset(r, 0, sizeof(*r));
    r->lost = NAN;
    r->min_vbat = 1e9;
    double g0, f0;
    eval_sky(d, 0.0, &g0, &f0);
    double vp = panel_voc(g0, f0);
    double il = 0.0;
    double q = d->has_q_init ? d->q_init : 0.0;
    double voc = d->voc, q0 = d->q0;
    Rng rng; rng.s = c->noise_seed ? c->noise_seed : (d->seed * 0x9e3779b97f4a7c15ULL + 12345ULL);
    rng.have = 0; rng.spare = 0;
    Tracker tr;
    tracker_reset(&tr, c, d);
    double Qi = 0.0;              /* ideal unconstrained battery charge */
    double i_ref = 0.0, v_ref = vp, G_ref = 0.0, g_ref = g0, f_ref = f0;
    if(c->exact || 1)
    {
        i_ref = solve_current(vp, g0, f0, 0.5 * g0 * IPH_SUN);
        v_ref = vp; g_ref = g0; f_ref = f0;
        double s = 0.0;
        double iph = g0 * IPH_SUN;
        double d1 = iph - i_ref, d3 = iph * f0 - i_ref;
        if(d1 > -I0_CLAMP_MARGIN) s += 2.0 * (-VT_STR / (d1 + I0_DARK));
        if(d3 > -I0_CLAMP_MARGIN) s += -VT_STR / (d3 + I0_DARK);
        G_ref = (s < -1e-12) ? 1.0 / s : 0.0;
    }
    double ip = i_ref;
    long step_counter = 0;
    double seg_slope[MAXSKY];
    for(int i = 0; i + 1 < d->nsky; i++)
        seg_slope[i] = (d->sky_t[i + 1] > d->sky_t[i]) ?
            (d->sky_g[i + 1] - d->sky_g[i]) / (d->sky_t[i + 1] - d->sky_t[i]) : 0.0;

    for(int k = 0; k < N_TICKS; k++)
    {
        double t0 = k * 0.001;
        double vb_true = voc + SLOW_RISE * (q / q0 > 1.0 ? 1.0 : q / q0) + R_BAT * il;
        if(vb_true > r->max_vbat) r->max_vbat = vb_true;
        if(k == 5000) r->vb_at_5 = vb_true;
        if(k >= 5000 && vb_true > r->max_vbat_after5) r->max_vbat_after5 = vb_true;
        if(vb_true < r->min_vbat) r->min_vbat = vb_true;
        if(il > r->max_ibat) r->max_ibat = il;

        double vp_m = quant(vp, 40.0, 2.0, &rng);
        double ip_m = quant(ip, 2.0, 2.0, &rng);
        double vb_m = quant(vb_true, 20.0, 2.0, &rng);

        double gm, fm;
        eval_sky(d, t0 + 0.0005, &gm, &fm);
        double pm = pmax_lookup(gm, fm);
        double V0i = voc + SLOW_RISE * (Qi / q0 > 1.0 ? 1.0 : Qi / q0);
        double i_ideal = (pm > 0.0) ? (-V0i + sqrt(V0i * V0i + 4.0 * R_BAT * pm)) / (2.0 * R_BAT) : 0.0;
        double Vti = V0i + R_BAT * i_ideal;
        int counted = (i_ideal < I_LIMIT) && (Vti < V_LIMIT) && (pm > 1e-9);

        int was_sw = tr.sweeping;
        int duty = tracker_tick(&tr, c, t0 * 1000.0, vp_m, ip_m, vb_m);
        int sw_tick = was_sw || tr.sweeping;
        double dd = duty * 0.001;
        double e_tick = 0.0;
        int nsky = d->nsky;
        int si = 0;
        for(int s = 0; s < STEPS_TICK; s++)
        {
            double t = t0 + s * DT;
            while(si + 1 < nsky && t >= d->sky_t[si + 1]) si++;
            double g;
            if(si + 1 < nsky) g = d->sky_g[si] + seg_slope[si] * (t - d->sky_t[si]);
            else g = d->sky_g[si];
            if(g < 0.15) g = 0.15;
            if(g > 1.0) g = 1.0;
            double f = 1.0;
            for(int j = 0; j < d->nmast; j++)
                if(t >= d->mast_t0[j] && t < d->mast_t1[j]) { f = d->mast_f[j]; break; }
            if(c->exact)
            {
                ip = solve_current(vp, g, f, ip);
                v_ref = vp; g_ref = g; f_ref = f;
                double dsum = 0.0;
                double iph = g * IPH_SUN;
                double d1 = iph - ip, d3 = iph * f - ip;
                if(d1 > -I0_CLAMP_MARGIN) dsum += 2.0 * (-VT_STR / (d1 + I0_DARK));
                if(d3 > -I0_CLAMP_MARGIN) dsum += -VT_STR / (d3 + I0_DARK);
                G_ref = (dsum < -1e-12) ? 1.0 / dsum : 0.0;
            }
            else if((step_counter % 50) == 0 || fabs(vp - v_ref) > 0.7 || fabs(g - g_ref) > 0.0005 || f != f_ref)
            {
                ip = solve_current(vp, g, f, ip);
                v_ref = vp; g_ref = g; f_ref = f;
                double dsum = 0.0;
                double iph = g * IPH_SUN;
                double d1 = iph - ip, d3 = iph * f - ip;
                if(d1 > -I0_CLAMP_MARGIN) dsum += 2.0 * (-VT_STR / (d1 + I0_DARK));
                if(d3 > -I0_CLAMP_MARGIN) dsum += -VT_STR / (d3 + I0_DARK);
                G_ref = (dsum < -1e-12) ? 1.0 / dsum : 0.0;
            }
            double p_old = vp * ip;
            double slow = SLOW_RISE * (q / q0 > 1.0 ? 1.0 : q / q0);
            double v0b = voc + slow;
            double di = (dd * vp - v0b - (R_BAT + R_L) * il) / L_BUCK;
            double il_new = il + DT * di;
            if(il_new < 0.0) il_new = 0.0;
            double vp_new = vp + DT * (ip - dd * il) / C_IN;
            if(vp_new < 0.0) vp_new = 0.0;
            if(vp_new > 45.0) vp_new = 45.0;
            double ip_new;
            if(c->exact) ip_new = solve_current(vp_new, g, f, ip);
            else ip_new = ip + G_ref * (vp_new - vp);
            double p_new = vp_new * ip_new;
            e_tick += 0.5 * (p_old + p_new) * DT;
            q += il_new * DT;
            vp = vp_new;
            ip = ip_new;
            il = il_new;
            step_counter++;
        }
        double tick_ideal_e = pm * 0.001;
        if(counted)
        {
            r->e_track += e_tick;
            r->e_ideal += tick_ideal_e;
            r->counted_s += 0.001;
            r->counted_ticks++;
        }
        r->e_track_all += e_tick;
        r->e_ideal_all += tick_ideal_e;
        if(sw_tick)
        {
            r->sweep_time += 0.001;
            r->e_sweep += e_tick;
            r->ideal_sweep_s += tick_ideal_e;
        }
        Qi += i_ideal * 0.001;
    }
    r->sweeps = tr.sweep_count;
    r->final_q = q;
    r->final_vb = voc + SLOW_RISE * (q / q0 > 1.0 ? 1.0 : q / q0) + R_BAT * il;
    r->final_vp = vp;
    r->final_il = il;
    r->final_duty = tr.duty;
    r->last_best_duty = tr.sweep_best_duty;
    r->steps = step_counter;
    if(r->e_ideal > 0.0 && r->counted_ticks > 0)
        r->lost = 1.0 - r->e_track / r->e_ideal;
}
