/* trackers2.c: right designs and natural mistakes of the HelioCharge second
 * probe. Called every 1 ms; sees only quantized noisy panel V (60 V range),
 * panel I (2 A) and battery V (20 V). */
#include <math.h>
#include <string.h>
#include "mppt2.h"

static inline int clampi(int x, int lo, int hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

static inline int is_sweeper(int kind)
{
    return kind == K_REF || kind == K_INC || kind == K_PNOV || kind == K_NOWRAP;
}

void tracker_reset(Tracker *t, const Cfg *c, const Draw *d)
{
    (void)d;
    memset(t, 0, sizeof(*t));
    t->cfg = c;
    t->duty = (c->kind == K_FIXED) ? clampi(c->step, 0, 950) : 500;
    t->duty_f = t->duty;
    t->dir = 1;
    t->vdir = 1;
    t->vref = 26.0;
    t->vfilt = -1.0;
    t->prev_p = -1.0;
    t->p_ema = 0.0;
    t->sweep_best_p = -1.0;
    t->sweep_best_duty = 500;
    t->next_sweep_ms = (c->sweep_mode == 1 || c->sweep_mode == 2 || c->sweep_mode == 4) ? c->sweep_period_ms : 0.0;
    t->last_sweep_ms = -1e9;
    t->next_voc_ms = 0.0;
    if(c->kind == K_PNOV) t->vref = 28.0;
    if(c->kind == K_INC) t->duty = 500;
}

static void start_sweep(Tracker *t, const Cfg *c, double t_ms)
{
    t->sweeping = 1;
    t->sweep_idx = 0;
    t->sweep_best_p = -1.0;
    t->sweep_best_duty = t->duty;
    t->sweep_sum = 0.0;
    t->sweep_t = 0;
    t->sweep_start_ms = t_ms;
    t->sweep_count++;
    t->duty = clampi(c->sweep_lo, 0, 950);
    t->duty_f = t->duty;
    t->sweep_acc = 0;
}

static int sweep_tick(Tracker *t, const Cfg *c, double t_ms, double vp, double ip)
{
    int elapsed = (int)(t_ms - t->sweep_start_ms + 0.5);
    int settle = c->sweep_settle_ms + (t->sweep_idx == 0 ? 33 : 0);
    if(elapsed >= settle && t->sweep_acc < c->sweep_avg)
    {
        t->sweep_sum += vp * ip;
        t->sweep_acc++;
    }
    if(elapsed >= settle + c->sweep_avg)
    {
        double p = t->sweep_acc > 0 ? t->sweep_sum / t->sweep_acc : -1.0;
        if(p > t->sweep_best_p)
        {
            t->sweep_best_p = p;
            t->sweep_best_duty = clampi(c->sweep_lo + t->sweep_idx * c->sweep_step, 0, 950);
            t->sweep_best_vp = vp;
        }
        t->sweep_idx++;
        int max_idx = (950 - c->sweep_lo) / (c->sweep_step > 0 ? c->sweep_step : 10);
        if(t->sweep_idx > max_idx)
        {
            t->sweeping = 0;
            if(c->sweep_endlast)
                t->duty = clampi(c->sweep_lo + max_idx * c->sweep_step, 0, 950);
            else
                t->duty = clampi(t->sweep_best_duty, 0, 950);
            t->duty_f = t->duty;
            t->last_sweep_ms = t_ms;
            t->hold_until_ms = t_ms + 80.0;
            t->next_sweep_ms = t_ms + c->sweep_period_ms;
            t->have_prev = 0;
            t->have_ever = 0;
            t->prev_p = -1.0;
            t->nsum = 0;
            t->sum_v = t->sum_i = t->sum_p = 0.0;   /* or the next mean counts the old sum again */
            t->cyc_cnt = 0;
            t->ema_have = 0;
            if(c->kind == K_PNOV)
            {
                t->vref = t->sweep_best_vp;
                if(t->vref < 8.0) t->vref = 8.0;
                if(t->vref > 45.0) t->vref = 45.0;
                t->vfilt = -1.0;
                t->vdir = 1;
                t->duty_f = t->duty;
            }
            return t->duty;
        }
        t->duty = clampi(c->sweep_lo + t->sweep_idx * c->sweep_step, 0, 950);
        t->duty_f = t->duty;
        t->sweep_start_ms = t_ms;
        t->sweep_sum = 0.0;
        t->sweep_acc = 0;
    }
    return t->duty;
}

int tracker_tick(Tracker *t, const Cfg *c, double t_ms, double vp, double ip, double vb, double g_meas)
{
    (void)g_meas;
    int k = (int)(t_ms + 0.5);
    int kind = c->kind;
    double ib_est = (vb > 1.0) ? vp * ip / vb : 0.0;

    if(c->battery_mode == 2)
    {
        if(vb >= 14.4) return t->duty;
    }
    if(c->battery_mode == 1)
    {
        if(vb >= 14.36 || ib_est >= 2.45)
        {
            if(!t->cv_limited)
            {
                t->cv_limited = 1;
                t->have_prev = 0;
                t->have_ever = 0;
                t->nsum = 0;
                t->cyc_cnt = 0;
            }
            double over_v = vb - 14.36; if(over_v < 0) over_v = 0;
            double over_i = ib_est - 2.45; if(over_i < 0) over_i = 0;
            double dec = over_v * 200.0 + over_i * 30.0 + 0.3;
            t->duty_f -= dec;
            if(t->duty_f < 0) t->duty_f = 0;
            t->duty = clampi((int)(t->duty_f + 0.5), 0, 950);
            return t->duty;
        }
        if(t->cv_limited)
        {
            if(vb < 14.33 && ib_est < 2.35)
            {
                t->cv_limited = 0;
                t->have_prev = 0;
                t->dir = 1;
                t->prev_p = -1.0;
            }
            else return t->duty;
        }
    }

    if(kind == K_FIXED) return t->duty;

    if(kind == K_VOCFRAC || kind == K_VOCFRAC5)
    {
        if(kind == K_VOCFRAC5 && t->voc_done && t_ms >= t->next_voc_ms)
        {
            t->voc_done = 0;
            t->voc_sum = 0.0;
            t->voc_n = 0;
        }
        if(!t->voc_done)
        {
            t->voc_sum += vp;
            t->voc_n++;
            if(t->voc_n < 30)
            {
                t->duty = 0;
                t->duty_f = 0;
                return 0;
            }
            double voc = t->voc_sum / 30.0;
            t->vref = c->vref_frac * voc;
            if(t->vref < 5.0) t->vref = 5.0;
            if(t->vref > 45.0) t->vref = 45.0;
            t->voc_done = 1;
            t->vfilt = -1.0;
            t->duty_f = 300.0;
            if(kind == K_VOCFRAC5) t->next_voc_ms = t_ms + 5000.0;
        }
    }

    if(t->sweeping) return sweep_tick(t, c, t_ms, vp, ip);
    if((c->sweep_mode == 1 || c->sweep_mode == 2 || c->sweep_mode == 4) && t_ms >= t->next_sweep_ms)
    {
        start_sweep(t, c, t_ms);
        return t->duty;
    }
    if((c->sweep_mode == 3 || c->sweep_mode == 2 || c->sweep_mode == 4) && k == 0 && t->sweep_count == 0)
    {
        start_sweep(t, c, t_ms);
        return t->duty;
    }
    if(t_ms < t->hold_until_ms) return t->duty;

    int P = c->period_ms > 0 ? c->period_ms : 30;
    int S = c->settle_ms;
    if(S < 0) S = 0;
    if(S > P - 1) S = P > 1 ? P - 1 : 0;
    int A = c->avg_n > 0 ? c->avg_n : 1;
    if(A > P - S) A = P - S;
    if(A < 1) A = 1;
    int cyc = k % P;

    if(kind == K_PNOV || kind == K_VOCFRAC || kind == K_VOCFRAC5)
    {
        if(t->vfilt < 0.0) t->vfilt = vp;
        t->vfilt += 0.25 * (vp - t->vfilt);
        double err = t->vfilt - t->vref;
        t->duty_f += 2.0 * err;
        if(t->duty_f < 0.0) t->duty_f = 0.0;
        if(t->duty_f > 950.0) t->duty_f = 950.0;
        t->duty = clampi((int)(t->duty_f + 0.5), 0, 950);
        if(kind == K_PNOV)
        {
            if(cyc == 0)
            {
                if(t->have_prev)
                {
                    if(!(t->p_last > t->prev_p)) t->vdir = -t->vdir;
                    double nv = t->vref + t->vdir * (c->vstep_mv * 0.001);
                    if(nv < 8.0 || nv > 45.0)
                    {
                        t->vdir = -t->vdir;
                        nv = t->vref + t->vdir * (c->vstep_mv * 0.001);
                    }
                    if(nv < 8.0) nv = 8.0;
                    if(nv > 45.0) nv = 45.0;
                    t->vref = nv;
                    t->prev_p = t->p_last;
                }
                else t->prev_p = -1.0;
                t->sum_v = t->sum_i = t->sum_p = 0.0;
                t->nsum = 0;
            }
            if(cyc >= S && cyc < S + A && t->nsum < A)
            {
                t->sum_v += vp;
                t->sum_i += ip;
                t->sum_p += vp * ip;
                t->nsum++;
            }
            if(cyc == P - 1)
            {
                if(t->nsum > 0)
                {
                    t->p_last = t->sum_p / t->nsum;
                    t->v_last = t->sum_v / t->nsum;
                    t->i_last = t->sum_i / t->nsum;
                }
                t->have_prev = 1;
                t->have_ever = 1;
                if((c->sweep_mode == 2 || c->sweep_mode == 4) && is_sweeper(kind))
                {
                    if(!t->ema_have) { t->p_ema = t->p_last; t->ema_have = 1; }
                    else
                    {
                        double rel = fabs(t->p_last - t->p_ema) / (t->p_ema > 1.0 ? t->p_ema : 1.0);
                        if(c->sweep_mode == 4)
                        {
                            if(rel > 0.15) { t->pending = 1; }
                            double sd = fabs(t->p_last - t->p_before) / (t->p_before > 1.0 ? t->p_before : 1.0);
                            t->steady = sd < 0.05 ? t->steady + 1 : 0;
                            t->p_before = t->p_last;
                            if(t->pending && t->steady >= 3) { t->pending = 0; t->steady = 0; start_sweep(t, c, t_ms); return t->duty; }
                        }
                        else if(rel > 0.15 && (t_ms - t->last_sweep_ms) > 100.0 && !t->cv_limited)
                        {
                            start_sweep(t, c, t_ms);
                            return t->duty;
                        }
                        t->p_ema += 0.1 * (t->p_last - t->p_ema);
                    }
                }
            }
        }
        return t->duty;
    }

    if(cyc == 0)
    {
        if(t->have_prev)
        {
            if(kind == K_INC)
            {
                double dV = t->v_last - t->prev_v;
                double dI = t->i_last - t->prev_i;
                int move;
                if(fabs(dV) < 0.04)
                    move = (t->p_last > t->prev_p) ? t->dir : -t->dir;
                else
                {
                    double cond = dI / dV + t->i_last / (t->v_last > 0.5 ? t->v_last : 0.5);
                    if(cond > 0.0) move = -1;
                    else if(cond < 0.0) move = 1;
                    else move = t->dir;
                }
                int nd = t->duty + move * c->step;
                if(nd < 0 || nd > 950)
                {
                    if(c->nowrap) { nd = clampi(nd, 0, 950); }
                    else { move = -move; nd = clampi(t->duty + move * c->step, 0, 950); }
                }
                t->duty = nd;
                t->dir = move;
                t->prev_v = t->v_last;
                t->prev_i = t->i_last;
                t->prev_p = t->p_last;
            }
            else
            {
                if(!(t->p_last > t->prev_p)) t->dir = -t->dir;
                int nd = t->duty + t->dir * c->step;
                if(nd < 0 || nd > 950)
                {
                    if(c->nowrap || kind == K_NOWRAP) nd = clampi(nd, 0, 950);
                    else
                    {
                        t->dir = -t->dir;
                        nd = clampi(t->duty + t->dir * c->step, 0, 950);
                    }
                }
                t->duty = nd;
                t->prev_p = t->p_last;
            }
            t->duty_f = t->duty;
        }
        else t->prev_p = -1.0;
        t->sum_v = t->sum_i = t->sum_p = 0.0;
        t->nsum = 0;
    }
    if(cyc >= S && cyc < S + A && t->nsum < A)
    {
        t->sum_v += vp;
        t->sum_i += ip;
        t->sum_p += vp * ip;
        t->nsum++;
    }
    if(cyc == P - 1)
    {
        if(t->nsum > 0)
        {
            t->p_last = t->sum_p / t->nsum;
            t->v_last = t->sum_v / t->nsum;
            t->i_last = t->sum_i / t->nsum;
        }
        if(kind == K_INC && !t->have_ever) { t->prev_v = t->v_last; t->prev_i = t->i_last; }
        t->have_prev = 1;
        t->have_ever = 1;
        if((c->sweep_mode == 2 || c->sweep_mode == 4) && is_sweeper(kind))
        {
            if(!t->ema_have) { t->p_ema = t->p_last; t->ema_have = 1; }
            else
            {
                double rel = fabs(t->p_last - t->p_ema) / (t->p_ema > 1.0 ? t->p_ema : 1.0);
                if(c->sweep_mode == 4)
                        {
                            if(rel > 0.15) { t->pending = 1; }
                            double sd = fabs(t->p_last - t->p_before) / (t->p_before > 1.0 ? t->p_before : 1.0);
                            t->steady = sd < 0.05 ? t->steady + 1 : 0;
                            t->p_before = t->p_last;
                            if(t->pending && t->steady >= 3) { t->pending = 0; t->steady = 0; start_sweep(t, c, t_ms); return t->duty; }
                        }
                        else if(rel > 0.15 && (t_ms - t->last_sweep_ms) > 100.0 && !t->cv_limited)
                {
                    start_sweep(t, c, t_ms);
                    return t->duty;
                }
                t->p_ema += 0.1 * (t->p_last - t->p_ema);
            }
        }
    }
    return t->duty;
}
