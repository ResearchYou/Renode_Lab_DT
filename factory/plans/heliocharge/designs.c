/* designs.c: the student's side of the HelioCharge host model: the pure functions and
 * every design (reference, accepted alternatives, mutants, red team) as one firmware
 * with settings. It sees the Board only and is called once a millisecond.
 *
 * The trackers, the sweep and its two triggers start from
 * factory/spikes/mppt-probe/trackers2.c; protection and the voltage ceiling are new. */
#include <stdlib.h>
#include <string.h>
#include "solar.h"

/* ---- pure functions --------------------------------------------------------------- */
int hc_counts_to_mv(int raw, int full_mv, int variant)
{
    if(variant == P_TRUNCATE) return (int)((int64_t)raw * full_mv / 4095);
    if(variant == P_DIV4096) return (raw * full_mv + 2048) / 4096;
    return (raw * full_mv + 2047) / 4095;
}

int hc_power_mw(int mv, int ma, int variant)
{
    if(variant == P_TRUNCATE) return (int)((uint32_t)mv * (uint32_t)ma / 1000u);
    return (int)(((uint32_t)mv * (uint32_t)ma + 500u) / 1000u);
}

int hc_mean_power_mw(const int *mv, const int *ma, int n, int variant)
{
    if(n <= 0) return 0;
    uint32_t sum = 0;
    if(variant == P_MEAN_OVERFLOW)
    {
        for(int i = 0; i < n; i++) sum += (uint32_t)mv[i] * (uint32_t)ma[i];    /* microwatts */
        return (int)((sum / (uint32_t)n + 500u) / 1000u);
    }
    for(int i = 0; i < n; i++) sum += (uint32_t)hc_power_mw(mv[i], ma[i], variant);
    return (int)((sum + (uint32_t)n / 2u) / (uint32_t)n);
}

static int turn_or_clamp(int duty, int *dir, int step, int variant)
{
    int nd = duty + *dir * step;
    if(variant == P_STEP_NO_CLAMP) return nd;
    if(nd < 0 || nd > DUTY_MAX)
    {
        *dir = -*dir;
        nd = duty + *dir * step;
    }
    return nd < 0 ? 0 : (nd > DUTY_MAX ? DUTY_MAX : nd);
}

int hc_po_step(int p_prev, int p_now, int duty, int *dir, int step, int variant)
{
    if(!(p_now > p_prev)) *dir = -*dir;
    return turn_or_clamp(duty, dir, step, variant);
}

int hc_inc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step, int variant)
{
    int dv = v_now - v_prev, di = i_now - i_prev;
    if(abs(dv) < 40)
    {
        int pp = hc_power_mw(v_prev, i_prev, P_OK), pn = hc_power_mw(v_now, i_now, P_OK);
        if(!(pn > pp)) *dir = -*dir;
    }
    else
    {
        /* sign of dI/dV + I/V; above zero the panel is below its best voltage */
        int64_t s = (int64_t)di * v_now + (int64_t)i_now * dv;
        if(dv < 0) s = -s;
        if(s > 0) *dir = -1;        /* raise the panel voltage: less duty */
        else if(s < 0) *dir = 1;
    }
    return turn_or_clamp(duty, dir, step, variant);
}

int hc_charge_stage(int stage, int vbat_mv, int variant)
{
    if(stage == BULK) return vbat_mv >= HC_V_LIM_MV ? ABSORB : BULK;
    if(variant == P_STAGE_NO_HYST) return vbat_mv < HC_V_LIM_MV ? BULK : ABSORB;
    return vbat_mv < HC_V_BULK_MV ? BULK : ABSORB;
}

/* ---- the firmware ------------------------------------------------------------------ */
#define START_DUTY 500
#define MAXAVG 64
#define NTAB 60

struct Fw
{
    const Cfg *c;
    int duty, dir, enable, stage;
    int v[MAXAVG], i[MAXAVG], n;
    int have_prev, prev_p, prev_v, prev_i;
    int old_p, old_v, old_i;
    int t0_ms;                  /* start of the tracker's current cycle count */
    int hold_until;
    /* voltage loop */
    double vref, vfilt, duty_f;
    int pv_prev, vdir;
    /* fraction of the open voltage */
    int voc_n, voc_done, next_voc;
    long voc_sum;
    /* sweep */
    int sweeping, sw_idx, sw_start, sw_n, sw_best_duty, sw_first;
    int64_t sw_sum, sw_best;
    int sw_best_mv, next_sweep, last_sweep;
    double p_ema, p_before;
    int ema_have, pending, steady;
    /* protection */
    int fault, bad_n, good_since, fault_since;
    int latched, limited;
    /* fixed duty and table */
    int is_long;
    int tab_ma[NTAB], tab_duty[NTAB], ntab;
};

static void reset_tracker(Fw *f, int now)
{
    f->duty = START_DUTY;
    f->dir = 1;
    f->n = 0;
    f->have_prev = 0;
    f->t0_ms = now + 1;
    f->hold_until = now;
    f->vref = 28.0;
    f->vfilt = -1.0;
    f->duty_f = START_DUTY;
    f->vdir = 1;
    f->voc_done = 0;
    f->voc_n = 0;
    f->voc_sum = 0;
    f->sweeping = 0;
    f->ema_have = 0;
    f->pending = 0;
    f->steady = 0;
    f->last_sweep = -1000000;
    f->next_sweep = now + f->c->sweep_every_ms;
}

static void make_table(Fw *f)
{
    /* a duty for each panel current, learnt from the panel at 12.5 V of battery */
    int nstr = f->is_long ? 4 : 3;
    f->ntab = 0;
    for(int k = 0; k < NTAB; k++)
    {
        double g = 0.15 + 0.85 * k / (NTAB - 1), v, p;
        hc_mpp(g, 1.0, nstr, 1.05, 0.1 * f->c->tab_rc, &v, &p);
        f->tab_ma[f->ntab] = (int)(1000.0 * p / v);
        f->tab_duty[f->ntab] = (int)(1000.0 * (12.6 + 0.15 * p / 12.6) / v);
        f->ntab++;
    }
}

Fw *fw_new(const Cfg *c)
{
    Fw *f = calloc(1, sizeof(*f));
    f->c = c;
    f->good_since = -1;
    reset_tracker(f, -1);
    return f;
}

void fw_free(Fw *f) { free(f); }

static void start_sweep(Fw *f, int now)
{
    f->sweeping = 1;
    f->sw_idx = 0;
    f->sw_first = 1;
    f->sw_best = -1;
    f->sw_best_duty = f->duty;
    f->sw_sum = 0;
    f->sw_n = 0;
    f->sw_start = now;
    f->duty = f->c->sweep_lo;
}

static void sweep_tick(Fw *f, int now, int mv, int ma)
{
    const Cfg *c = f->c;
    int elapsed = now - f->sw_start;
    int settle = c->sweep_settle_ms + (f->sw_idx == 0 ? 33 : 0);
    if(elapsed >= settle && f->sw_n < c->sweep_avg)
    {
        f->sw_sum += hc_power_mw(mv, ma, c->pure);
        f->sw_n++;
    }
    if(elapsed < settle + c->sweep_avg) return;
    int64_t p = f->sw_n > 0 ? f->sw_sum / f->sw_n : -1;
    if(p > f->sw_best)
    {
        f->sw_best = p;
        f->sw_best_duty = f->duty;
        f->sw_best_mv = mv;
    }
    f->sw_idx++;
    int next = c->sweep_lo + f->sw_idx * c->sweep_step;
    if(next <= c->sweep_hi)
    {
        f->duty = next;
        f->sw_start = now;
        f->sw_sum = 0;
        f->sw_n = 0;
        return;
    }
    f->sweeping = 0;
    if(!c->sweep_endlast) f->duty = f->sw_best_duty;
    f->duty_f = f->duty;
    f->last_sweep = now;
    f->hold_until = now + 80;
    f->next_sweep = now + c->sweep_every_ms;
    f->have_prev = 0;
    f->n = 0;
    /* compare what comes with what the sweep found: a change in the middle of it counts */
    f->p_ema = (double)f->sw_best;
    f->p_before = f->p_ema;
    f->ema_have = 1;
    f->t0_ms = f->hold_until;
    f->vref = f->sw_best_mv * 0.001;
    f->vfilt = -1.0;
    f->vdir = 1;
}

static void look_for_trigger(Fw *f, int now, int p)
{
    const Cfg *c = f->c;
    if(c->sweep != SW_TRIG && c->sweep != SW_STEADY) return;
    if(!f->ema_have) { f->p_ema = p; f->p_before = p; f->ema_have = 1; return; }
    double rel = (p > f->p_ema ? p - f->p_ema : f->p_ema - p) / (f->p_ema > 1000.0 ? f->p_ema : 1000.0);
    if(c->sweep == SW_STEADY)
    {
        if(rel > c->trig_pct * 0.01) f->pending = 1;
        double sd = (p > f->p_before ? p - f->p_before : f->p_before - p) / (f->p_before > 1000.0 ? f->p_before : 1000.0);
        f->steady = sd < 0.05 ? f->steady + 1 : 0;
        f->p_before = p;
        if(f->pending && f->steady >= 3 && f->stage == BULK)
        {
            f->pending = 0;
            f->steady = 0;
            start_sweep(f, now);
            return;
        }
    }
    else if(rel > c->trig_pct * 0.01 && now - f->last_sweep > 100 && f->stage == BULK)
    {
        start_sweep(f, now);
        return;
    }
    /* a design that holds its duty compares with what the sweep found, so a slow drift counts too */
    if(c->track != T_HOLD) f->p_ema += 0.1 * (p - f->p_ema);
}

/* the voltage ceiling: how far to step back (duty counts), 0 = do not step up, -1 = free */
static int ceiling(Fw *f, int mv_b)
{
    const Cfg *c = f->c;
    f->stage = hc_charge_stage(f->stage, mv_b, c->pure);
    if(c->cv == CV_NONE) return -1;
    if(f->stage != ABSORB || mv_b <= HC_V_LIM_MV - 50) return -1;
    if(c->cv == CV_HOLD) return 0;
    if(mv_b < HC_V_LIM_MV) return 0;
    int d = (mv_b - (HC_V_LIM_MV - 50)) / 4;
    if(d > 60) d = 60;
    return c->cv == CV_SIGN ? -d - 1000 : d;
}

static void track(Fw *f, int now, int mv, int ma, int mv_b)
{
    const Cfg *c = f->c;
    int k = now - f->t0_ms;
    if(k < 0) return;
    int P = c->period_ms > 0 ? c->period_ms : 10;
    int S = c->settle_ms < P ? c->settle_ms : P - 1;
    int A = c->avg_n < 1 ? 1 : (c->avg_n > MAXAVG ? MAXAVG : c->avg_n);
    if(A > P - S) A = P - S;
    int cyc = k % P;

    if(c->track == T_PNOV || c->track == T_VOCFRAC)
    {
        double vp = mv * 0.001;
        if(f->vfilt < 0.0) f->vfilt = vp;
        f->vfilt += 0.25 * (vp - f->vfilt);
        f->duty_f += 2.0 * (f->vfilt - f->vref);
        if(f->duty_f < 0.0) f->duty_f = 0.0;
        if(f->duty_f > DUTY_MAX) f->duty_f = DUTY_MAX;
        f->duty = (int)(f->duty_f + 0.5);
    }
    if(cyc >= S && cyc < S + A && f->n < A)
    {
        f->v[f->n] = mv;
        f->i[f->n] = ma;
        f->n++;
    }
    if(cyc != P - 1 || f->n == 0) return;

    int64_t sv = 0, si = 0;
    for(int x = 0; x < f->n; x++) { sv += f->v[x]; si += f->i[x]; }
    int v = (int)((sv + f->n / 2) / f->n), i = (int)((si + f->n / 2) / f->n);
    int p = hc_mean_power_mw(f->v, f->i, f->n, c->pure);
    if(c->power_int16) p = (int16_t)p;
    if(c->track == T_CURRENT) p = i;
    f->n = 0;
    if(c->lag)
    {
        int tp = p, tv = v, ti = i;
        p = f->old_p; v = f->old_v; i = f->old_i;
        f->old_p = tp; f->old_v = tv; f->old_i = ti;
        if(v == 0) { p = tp; v = tv; i = ti; }
    }

    int back = ceiling(f, mv_b);
    if(back >= 0 || back < -1)
    {
        int d = back >= 0 ? back : -(back + 1000);
        f->duty = back >= 0 ? f->duty - d : f->duty + d;        /* CV_SIGN steps the wrong way */
        if(f->duty < 0) f->duty = 0;
        if(f->duty > DUTY_MAX) f->duty = DUTY_MAX;
        f->duty_f = f->duty;
        f->limited = 1;
        if(c->track == T_PNOV || c->track == T_VOCFRAC)
            f->vref = f->vfilt + (back >= 0 ? 0.08 : -0.08) * d;
    }
    else if(c->track == T_HOLD)
    {
        /* no tracker: what the last sweep found stays until the power changes or the battery lets go */
        if(f->limited && f->stage == BULK && c->sweep != SW_NONE) { f->limited = 0; start_sweep(f, now); return; }
    }
    else if(c->track == T_FIXED)
    {
        int want = f->is_long ? c->step_l : c->step;
        if(f->duty < want) f->duty += want - f->duty > 20 ? 20 : want - f->duty;
        else f->duty = want;
    }
    else if(c->track == T_TABLE)
    {
        int x = 0;
        while(x + 1 < f->ntab && f->tab_ma[x + 1] < i) x++;
        int want = (int)((int64_t)f->tab_duty[x] * mv_b / 12600);
        if(want > DUTY_MAX) want = DUTY_MAX;
        if(want > f->duty + 20) want = f->duty + 20;
        if(want < f->duty - 20) want = f->duty - 20;
        f->duty = want;
    }
    else if(c->track == T_PNOV)
    {
        if(f->have_prev)
        {
            if(!(p > f->prev_p) != (c->invert != 0)) f->vdir = -f->vdir;
            double nv = f->vref + f->vdir * (c->vstep_mv * 0.001);
            if(nv < 8.0 || nv > 45.0) { f->vdir = -f->vdir; nv = f->vref + f->vdir * (c->vstep_mv * 0.001); }
            f->vref = nv < 8.0 ? 8.0 : (nv > 45.0 ? 45.0 : nv);
        }
    }
    else if(c->track != T_VOCFRAC)
    {
        if(i < 15)              /* no current: the panel is open, ask for more */
        {
            f->dir = 1;
            f->duty += c->step;
        }
        else if(!f->have_prev) f->duty = f->duty + f->dir * c->step;
        else if(c->track == T_INC)
        {
            int d = f->dir;
            int nd = hc_inc_step(f->prev_v, f->prev_i, v, i, f->duty, &d, c->step, c->pure);
            if(c->invert) { d = -d; nd = f->duty + d * c->step; nd = nd < 0 ? 0 : (nd > DUTY_MAX ? DUTY_MAX : nd); }
            f->dir = d;
            f->duty = nd;
        }
        else
        {
            if(c->invert && f->have_prev) f->dir = -f->dir;
            f->duty = hc_po_step(f->prev_p, p, f->duty, &f->dir, c->step, c->pure);
        }
        if(c->pure != P_STEP_NO_CLAMP)
        {
            if(f->duty < 0) f->duty = 0;
            if(f->duty > DUTY_MAX) f->duty = DUTY_MAX;
        }
    }
    f->have_prev = 1;
    f->prev_p = p;
    f->prev_v = v;
    f->prev_i = i;
    look_for_trigger(f, now, p);
}

/* returns 1 while the converter has to stay off */
static int protect(Fw *f, int now, int mv, int mv_b)
{
    const Cfg *c = f->c;
    if(!c->protect) return 0;
    if(c->retry_ms > 0 && f->fault && now - f->fault_since >= c->retry_ms)
    {
        f->fault = 0;
        f->bad_n = 0;
        f->good_since = -1;
        f->enable = 1;
        reset_tracker(f, now);
        return 0;
    }
    if(now % (c->prot_period_ms > 0 ? c->prot_period_ms : 1) == 0)
    {
        int bad = ((c->protect & 1) && mv < 5000) || ((c->protect & 2) && (mv_b > 15000 || mv_b < 10000));
        if(!f->fault)
        {
            f->bad_n = bad ? f->bad_n + 1 : 0;
            if(f->bad_n >= (c->confirm_n > 0 ? c->confirm_n : 1))
            {
                f->fault = 1;
                f->fault_since = now;
                f->good_since = -1;
                f->sweeping = 0;
            }
        }
        else
        {
            if(bad) f->good_since = -1;
            else if(f->good_since < 0) f->good_since = now;
            if(c->restart_wait_ms >= 0 && f->good_since >= 0 && now - f->good_since >= c->restart_wait_ms)
            {
                f->fault = 0;
                f->bad_n = 0;
                f->enable = 1;
                reset_tracker(f, now);
                if(c->sweep != SW_NONE) start_sweep(f, now);
                return 0;
            }
        }
    }
    if(f->fault)
    {
        f->duty = 0;
        f->duty_f = 0;
        if(!c->duty_only) f->enable = 0;
    }
    return f->fault;
}

void fw_tick(Fw *f, Board *b)
{
    const Cfg *c = f->c;
    int now = b->now_ms;
    if(c->track == T_SILENT) return;
    int mv = hc_counts_to_mv(b->raw_vp, 60000, c->pure);
    int ma = hc_counts_to_mv(b->raw_ip, 2000, c->pure);
    int mv_b = hc_counts_to_mv(b->raw_vb, c->vb_full_mv, c->pure);

    if(now == 0)
    {
        f->enable = 1;
        f->is_long = mv > 37000;
        if(c->track == T_TABLE) make_table(f);
        if(c->sweep == SW_START || c->sweep == SW_TRIG || c->sweep == SW_STEADY) start_sweep(f, now);
    }
    if(!protect(f, now, mv, mv_b))
    {
        if(c->cv == CV_OFF_LATCH && mv_b >= HC_V_LIM_MV) f->latched = 1;
        if(c->cv == CV_OFF_LATCH && f->latched) f->enable = 0;
        if(c->cv == CV_ONOFF && now % 10 == 0) f->enable = mv_b < HC_V_LIM_MV;

        if(c->track == T_VOCFRAC && (!f->voc_done || (c->voc_every_ms > 0 && now >= f->next_voc)))
        {
            if(f->voc_done) { f->voc_done = 0; f->voc_n = 0; f->voc_sum = 0; }
            f->enable = 0;
            if(f->voc_n >= 20) f->voc_sum += mv;
            if(++f->voc_n >= 30)
            {
                f->vref = 0.01 * c->voc_pct * (f->voc_sum / 10.0) * 0.001;
                f->voc_done = 1;
                f->next_voc = now + c->voc_every_ms;
                f->enable = 1;
                f->vfilt = -1.0;
                f->duty_f = 300.0;
            }
            b->duty = 0;
            b->enable = f->enable;
            return;
        }

        if(f->sweeping) sweep_tick(f, now, mv, ma);
        else if((c->sweep == SW_PERIODIC || c->sweep == SW_TRIG || c->sweep == SW_STEADY) && now >= f->next_sweep && f->stage == BULK)
            start_sweep(f, now);
        else if(now >= f->hold_until) track(f, now, mv, ma, mv_b);
    }
    b->duty = f->duty;
    b->enable = f->enable;
    b->status = (uint32_t)(f->stage | (f->fault << 1) | (f->sweeping << 2));
}
