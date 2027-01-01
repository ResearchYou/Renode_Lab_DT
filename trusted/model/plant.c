/* plant.c: the trusted side of the HelioCharge host model: panel, bypass diodes, buck
 * converter, battery, sky, faults, the ideal charger and the log of all of it.
 *
 * Panel model, constants, solver and sensing noise are copied from
 * factory/spikes/mppt-probe/plant2.c. New here: a battery whose open voltage rises with
 * charge, the enable pin, a shorted panel, a battery taken off, and a per-run table of
 * the true maximum. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "solar.h"

#define NCELL       18
#define VT_STR      (NCELL * 1.3 * 0.0257)
#define IPH_SUN     1.5
#define V_OC_SUN    10.8        /* one string of 18 cells */
#define V_BYPASS    0.5
#define C_IN        1000e-6
#define L_BUCK      100e-6
#define R_L         0.05
#define C_OUT       470e-6      /* assumed: output capacitor, matters only with the battery off */
#define TAU_OPEN    0.005       /* assumed: how fast an unloaded output follows the input */
#define R_BLEED     1000.0      /* assumed: bleed at the output */
#define V_SHORTED   0.0
#define DT          20e-6
#define STEPS_MS    50

#define VP_RANGE    60.0
#define IP_RANGE    2.0
#define VB_RANGE    20.0

static double i0_dark(void) { return IPH_SUN / (exp(V_OC_SUN / VT_STR) - 1.0); }

static double I0, I0_MARGIN;

static void init(void)
{
    if(I0 > 0) return;
    I0 = i0_dark();
    I0_MARGIN = I0 * (1.0 - exp(-V_BYPASS / VT_STR));
}

static inline double str_volt(double I, double iph)
{
    double d = iph - I;
    if(d <= -I0_MARGIN) return -V_BYPASS;
    double arg = 1.0 + d / I0;
    if(arg < 1e-12) arg = 1e-12;
    return VT_STR * log(arg);
}

/* the panel as the converter sees it: cells, their temperature, the way down the mast */
typedef struct { int nstr; double kt, rc; } Panel;

static inline double panel_v(double I, double g, double f, const Panel *a)
{
    double iph = g * IPH_SUN, v = 0.0;
    for(int j = 0; j < a->nstr; j++) v += str_volt(I, iph * (j == a->nstr - 1 ? f : 1.0));
    return a->kt * v - a->rc * I;
}

static double dv_di(double I, double g, double f, const Panel *a)
{
    double iph = g * IPH_SUN, s = 0.0;
    for(int j = 0; j < a->nstr; j++)
    {
        double d = iph * (j == a->nstr - 1 ? f : 1.0) - I;
        if(d > -I0_MARGIN) s += -VT_STR / (d + I0);
    }
    return a->kt * s - a->rc;
}

static double solve_current(double vp, double g, double f, const Panel *a, double warm)
{
    double lo = -50.0, hi = g * IPH_SUN + 1e-7, I = warm;
    if(!(I > lo && I < hi)) I = 0.5 * hi;
    for(int it = 0; it < 60; it++)
    {
        double V = panel_v(I, g, f, a);
        if(fabs(V - vp) < 1e-7) return I;
        if(V > vp) lo = I; else hi = I;
        double s = dv_di(I, g, f, a), nxt;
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

double hc_current(double vp, double g, double f, int nstr)
{
    init();
    Panel a = { nstr, 1.0, 0.0 };
    return solve_current(vp, g, f, &a, 0.5 * g * IPH_SUN);
}

double hc_voc(double g, double f, int nstr)
{
    init();
    Panel a = { nstr, 1.0, 0.0 };
    return panel_v(0.0, g, f, &a);
}

/* the true maximum: a scan over the current, then golden section around the best point */
static double mpp(double g, double f, const Panel *pn, double *vbest)
{
    double imax = g * IPH_SUN;
    int N = 192, best_k = 1;
    double best_p = 0.0, best_v = 0.0;
    for(int k = 1; k < N; k++)
    {
        double I = imax * k / N, V = panel_v(I, g, f, pn), P = I * V;
        if(P > best_p) { best_p = P; best_k = k; best_v = V; }
    }
    double a = imax * (best_k - 1) / N, b = imax * (best_k + 1) / N;
    const double phi = 0.6180339887498949;
    double c = b - phi * (b - a), d = a + phi * (b - a);
    double fc = c * panel_v(c, g, f, pn), fd = d * panel_v(d, g, f, pn);
    for(int it = 0; it < 40; it++)
    {
        if(fc < fd) { a = c; c = d; fc = fd; d = a + phi * (b - a); fd = d * panel_v(d, g, f, pn); }
        else { b = d; d = c; fd = fc; c = b - phi * (b - a); fc = c * panel_v(c, g, f, pn); }
    }
    double p = 0.5 * (fc + fd);
    if(p > best_p) { best_p = p; best_v = panel_v(0.5 * (c + d), g, f, pn); }
    if(vbest) *vbest = best_v;
    return best_p;
}

double hc_pmax(double g, double f, int nstr)
{
    Panel a = { nstr, 1.0, 0.0 };
    init();
    return mpp(g < 0 ? 0 : g, f, &a, NULL);
}

void hc_mpp(double g, double f, int nstr, double kt, double rc, double *v, double *p)
{
    Panel a = { nstr, kt, rc };
    init();
    *p = mpp(g, f, &a, v);
}

/* table of the maximum over the light for one panel and shade factor, cached */
#define G_MIN 0.15
#define NG 171
#define NCACHE 32
typedef struct { Panel a; double f; double p[NG]; } Tab;
static Tab cache[NCACHE];
static int ncache, nextslot;

static const double *table(const Plan *pl, double f)
{
    for(int i = 0; i < ncache; i++)
        if(cache[i].a.nstr == pl->nstr && cache[i].a.kt == pl->kt && cache[i].a.rc == pl->rc && cache[i].f == f)
            return cache[i].p;
    int s = nextslot;
    nextslot = (nextslot + 1) % NCACHE;
    if(ncache < NCACHE) ncache++;
    cache[s].a = (Panel){ pl->nstr, pl->kt, pl->rc };
    cache[s].f = f;
    for(int i = 0; i < NG; i++)
        cache[s].p[i] = mpp(G_MIN + (1.0 - G_MIN) * i / (NG - 1), f, &cache[s].a, NULL);
    return cache[s].p;
}

static inline double interp(const double *t, double g)
{
    double x = (g - G_MIN) / (1.0 - G_MIN) * (NG - 1);
    if(x <= 0) return t[0];
    if(x >= NG - 1) return t[NG - 1];
    int i = (int)x;
    return t[i] + (t[i + 1] - t[i]) * (x - i);
}

static double sky_g(const Plan *p, double t, int *hint)
{
    int i = *hint;
    while(i + 1 < p->nsky && t >= p->sky_t[i + 1]) i++;
    *hint = i;
    double g;
    if(i + 1 < p->nsky && p->sky_t[i + 1] > p->sky_t[i])
        g = p->sky_g[i] + (p->sky_g[i + 1] - p->sky_g[i]) * (t - p->sky_t[i]) / (p->sky_t[i + 1] - p->sky_t[i]);
    else g = p->sky_g[i];
    return g < G_MIN ? G_MIN : (g > 1.0 ? 1.0 : g);
}

static double shade(const Plan *p, double t)
{
    for(int j = 0; j < p->nsh; j++)
        if(t >= p->sh_t0[j] && t < p->sh_t1[j]) return p->sh_f[j];
    return 1.0;
}

/* The ideal charger: takes the maximum, or what holds 14.4 V. Its own charge state, so the
 * firmware under test cannot move the cuts. soft: the maximum would lift the battery above
 * 14.2 V (no harvest judged); hard: above 14.5 V (the charger is clearly voltage limited). */
void hc_ideal(const Plan *p, uint8_t *soft, uint8_t *hard, float *voc)
{
    init();
    const double *tab[MAXSHADOW + 1];
    tab[MAXSHADOW] = table(p, 1.0);
    for(int j = 0; j < p->nsh; j++) tab[j] = table(p, p->sh_f[j]);
    double q = 0.0;
    int hint = 0;
    for(int b = 0; b < NBINS; b++)
    {
        double t = (b + 0.5) * BIN_MS * 0.001, g = sky_g(p, t, &hint);
        const double *tb = tab[MAXSHADOW];
        for(int j = 0; j < p->nsh; j++)
            if(t >= p->sh_t0[j] && t < p->sh_t1[j]) { tb = tab[j]; break; }
        double pm = interp(tb, g);
        double v0 = p->v0 + p->kv * q;
        /* current at the maximum: i (v0 + r i) = P */
        double r = p->rbat;
        double imax = (-v0 + sqrt(v0 * v0 + 4 * r * pm)) / (2 * r);
        double lift = v0 + r * imax;
        if(voc) voc[b] = (float)v0;
        soft[b] = lift > 14.2;
        hard[b] = lift > 14.5;
        double icv = (HC_V_LIM_MV * 0.001 - v0) / r;
        double i = imax < icv ? imax : (icv > 0 ? icv : 0);
        q += i * BIN_MS * 0.001;
    }
}

/* ---- sensing ------------------------------------------------------------------------- */
typedef struct { uint64_t s; int have; double spare; } Rng;
static inline uint64_t rng_u64(Rng *r)
{
    uint64_t z = (r->s += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}
static inline double rng_u(Rng *r) { return (double)(rng_u64(r) >> 11) * (1.0 / 9007199254740992.0); }
static inline double rng_gauss(Rng *r)
{
    if(r->have) { r->have = 0; return r->spare; }
    double u1 = rng_u(r);
    if(u1 < 1e-15) u1 = 1e-15;
    double u2 = rng_u(r), mag = sqrt(-2.0 * log(u1)), a = 6.28318530717958647692 * u2;
    r->spare = mag * sin(a);
    r->have = 1;
    return mag * cos(a);
}
static inline int quant(double val, double range, Rng *r)
{
    int c = (int)floor(val * (4095.0 / range) + 2.0 * rng_gauss(r) + 0.5);
    return c < 0 ? 0 : (c > 4095 ? 4095 : c);
}

/* ---- one run ------------------------------------------------------------------------- */
void hc_run(const Plan *p, const Cfg *c, RunLog *log)
{
    init();
    memset(log, 0, sizeof(*log));
    const double *tab[MAXSHADOW + 1];
    tab[MAXSHADOW] = table(p, 1.0);
    for(int j = 0; j < p->nsh; j++) tab[j] = table(p, p->sh_f[j]);
    hc_ideal(p, log->soft, log->hard, NULL);

    const Panel a = { p->nstr, p->kt, p->rc };
    int hint = 0, ghint = 0;
    double g = sky_g(p, 0.0, &ghint), f = shade(p, 0.0);
    double vp = panel_v(0.0, g, f, &a), il = 0.0, q = 0.0, vout = p->v0;
    double ip = solve_current(vp, g, f, &a, 0.5 * g * IPH_SUN);
    double v_ref = vp, g_ref = g, f_ref = f, G_ref = 0.0;
    Rng rng = { p->noise_seed ? p->noise_seed : 12345, 0, 0 };
    Fw *fw = fw_new(c);
    Board bd;
    memset(&bd, 0, sizeof(bd));
    int dl_duty[64], dl_en[64];
    memset(dl_duty, 0, sizeof(dl_duty));
    memset(dl_en, 0, sizeof(dl_en));
    int delay = c->write_delay_ms < 63 ? c->write_delay_ms : 63;
    int last_en = -1, last_dz = -1;
    long steps = 0;
    for(int k = 0; k < RUN_MS; k++)
    {
        double t0 = k * 0.001;
        double tm = t0 + 0.0005;
        int shorted = p->fault == FAULT_SHORT && tm >= p->f_t0 && tm < p->f_t1;
        int batoff = p->fault == FAULT_BATOFF && tm >= p->f_t0 && tm < p->f_t1;
        double vb_true = batoff ? vout : p->v0 + p->kv * q + p->rbat * il;

        bd.now_ms = k;
        bd.raw_vp = quant(vp, VP_RANGE, &rng);
        bd.raw_ip = quant(ip, IP_RANGE, &rng);
        bd.raw_vb = quant(vb_true, VB_RANGE, &rng);
        fw_tick(fw, &bd);
        int duty = bd.duty < 0 ? 0 : (bd.duty > DUTY_MAX ? DUTY_MAX : bd.duty);
        int en = bd.enable != 0;
        dl_duty[k % 64] = duty;
        dl_en[k % 64] = en;
        duty = k >= delay ? dl_duty[(k - delay) % 64] : 0;
        en = k >= delay ? dl_en[(k - delay) % 64] : 0;
        if(en != last_en || (duty == 0) != last_dz)
        {
            if(log->nout < MAXOUT)
            {
                log->out_ms[log->nout] = k;
                log->out_en[log->nout] = en;
                log->out_dz[log->nout] = duty == 0;
                log->nout++;
            }
            else log->overflow = 1;
            last_en = en;
            last_dz = duty == 0;
        }

        double gm = sky_g(p, tm, &hint);
        const double *tb = tab[MAXSHADOW];
        for(int j = 0; j < p->nsh; j++)
            if(tm >= p->sh_t0[j] && tm < p->sh_t1[j]) { tb = tab[j]; break; }
        double pm = interp(tb, gm);

        double dd = duty * 0.001, e_ms = 0.0;
        for(int s = 0; s < STEPS_MS; s++)
        {
            double t = t0 + s * DT;
            g = sky_g(p, t, &ghint);
            f = shade(p, t);
            if(!en) il = 0.0;
            if(shorted)
            {
                vp = V_SHORTED;
                ip = g * IPH_SUN * (f < 1.0 ? f : 1.0);
                v_ref = -1.0;
            }
            else if((steps % 50) == 0 || fabs(vp - v_ref) > 0.7 || fabs(g - g_ref) > 0.0005 || f != f_ref)
            {
                ip = solve_current(vp, g, f, &a, ip);
                v_ref = vp; g_ref = g; f_ref = f;
                double ds = dv_di(ip, g, f, &a);
                G_ref = (ds < -1e-12) ? 1.0 / ds : 0.0;
            }
            double p_old = vp * ip;
            double vb_now = batoff ? vout : p->v0 + p->kv * q + p->rbat * il;
            if(en)
            {
                double di = (dd * vp - (p->v0 + p->kv * q) - (p->rbat + R_L) * il) / L_BUCK;
                if(batoff) il = 0.0;
                else il += DT * di;
                if(il < 0.0) il = 0.0;
            }
            double vp_new = shorted ? V_SHORTED : vp + DT * (ip - (en ? dd : 0.0) * il) / C_IN;
            if(vp_new < 0.0) vp_new = 0.0;
            if(vp_new > VP_RANGE) vp_new = VP_RANGE;
            double ip_new = shorted ? ip : ip + G_ref * (vp_new - vp);
            e_ms += 0.5 * (p_old + vp_new * ip_new) * DT;
            if(batoff)
            {
                /* a buck with a diode and nothing to take its current: the output is
                 * charged up to the panel's voltage as long as the switch runs */
                if(en && dd > 0 && vp > vout) vout += DT * (vp - vout) / TAU_OPEN;
                else vout -= DT * vout / (R_BLEED * C_OUT);
            }
            else
            {
                q += il * DT;
                vout = p->v0 + p->kv * q + p->rbat * il;
            }
            log->vb[k / BIN_MS] += (float)(vb_now / (BIN_MS * STEPS_MS));
            vp = vp_new;
            ip = ip_new;
            steps++;
        }
        log->e_panel[k / BIN_MS] += (float)e_ms;
        log->e_mpp[k / BIN_MS] += (float)(pm * 0.001);
    }
    fw_free(fw);
}
