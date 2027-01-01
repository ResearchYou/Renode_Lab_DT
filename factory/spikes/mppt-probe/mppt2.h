#ifndef MPPT2_H
#define MPPT2_H

#include <stdint.h>

#define MAXSKY 64
#define MAXMAST 8
#define MAXEDGE 16
#define MAXWIN 48

typedef struct {
    int level;
    int nstr;                 /* series strings of 18 cells: S=2 (or 3), L=4 */
    double voc, q0;
    int nsky;
    double sky_t[MAXSKY], sky_g[MAXSKY];
    int nmast;
    double mast_t0[MAXMAST], mast_t1[MAXMAST], mast_f[MAXMAST];
    int nedge;
    double edge_t0[MAXEDGE], edge_t1[MAXEDGE];
    uint64_t seed;
    double q_init;
    int has_q_init;
} Draw;

typedef struct {
    int kind;
    int step;          /* duty counts (1/1000) for P&O / fixed duty */
    int period_ms, settle_ms, avg_n;
    int sweep_mode;    /* 0 none, 1 periodic, 2 triggered (+fallback), 3 once at start */
    double sweep_period_ms;
    int sweep_step, sweep_settle_ms, sweep_avg;
    int sweep_lo;      /* first duty count of a sweep */
    int sweep_endlast; /* end at last point instead of best */
    int battery_mode;  /* 0 unconstrained, 1 CV/CC reference, 2 naive stop at 14.4 V */
    int vstep_mv;      /* P&O on voltage outer step, mV */
    double vref_frac;  /* fixed share of Voc */
    int nowrap;        /* never turns round at duty end */
    int exact;
    double react_s;
    uint64_t noise_seed;
    /* padding to keep layout simple */
} Cfg;

#define NREACT 4
/* react values 0.5, 1, 2, 3 s */
typedef struct {
    double lost;
    double harvest[NREACT];       /* smallest window harvest per REACT */
    int worst_win[NREACT], nwin;
    double worst_t0[NREACT], worst_t1[NREACT];
    double worst_light[NREACT], worst_possible_W[NREACT];
    int worst_duty_start[NREACT], worst_duty_end[NREACT];
    double worst_duty_mean[NREACT];
    double worst_track_J[NREACT], worst_ideal_J[NREACT];
    double e_track_all, e_ideal_all;
    double e_sweep, ideal_sweep_s, sweep_time;
    double max_vbat, min_vbat, max_ibat;
    int sweeps;
    double final_q, final_vb, final_vp, final_il;
    int final_duty, last_best_duty;
    long steps;
} Result;

enum {
    K_REF = 0, K_INC, K_PNOV, K_FIXED, K_VOCFRAC, K_NOWRAP, K_VOCFRAC5
};

typedef struct {
    const Cfg *cfg;
    int duty, dir, vdir;
    int have_prev, have_ever;
    double sum_v, sum_i, sum_p;
    int nsum, cyc_cnt;
    double p_last, v_last, i_last;
    double prev_p, prev_v, prev_i;
    double vref, vfilt, duty_f;
    double voc_sum;
    int voc_n, voc_done;
    int sweeping, sweep_idx, sweep_t, sweep_best_duty;
    double sweep_best_p, sweep_sum, sweep_start_ms, sweep_best_vp;
    int sweep_acc;
    double next_sweep_ms, last_sweep_ms, p_ema;
    int pending, steady; double p_before;
    int ema_have;
    int cv_limited;
    int sweep_count;
    double next_voc_ms, hold_until_ms;
} Tracker;

void init_tables(void);
double panel_current_exact(double vp, double g, double f, int nstr);
double panel_voc(double g, double f, int nstr);
double panel_pmax(double g, double f, int nstr);
double pmax_lookup(double g, double f, int nstr);

void tracker_reset(Tracker *t, const Cfg *c, const Draw *d);
int tracker_tick(Tracker *t, const Cfg *c, double t_ms, double vp, double ip, double vb, double g_meas);

void sim_run(const Draw *d, const Cfg *c, Result *r);

#endif
