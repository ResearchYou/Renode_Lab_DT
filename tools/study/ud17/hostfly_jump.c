/*
 * Flies a whole firmware tree (hub.c included) against a C port of trusted/renode/QuadPlant.cs,
 * natively and without Renode: 10 ms a flight instead of 60 s.  Same draws, same noise stream,
 * same tick order and the same two log files, so the validator can judge the result.
 *
 *     hostfly SEED OUTDIR            write OUTDIR/plant.csv, events.log and uart.txt
 *     hostfly means FIRST COUNT      one line per seed: the six steady-window mean errors (mm)
 *
 * It does not model instruction time: every LOOP write is 2 us after its sample.  It is a tool
 * for limits, margins and predictions; the graded evidence is the Renode run.
 */
#include <math.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <ucontext.h>
#include <unistd.h>

#include "zephyr/irq.h"
#include "zephyr/kernel.h"
#include "health.h"

#define RUN_TICKS 60000
#define LOOP_LATENCY_US 2

/* ---- System.Random (the seeded generator .NET keeps for compatibility) ---- */
typedef struct { int32_t a[56]; int inext, inextp; } rng_t;

static void rng_seed(rng_t *r, int32_t seed)
{
    /* 32-bit wrap as in .NET: seeds above 161803398 start from a negative number. */
    int32_t mj = 161803398 - abs(seed), mk = 1;
    memset(r, 0, sizeof *r);
    r->a[55] = mj;
    for (int i = 1; i < 55; i++) {
        int ii = 21 * i % 55;
        r->a[ii] = mk;
        mk = (int32_t)((uint32_t)mj - (uint32_t)mk);
        if (mk < 0) mk += INT32_MAX;
        mj = r->a[ii];
    }
    for (int k = 0; k < 4; k++) {
        for (int i = 1; i < 56; i++) {
            r->a[i] = (int32_t)((uint32_t)r->a[i] - (uint32_t)r->a[1 + (i + 30) % 55]);
            if (r->a[i] < 0) r->a[i] += INT32_MAX;
        }
    }
    r->inext = 0;
    r->inextp = 21;
}

static double rng_next(rng_t *r)
{
    if (++r->inext >= 56) r->inext = 1;
    if (++r->inextp >= 56) r->inextp = 1;
    int32_t v = (int32_t)((uint32_t)r->a[r->inext] - (uint32_t)r->a[r->inextp]);
    if (v == INT32_MAX) v--;
    if (v < 0) v += INT32_MAX;
    r->a[r->inext] = v;
    return (double)v * (1.0 / INT32_MAX);
}

/* ---- plant state ---- */
static rng_t noise;
static bool have_spare;
static double spare;
static double bias, p0, gust, drop_mass, v0, mass_scale, stuck_offset, drift_max;
static bool fault_missing;
static int stuck_tick, missing_tick, hold_tick, gap_tick, burst_tick, burst_samples;
static rng_t extra;
static double z, vz, mass, wind, armed_s, thrust_n, motor[4], z_hist[RUN_TICKS + 1];
static uint32_t reg[4] = {1000, 1000, 1000, 1000};
static bool armed, brownout, stuck, missing;
static int tick;
static uint32_t stuck_val, baro_p, range_mm = UINT32_MAX, pending, setpoint, mode, motor_seq, last_loop;
static uint32_t imu_seq, baro_seq, range_seq, rc_seq;
static int32_t acc_z;
static int loop_lat = -1;
static FILE *csv, *events, *uart;

/* ---- ud17 study extensions ---- */
static int ud17_kind = -1;          /* -1 random, 0 stuck, 1 missing, 2 none */
static int ud17_disable_faults = 0;
static double ud17_jump_j = 0.0;    /* metres, 0 = off */
static int ud17_jump_enabled = 0;
static long long ud17_jump_tick = -1;
static int ud17_jump_sign = 1;
static rng_t ud17_jump_rng;
static long long ud17_stop_tick = RUN_TICKS;
static int ud17_mode = 0;           /* 0 legacy, 1 residual survey, 2 detector survey, 3 jump detect, 4 detector landing metrics */
static FILE *ud17_out = NULL;
static FILE *ud17_trace = NULL;
static void ud17_reset_cfg(void);
static char *ud17_cfg_path = NULL;

/* residual survey accumulators (10 phases) */
#define UD17_NPH 10
static const char *ud17_phase_names[UD17_NPH] = {
    "platform", "climb", "train", "hold", "buoy", "hold_after", "brownout", "recovery", "slow", "drift"
};
static long ud17_ph_n[UD17_NPH];
static double ud17_ph_sum[UD17_NPH], ud17_ph_sum2[UD17_NPH], ud17_ph_max[UD17_NPH];
static double ud17_ph_prod[UD17_NPH], ud17_ph_prev[UD17_NPH];
static int ud17_ph_have_prev[UD17_NPH];
static int ud17_sample_count = 0;
static double ud17_r_prev = 0.0;
static int ud17_have_r_prev = 0;

/* detector survey stats */
#define UD17_NMEAN 11
static const int ud17_nlist[UD17_NMEAN] = {4, 6, 8, 10, 12, 16, 20, 25, 30, 40, 50};
static double ud17_maxabs_single;
static double ud17_maxabs_mean[UD17_NMEAN];
static double ud17_max_run[51]; /* index N */
static double ud17_run_min[51];
static int ud17_run_sign, ud17_run_len;
static double ud17_ring[50]; static int ud17_ring_pos, ud17_ring_fill;
static double ud17_sum_n[UD17_NMEAN];
static double ud17_ring_r[50]; static int ud17_ring_r_pos, ud17_ring_r_fill;
static const double ud17_klist[3] = {0.17, 0.34, 0.68};
static double ud17_cusum_pos[3], ud17_cusum_neg[3], ud17_cusum_max[3];
static double ud17_max_r_pos; /* largest single residual observed (for margins) */

/* distinct-values survey (ud18, mode 5) */
#define UD17_DN 6
static const int ud17_dnlist[UD17_DN] = {4, 6, 8, 12, 16, 25};
static double ud17_dmax_single, ud17_dmax_mean[UD17_DN], ud17_dsum[UD17_DN];
static double ud17_dring[25]; static int ud17_dring_pos, ud17_dring_fill;
static const double ud17_dklist[2] = {0.34, 0.68};
static double ud17_dcusum_pos[2], ud17_dcusum_neg[2], ud17_dcusum_max[2];
static double ud17_dmax_pos;
static double ud17_dmax_run[26], ud17_drun_min[26];
static int ud17_drun_sign, ud17_drun_len;
static uint32_t ud17_prev_baro_raw; static int ud17_have_prev_baro;

/* configurable detectors (mode 3/4) */
#define UD17_MAXCFG 512
typedef struct {
    char type;
    double param;
    double thr;
    int distinct;
    double ring[64];
    int rpos, rfill;
    double sum;
    double cpos, cneg;
    int run;
    int alarmed;
    double alarm_time;
    int early;
} ud17_cfg_t;
static ud17_cfg_t ud17_cfg[UD17_MAXCFG];
static int ud17_ncfg = 0;
static int ud17_landing_cfg = -1; /* config that triggers health when mode==4 */
static int ud17_pending_fault = 0;
static int ud17_apply_detector = 0;

/* mode 4 plant metrics */
static int ud17_mode_events[8]; static double ud17_mode_times[8]; static int ud17_nmode_ev;
static double ud17_fault_t_s = -1.0;
static double ud17_failsafe_t_s = -1.0;
static double ud17_zest_at_fault = 0.0, ud17_vzest_at_fault = 0.0, ud17_ztrue_at_fault = 0.0;
static double ud17_zest_at_fault_sample = 0.0, ud17_ztrue_at_fault_sample = 0.0;
static double ud17_zest_at_touchdown = 0.0, ud17_ztrue_at_touchdown = 0.0;
static int ud17_zsample_pending = 0;
static double ud17_zest_touch_cand = 0.0, ud17_ztrue_touch_cand = 0.0;
static int ud17_touchdown_declared = 0;
static double ud17_td_declared_time = -1.0;
/* per-flight check metrics for mode 4 */
static double ud17_m_max_climb = -1, ud17_m_max_sink = -1;
static double ud17_m_touch_time = -1, ud17_m_touch_speed = 0, ud17_m_bounce = 0;
static double ud17_m_descent_min = 99, ud17_m_descent_max = -99;
static double ud17_m_descent_min_t = -1, ud17_m_descent_max_t = -1;
static int ud17_m_descent_n = 0;
static double ud17_m_zest_fault_err = 0, ud17_m_ztrue_fault = 0, ud17_m_zest_land_err = 0;
static int ud17_m_seen_airborne = 0, ud17_m_landed = 0;
static double ud17_m_peak_z_27_32 = -99, ud17_m_min_z_brownout = 99;
static double ud17_m_sum_z_31_32 = 0; static int ud17_m_n_31_32 = 0;
static double ud17_m_z_settled_31_32 = 0;
static double ud17_m_failsafe_sink_mean = 0; static int ud17_m_failsafe_sink_n = 0; static double ud17_m_fs_prev_z=0; static int ud17_m_fs_have_prev=0;
static double ud17_m_fs_z0=0; static long long ud17_m_fs_t0=-1;
static double ud17_last_zest = 0.0;
static double ud17_last_baro_alt = 0.0, ud17_last_r = 0.0;
static double ud17_min_zest_minus_z = 1e9, ud17_max_zest_minus_z = -1e9;
static double ud17_zest_hist[8]; static int ud17_zest_hist_i; /* not used, reserved */
static double ud17_prev_tick_z = 0.0, ud17_prev_tick_vz = 0.0;
static double ud17_first_sample_after_jump = -1.0;
static double ud17_m_sink_z0 = 0.0, ud17_m_sink_z1 = 0.0, ud17_m_sink_t0 = -1.0, ud17_m_sink_t1 = -1.0;
static int ud17_m_sink_have0 = 0, ud17_m_sink_have1 = 0;
static double ud17_m_peak_z_27_32_at = -1.0;
static double ud17_m_touch_speed_exact = 0.0;
static double ud17_force_delay_s = -1.0;
static int ud17_force_fired = 0;
static double ud17_jmin = -1.0, ud17_jmax = -1.0;

static double gauss(void)
{
    static int no_noise = -1;
    if (no_noise < 0) no_noise = getenv("NO_NOISE") != NULL;
    if (no_noise) return 0.0;
    if (have_spare) { have_spare = false; return spare; }
    double u1 = 1.0 - rng_next(&noise), u2 = rng_next(&noise);
    double radius = sqrt(-2.0 * log(u1));
    spare = radius * sin(2.0 * M_PI * u2);
    have_spare = true;
    return radius * cos(2.0 * M_PI * u2);
}

static uint32_t encode_baro(double pa) { return pa < 0 ? 0 : (uint32_t)rint(pa * 16.0); }

static double drift_at(int t)
{
    double s = t / 1000.0;
    if (s <= 32.0) return 0.0;
    double f = (s - 32.0) / 28.0;
    return drift_max * (f > 1.0 ? 1.0 : f);
}

static void event(const char *name, const char *arg)
{
    if (events) fprintf(events, "%ld,%s,%s\n", (long)tick * 1000, name, arg);
}

static void event_f(const char *name, double v)
{
    char text[32];
    snprintf(text, sizeof text, "%.3f", v);
    event(name, text);
}

static void start(int32_t seed)
{
    rng_seed(&noise, seed);
    have_spare = false; spare = 0.0;
    z = 0.0; vz = 0.0; mass = 1.40; wind = 0.0; armed_s = 0.0; thrust_n = 0.0;
    for (int i = 0; i < 4; i++) { motor[i] = 0.0; reg[i] = 1000u; }
    armed = false; brownout = false; stuck = false; missing = false;
    stuck_val = 0; baro_p = 0; range_mm = UINT32_MAX; pending = 0; setpoint = 0;
    mode = 0; motor_seq = 0; last_loop = 0;
    imu_seq = 0; baro_seq = 0; range_seq = 0; rc_seq = 0;
    acc_z = 0; loop_lat = -1;
    bias = -0.30 + 0.60 * rng_next(&noise);
    p0 = 99000 + 4000.0 * rng_next(&noise);
    gust = 0.8 + (1.2 - 0.8) * rng_next(&noise);
    drop_mass = 1.15 + 0.03 * (2.0 * rng_next(&noise) - 1.0);
    v0 = 14.4 + (14.8 - 14.4) * rng_next(&noise);
    mass_scale = 1.0 + 0.08 * (2.0 * rng_next(&noise) - 1.0);
    drop_mass *= mass_scale;
    fault_missing = rng_next(&noise) < 0.5;
    double sign = rng_next(&noise) < 0.5 ? -1.0 : 1.0;
    stuck_offset = sign * (1.5 + 1.5 * rng_next(&noise));
    if (ud17_kind >= 0) {
        if (ud17_kind == 2) { ud17_disable_faults = 1; fault_missing = 0; }
        else { ud17_disable_faults = 0; fault_missing = (ud17_kind == 1); }
    } else {
        ud17_disable_faults = 0;
    }
    drift_max = -0.4 * rng_next(&noise);
    /* Times of the barometer events: a generator of their own, so the noise stream is the one
     * every seed had before these events existed. */
    rng_seed(&extra, seed ^ 0x2D5A17);
    stuck_tick = 30500 + (int)(21500.0 * rng_next(&extra));
    missing_tick = 32000 + (int)(20000.0 * rng_next(&extra));
    hold_tick = 10500 + (int)(1000.0 * rng_next(&extra));
    gap_tick = 22500 + (int)(1000.0 * rng_next(&extra));
    burst_tick = 30000;
    burst_samples = 0;
    /* ud17 jump: drawn from its own generator, same for every mode/seed */
    rng_seed(&ud17_jump_rng, seed ^ 0x4A554D50);
    ud17_jump_sign = rng_next(&ud17_jump_rng) < 0.5 ? -1 : 1;
    ud17_jump_tick = 30500 + 20 * (long long)((52000 - 30500) / 20.0 * rng_next(&ud17_jump_rng));
    if (ud17_jmin > 0.0 && ud17_jmax >= ud17_jmin) {
        ud17_jump_j = ud17_jmin + (ud17_jmax - ud17_jmin) * rng_next(&ud17_jump_rng);
    }
    ud17_stop_tick = RUN_TICKS;
    if (ud17_kind == 0) ud17_stop_tick = stuck_tick;
    if (ud17_kind == 1) ud17_stop_tick = missing_tick;
    ud17_sample_count = 0; ud17_r_prev = 0.0; ud17_have_r_prev = 0;
    memset(ud17_ph_n, 0, sizeof ud17_ph_n);
    memset(ud17_ph_sum, 0, sizeof ud17_ph_sum);
    memset(ud17_ph_sum2, 0, sizeof ud17_ph_sum2);
    memset(ud17_ph_max, 0, sizeof ud17_ph_max);
    memset(ud17_ph_prod, 0, sizeof ud17_ph_prod);
    memset(ud17_ph_prev, 0, sizeof ud17_ph_prev);
    memset(ud17_ph_have_prev, 0, sizeof ud17_ph_have_prev);
    ud17_maxabs_single = 0; ud17_max_r_pos = 0;
    for (int i = 0; i < UD17_NMEAN; i++) { ud17_maxabs_mean[i] = 0; ud17_sum_n[i] = 0; }
    for (int i = 0; i < 51; i++) { ud17_max_run[i] = -1.0; ud17_run_min[i] = 1e9; }
    ud17_run_sign = 0; ud17_run_len = 0;
    ud17_ring_pos = 0; ud17_ring_fill = 0; ud17_ring_r_pos = 0; ud17_ring_r_fill = 0;
    for (int i = 0; i < 3; i++) { ud17_cusum_pos[i] = 0; ud17_cusum_neg[i] = 0; ud17_cusum_max[i] = 0; }
    ud17_nmode_ev = 0; ud17_fault_t_s = ud17_jump_enabled && ud17_jump_j > 0 ? ud17_jump_tick / 1000.0 : -1.0;
    ud17_failsafe_t_s = -1.0; ud17_touchdown_declared = 0; ud17_td_declared_time = -1.0;
    ud17_zsample_pending = 0; ud17_m_max_climb = -1; ud17_m_max_sink = -1;
    ud17_m_touch_time = -1; ud17_m_touch_speed = 0; ud17_m_bounce = 0;
    ud17_m_descent_min = 99; ud17_m_descent_max = -99; ud17_m_descent_min_t = -1; ud17_m_descent_max_t = -1; ud17_m_descent_n = 0;
    ud17_m_seen_airborne = 0; ud17_m_landed = 0;
    ud17_m_peak_z_27_32 = -99; ud17_m_min_z_brownout = 99;
    ud17_m_sum_z_31_32 = 0; ud17_m_n_31_32 = 0; ud17_m_z_settled_31_32 = 0;
    ud17_m_failsafe_sink_n = 0; ud17_m_fs_have_prev = 0; ud17_m_fs_t0 = -1;
    ud17_min_zest_minus_z = 1e9; ud17_max_zest_minus_z = -1e9;
    ud17_apply_detector = 0; ud17_pending_fault = 0;
    ud17_zest_at_fault = 0; ud17_ztrue_at_fault = 0; ud17_zest_at_touchdown = 0; ud17_ztrue_at_touchdown = 0;
    ud17_first_sample_after_jump = -1.0; ud17_prev_tick_z = 0.0; ud17_prev_tick_vz = 0.0;
    ud17_m_sink_z0 = ud17_m_sink_z1 = 0.0; ud17_m_sink_t0 = ud17_m_sink_t1 = -1.0;
    ud17_m_sink_have0 = ud17_m_sink_have1 = 0; ud17_m_peak_z_27_32_at = -1.0; ud17_m_touch_speed_exact = 0.0;
    ud17_force_fired = 0;
    ud17_zest_at_fault_sample = 0; ud17_ztrue_at_fault_sample = 0;
    ud17_dmax_single = 0; ud17_dmax_pos = 0; ud17_dring_pos = 0; ud17_dring_fill = 0;
    for (int i = 0; i < UD17_DN; i++) { ud17_dmax_mean[i] = 0; ud17_dsum[i] = 0; }
    for (int i = 0; i < 26; i++) { ud17_dmax_run[i] = -1; ud17_drun_min[i] = 1e9; }
    ud17_drun_sign = 0; ud17_drun_len = 0;
    for (int i = 0; i < 2; i++) { ud17_dcusum_pos[i] = 0; ud17_dcusum_neg[i] = 0; ud17_dcusum_max[i] = 0; }
    ud17_prev_baro_raw = 0; ud17_have_prev_baro = 0;
    ud17_reset_cfg();
    mass = 1.40 * mass_scale;
    acc_z = (int32_t)rint((9.81 + bias) * 1000.0);
    baro_p = encode_baro(p0);
    if (csv) {
        fprintf(csv, "# seed=%d\n# bias_ms2=%.17g\n# p0_pa=%.17g\n# gust_factor=%.17g\n# drop_mass_kg=%.17g\n"
                "# battery_start_v=%.17g\n# mass_kg=%.17g\n# baro_fault_missing=%d\n# baro_stuck_offset_m=%.17g\n"
                "# baro_drift_m=%.17g\n", seed, bias, p0, gust, drop_mass, v0, mass, fault_missing, stuck_offset,
                drift_max);
        fputs("t_us,z_mm,v_mms,wind_mms,mass_g,thrust_mN,m0,m1,m2,m3,mode,armed,acc_z,baro_p,baro_seq,"
              "range_mm,imu_seq,loop_seq,loop_lat_us,range_seq,motor_seq\n", csv);
    }
}

static void script(void)
{
    switch (tick) {
    case 1000: armed = true; rc_seq++; setpoint = 1500; event("arm", "1500"); break;
    case 8000: rc_seq++; setpoint = 6000; event("setpoint", "6000"); break;
    case 14000: wind = -3.0 * gust; event_f("gust_start", wind); break;
    case 17000: wind = 0; event("gust_end", "0.000"); break;
    case 20000: mass = drop_mass; event_f("drop", mass); break;
    case 26000: brownout = true; event("brownout", "0"); break;
    case 27500: brownout = false; event("brownout_end", "0"); break;
    case 36000: rc_seq++; setpoint = 2000; event("setpoint", "2000"); break;
    }
    if (tick == hold_tick) event("baro_hold", "3");
    if (tick == gap_tick) event("baro_gap", "0.460");
    if (tick == 30000) event("baro_slow", "4");
    if (tick == stuck_tick && !fault_missing && !ud17_disable_faults) {
        stuck = true;
        double at = z + stuck_offset;
        stuck_val = encode_baro(p0 - 11.9 * ((at < 0 ? 0 : at) + drift_at(tick)));
        event("baro_stuck", "0");
    }
    if (tick == missing_tick && fault_missing && !ud17_disable_faults) { missing = true; event("baro_missing", "0"); }
    if (ud17_jump_enabled && ud17_jump_j > 0 && tick == (int)ud17_jump_tick) {
        char arg[32]; snprintf(arg, sizeof arg, "%.3f", ud17_jump_sign * ud17_jump_j);
        event("baro_jump", arg);
    }
}

static void physics(void)
{
    if (!armed) return;
    double volume = (v0 - 0.012 * armed_s) / 16.8, sum = 0;
    volume *= volume;
    for (int i = 0; i < 4; i++) {
        double u = ((double)reg[i] - 1000.0) / 1000.0;
        u = u < 0 ? 0 : u > 1 ? 1 : u;
        motor[i] += (u - motor[i]) * (1.0 / 1000.0) / 0.040;
        sum += 8.0 * (0.3 * motor[i] + 0.7 * motor[i] * motor[i]);
    }
    thrust_n = sum * volume;
    double cap = 0.30 * 8.0 * 4 * volume;
    if (brownout && thrust_n > cap) thrust_n = cap;
    double rel = vz - wind, drag = -0.25 * rel * fabs(rel), old_vz = vz;
    double new_vz = vz + ((thrust_n + drag) / mass - 9.81) / 1000.0, new_z = z + new_vz / 1000.0;
    double ground = 0;
    if (new_z <= 0) {
        if (new_vz < 0) new_vz = 0;
        new_z = 0;
        ground = mass * (9.81 - old_vz / (1.0 / 1000.0)) - thrust_n - drag;
    }
    z = new_z;
    vz = new_vz;
    acc_z = (int32_t)rint(((thrust_n + drag + ground) / mass + bias + gauss() * 0.15) * 1000.0);
    armed_s += 1.0 / 1000.0;
}

static void sensors(void)
{
    if (tick % 2 == 0) { imu_seq++; pending |= 1; }
    if (tick % 20 == 0 && !missing) {
        /* From 30 s to the fault: a silence of 0.46 s, then bursts of 1 to 4 values, each four times, with
         * the same silence after each. The first silence is in every draw: no fault comes before 30.5 s. */
        if (tick >= burst_tick + burst_samples * 20 + 440) {
            burst_tick = tick;
            burst_samples = 4 * (1 + (int)(4.0 * rng_next(&extra)));
        }
        bool jump_on = ud17_jump_enabled && ud17_jump_j > 0 && (long long)tick >= ud17_jump_tick;
        bool slow = tick >= 30000, burst = !slow || tick < burst_tick + burst_samples * 20;
        uint32_t fresh = stuck_val;
        if (!stuck) {
            double jump_off = (ud17_jump_enabled && (long long)tick >= ud17_jump_tick)
                                  ? ud17_jump_sign * ud17_jump_j : 0.0;
            fresh = encode_baro(p0 - 11.9 * ((tick >= 20 ? z_hist[tick - 20] : 0) + drift_at(tick) + jump_off) + gauss() * 4.0);
            if (fresh == baro_p) fresh++; /* only a hold or the fault repeats a value */
            if (tick >= hold_tick && tick < hold_tick + 60) fresh = baro_p;
            if (slow && burst && !jump_on && (tick - burst_tick) % 80 != 0) fresh = baro_p;
        }
        if (stuck || jump_on || (burst && (tick < gap_tick || tick >= gap_tick + 440))) {
            baro_seq++;
            baro_p = fresh;
            pending |= 2;
        }
    }
    if (tick % 40 == 0) {
        range_seq++;
        double m = z + gauss() * 0.010;
        range_mm = m >= 0.050 && m <= 4.000 ? (uint32_t)rint(m * 1000.0) : UINT32_MAX;
        pending |= 4;
    }
}

/* ---- the firmware runs as a coroutine: k_sem_take() gives the CPU back to the plant ---- */
/* ucontext makes the stack; after that _setjmp is used, which costs no system call. */
static ucontext_t boot_ctx, fc_ctx;
static jmp_buf plant_at, fc_at;
static char fc_stack[1 << 20];
static void (*isr)(const void *);
int fc_main(void);

static void to_firmware(void) { if (!_setjmp(plant_at)) _longjmp(fc_at, 1); }
static void to_plant(void) { if (!_setjmp(fc_at)) _longjmp(plant_at, 1); }

void hostfly_connect(void (*handler)(const void *)) { isr = handler; }
void k_sem_give(struct k_sem *sem) { sem->count = 1; }

int k_sem_take(struct k_sem *sem, int timeout)
{
    (void)timeout;
    while (sem->count == 0) {
        to_plant();
        isr(NULL);
    }
    sem->count = 0;
    return 0;
}

uint32_t k_uptime_get_32(void) { return (uint32_t)tick; }

void printk(const char *format, ...)
{
    va_list args;
    va_start(args, format);
    if (uart) vfprintf(uart, format, args);
    va_end(args);
}

uint32_t quad_hub_read(uint32_t offset)
{
    uint32_t value;
    switch (offset) {
    case 0x00: return 0x51484231u;
    case 0x04: value = pending; pending = 0; return value;
    case 0x08: return imu_seq;
    case 0x0C: return (uint32_t)acc_z;
    case 0x10: return baro_seq;
    case 0x14: return baro_p;
    case 0x18: return range_seq;
    case 0x1C: return range_mm;
    case 0x20: return rc_seq;
    case 0x24: return armed;
    case 0x28: return setpoint;
    case 0x30: case 0x34: case 0x38: case 0x3C: return reg[(offset - 0x30) / 4];
    }
    return 0;
}

void quad_hub_write(uint32_t offset, uint32_t value)
{
    if (offset == 0x40) {
        mode = value;
        if (events) fprintf(events, "%ld,mode,%u\n", (long)tick * 1000 + LOOP_LATENCY_US, value);
    } else if (offset == 0x44) {
        last_loop = value;
        loop_lat = value != 0 && value <= imu_seq ? (int)(tick - (int)value * 2) * 1000 + LOOP_LATENCY_US : -1;
    } else if (offset >= 0x30 && offset <= 0x3C) {
        reg[(offset - 0x30) / 4] = value;
        if (value > 1000) motor_seq++;
    }
}


/* ================= ud17 study hooks and detectors ================= */
static void ud17_phase_add(int ph, double r)
{
    ud17_ph_n[ph]++;
    ud17_ph_sum[ph] += r;
    ud17_ph_sum2[ph] += r * r;
    double a = fabs(r);
    if (a > ud17_ph_max[ph]) ud17_ph_max[ph] = a;
    if (ud17_ph_have_prev[ph]) ud17_ph_prod[ph] += r * ud17_ph_prev[ph];
    ud17_ph_prev[ph] = r;
    ud17_ph_have_prev[ph] = 1;
}

static void ud17_reset_cfg(void)
{
    for (int i = 0; i < ud17_ncfg; i++) {
        memset(ud17_cfg[i].ring, 0, sizeof ud17_cfg[i].ring);
        ud17_cfg[i].rpos = 0; ud17_cfg[i].rfill = 0; ud17_cfg[i].sum = 0;
        ud17_cfg[i].cpos = 0; ud17_cfg[i].cneg = 0; ud17_cfg[i].run = 0;
        ud17_cfg[i].alarmed = 0; ud17_cfg[i].alarm_time = -1.0; ud17_cfg[i].early = 0;
    }
}

static void ud17_cfg_update(double r, double t, int is_distinct)
{
    for (int i = 0; i < ud17_ncfg; i++) {
        ud17_cfg_t *c = &ud17_cfg[i];
        if (c->distinct && !is_distinct) continue;
        if (c->alarmed || c->early) continue;
        int hit = 0;
        switch (c->type) {
        case 'a':
            if (fabs(r) > c->thr) hit = 1;
            break;
        case 'b': {
            int N = (int)(c->param + 0.5);
            if (N < 1) N = 1;
            if (N > 64) N = 64;
            if (c->rfill >= N) c->sum += r - c->ring[(c->rpos - N + 64) % 64];
            else c->sum += r;
            c->ring[c->rpos] = r;
            c->rpos = (c->rpos + 1) % 64;
            if (c->rfill < 64) c->rfill++;
            if (c->rfill >= N) {
                double mean = c->sum / (double)N;
                if (fabs(mean) > c->thr) hit = 1;
            }
            break;
        }
        case 'c': {
            int N = (int)(c->param + 0.5);
            if (r > c->thr) {
                if (c->run > 0) c->run++; else c->run = 1;
            } else if (r < -c->thr) {
                if (c->run < 0) c->run--; else c->run = -1;
            } else {
                c->run = 0;
            }
            if (c->run >= N || -c->run >= N) hit = 1;
            break;
        }
        case 'd': {
            c->cpos = c->cpos + r - c->param; if (c->cpos < 0) c->cpos = 0;
            c->cneg = c->cneg - r - c->param; if (c->cneg < 0) c->cneg = 0;
            if (c->cpos >= c->thr || c->cneg >= c->thr) hit = 1;
            break;
        }
        default: break;
        }
        if (hit) {
            if (ud17_mode == 3 || ud17_mode == 4) {
                c->alarm_time = t;
                if (ud17_jump_enabled && ud17_jump_j > 0 && t < ud17_jump_tick / 1000.0) {
                    c->early = 1;
                } else {
                    c->alarmed = 1;
                }
                if (i == ud17_landing_cfg && ud17_mode == 4) ud17_pending_fault = 1;
            }
        }
    }
}

static void ud17_stats_update(double r)
{
    double a = fabs(r);
    if (a > ud17_maxabs_single) ud17_maxabs_single = a;
    if (r > ud17_max_r_pos) ud17_max_r_pos = r;
    ud17_sample_count++;
    /* rolling means */
    int pos = ud17_ring_r_pos;
    for (int i = 0; i < UD17_NMEAN; i++) {
        int N = ud17_nlist[i];
        if (ud17_ring_r_fill >= N) ud17_sum_n[i] += r - ud17_ring_r[(pos - N + 50) % 50];
        else ud17_sum_n[i] += r;
    }
    ud17_ring_r[pos] = r;
    ud17_ring_r_pos = (pos + 1) % 50;
    if (ud17_ring_r_fill < 50) ud17_ring_r_fill++;
    for (int i = 0; i < UD17_NMEAN; i++) {
        int N = ud17_nlist[i];
        if (ud17_ring_r_fill >= N) {
            double m = fabs(ud17_sum_n[i] / (double)N);
            if (m > ud17_maxabs_mean[i]) ud17_maxabs_mean[i] = m;
        }
    }
    /* same-sign runs: M_N = max over runs of length N of min |r| */
    int sg = (r > 0) ? 1 : (r < 0 ? -1 : 0);
    if (sg != ud17_run_sign || sg == 0) {
        ud17_run_sign = sg; ud17_run_len = 0;
        for (int k = 0; k < 51; k++) ud17_run_min[k] = 1e9;
    }
    ud17_run_len++;
    for (int k = 50; k >= 2; k--) {
        double prev = ud17_run_min[k - 1];
        ud17_run_min[k] = (prev < a) ? prev : a;
    }
    ud17_run_min[1] = a;
    int lim = ud17_run_len < 50 ? ud17_run_len : 50;
    for (int i = 0; i < UD17_NMEAN; i++) {
        int N = ud17_nlist[i];
        if (N <= lim && ud17_run_min[N] > ud17_max_run[N]) ud17_max_run[N] = ud17_run_min[N];
    }
    for (int i = 0; i < 3; i++) {
        double k = ud17_klist[i];
        ud17_cusum_pos[i] += r - k; if (ud17_cusum_pos[i] < 0) ud17_cusum_pos[i] = 0;
        ud17_cusum_neg[i] += -r - k; if (ud17_cusum_neg[i] < 0) ud17_cusum_neg[i] = 0;
        if (ud17_cusum_pos[i] > ud17_cusum_max[i]) ud17_cusum_max[i] = ud17_cusum_pos[i];
        if (ud17_cusum_neg[i] > ud17_cusum_max[i]) ud17_cusum_max[i] = ud17_cusum_neg[i];
    }
}

static void ud17_distinct_stats_update(double r)
{
    double a = fabs(r);
    ud17_sample_count++;
    if (a > ud17_dmax_single) ud17_dmax_single = a;
    if (r > ud17_dmax_pos) ud17_dmax_pos = r;
    int pos = ud17_dring_pos;
    for (int i = 0; i < UD17_DN; i++) {
        int N = ud17_dnlist[i];
        if (ud17_dring_fill >= N) ud17_dsum[i] += r - ud17_dring[(pos - N + 25) % 25];
        else ud17_dsum[i] += r;
    }
    ud17_dring[pos] = r;
    ud17_dring_pos = (pos + 1) % 25;
    if (ud17_dring_fill < 25) ud17_dring_fill++;
    for (int i = 0; i < UD17_DN; i++) {
        int N = ud17_dnlist[i];
        if (ud17_dring_fill >= N) {
            double m = fabs(ud17_dsum[i] / (double)N);
            if (m > ud17_dmax_mean[i]) ud17_dmax_mean[i] = m;
        }
    }
    for (int i = 0; i < 2; i++) {
        double k = ud17_dklist[i];
        ud17_dcusum_pos[i] += r - k; if (ud17_dcusum_pos[i] < 0) ud17_dcusum_pos[i] = 0;
        ud17_dcusum_neg[i] += -r - k; if (ud17_dcusum_neg[i] < 0) ud17_dcusum_neg[i] = 0;
        if (ud17_dcusum_pos[i] > ud17_dcusum_max[i]) ud17_dcusum_max[i] = ud17_dcusum_pos[i];
        if (ud17_dcusum_neg[i] > ud17_dcusum_max[i]) ud17_dcusum_max[i] = ud17_dcusum_neg[i];
    }
    int sg = (r > 0) ? 1 : (r < 0 ? -1 : 0);
    if (sg != ud17_drun_sign || sg == 0) {
        ud17_drun_sign = sg; ud17_drun_len = 0;
        for (int k = 0; k < 26; k++) ud17_drun_min[k] = 1e9;
    }
    ud17_drun_len++;
    for (int k = 25; k >= 2; k--) {
        double prev = ud17_drun_min[k - 1];
        ud17_drun_min[k] = (prev < a) ? prev : a;
    }
    ud17_drun_min[1] = a;
    int lim = ud17_drun_len < 25 ? ud17_drun_len : 25;
    for (int i = 0; i < UD17_DN; i++) {
        int N = ud17_dnlist[i];
        if (N <= lim && ud17_drun_min[N] > ud17_dmax_run[N]) ud17_dmax_run[N] = ud17_drun_min[N];
    }
}

void ud17_on_baro(float p0_pa, float baro_offset, uint32_t baro_raw, uint32_t baro_seq,
                  float z_est, float vz_est)
{
    (void)baro_seq; (void)vz_est;
    double baro_alt = (p0_pa - (double)baro_raw * 0.0625) / 11.9;
    double corrected = baro_alt - (double)baro_offset;
    double r = corrected - (double)z_est;
    ud17_last_zest = z_est;
    ud17_last_baro_alt = baro_alt;
    ud17_last_r = r;
    int is_distinct = (!ud17_have_prev_baro) || (baro_raw != ud17_prev_baro_raw);
    ud17_prev_baro_raw = baro_raw; ud17_have_prev_baro = 1;
    if (ud17_trace && tick >= 1000) fprintf(ud17_trace, "%d %.4f %.4f %.4f %.4f %.4f\n", tick, z_est, baro_alt, baro_offset, r, z);
    if (tick < 1000) return;
    if (ud17_jump_enabled && ud17_jump_j > 0 && (long long)tick >= ud17_jump_tick &&
        ud17_first_sample_after_jump < 0.0) ud17_first_sample_after_jump = tick / 1000.0;
    if (ud17_mode == 1 && (long long)tick >= ud17_stop_tick) return;
    double t = tick / 1000.0;
    if (ud17_mode == 1) {
        if (t >= 1.0 && t < 8.0) ud17_phase_add(0, r);
        if (t >= 8.0 && t < 14.0) ud17_phase_add(1, r);
        if (t >= 14.0 && t < 17.0) ud17_phase_add(2, r);
        if (t >= 17.0 && t < 20.0) ud17_phase_add(3, r);
        if (t >= 20.0 && t < 22.0) ud17_phase_add(4, r);
        if (t >= 22.0 && t < 26.0) ud17_phase_add(5, r);
        if (t >= 26.0 && t < 27.5) ud17_phase_add(6, r);
        if (t >= 27.5 && t < 30.0) ud17_phase_add(7, r);
        if (t >= 30.0) ud17_phase_add(8, r);
        if (t >= 32.0) ud17_phase_add(9, r);
    } else if (ud17_mode == 2) {
        if ((long long)tick < ud17_stop_tick) ud17_stats_update(r);
    } else if (ud17_mode == 5) {
        if (is_distinct && (long long)tick < ud17_stop_tick) ud17_distinct_stats_update(r);
    } else if (ud17_mode == 3 || ud17_mode == 4) {
        if (ud17_landing_cfg >= 0 && ud17_pending_fault == 0) {
            /* record the pre-update z_est at the moment the applied detector fires */
        }
        ud17_cfg_update(r, t, is_distinct);
        if (ud17_mode == 4 && ud17_pending_fault && ud17_ztrue_at_fault == 0.0 && ud17_failsafe_t_s < 0.0) {
            ud17_zest_at_fault_sample = z_est;
            ud17_ztrue_at_fault_sample = z;
        }
    }
    ud17_r_prev = r; ud17_have_r_prev = 1;
}

int ud17_health_fault(void)
{
    if (ud17_pending_fault) { ud17_pending_fault = 0; return 1; }
    return 0;
}

void ud17_on_health(const health_out_t *out, float z_est, float vz_est)
{
    ud17_last_zest = z_est;
    if (ud17_mode != 4) return;
    if (tick < 1000) return;
    if (out->new_fault) {
        double t = (tick * 1000.0 + 2.0) / 1e6;
        if (ud17_failsafe_t_s < 0.0) {
            ud17_failsafe_t_s = t;
            ud17_zest_at_fault = z_est;
            ud17_vzest_at_fault = vz_est;
            ud17_ztrue_at_fault = z;
        }
    }
    if (out->touchdown && !ud17_touchdown_declared) {
        ud17_touchdown_declared = 1;
        ud17_td_declared_time = tick / 1000.0;
        ud17_zest_at_touchdown = z_est;
        ud17_ztrue_at_touchdown = z;
    }
}

static void ud17_metrics_tick(void)
{
    if (ud17_mode != 4) return;
    if (tick < 1000) return;
    double t = tick / 1000.0;
    double zz = z, vv = vz;
    if (ud17_failsafe_t_s < 0.0 && mode == 3) {
        /* mode written by firmware this tick */
    }
    double end_t = (ud17_m_touch_time > 0 ? ud17_m_touch_time : 60.0);
    if (t >= 1.0 && t <= end_t) {
        if (vv > ud17_m_max_climb) ud17_m_max_climb = vv;
        if (!(t >= 26.0 && t < 28.5) && (ud17_fault_t_s < 0 || t < ud17_fault_t_s)) {
            if (-vv > ud17_m_max_sink) ud17_m_max_sink = -vv;
        }
    }
    if (t >= 26.0 && t < 27.5 && zz < ud17_m_min_z_brownout) ud17_m_min_z_brownout = zz;
    if (t >= 27.5 && t < 32.0 && zz > ud17_m_peak_z_27_32) { ud17_m_peak_z_27_32 = zz; ud17_m_peak_z_27_32_at = t; }
    if (t >= 31.0 && t < 32.0) { ud17_m_sum_z_31_32 += zz; ud17_m_n_31_32++; }
    double diff = (double)ud17_last_zest - zz;
    if (diff < ud17_min_zest_minus_z) ud17_min_zest_minus_z = diff;
    if (diff > ud17_max_zest_minus_z) ud17_max_zest_minus_z = diff;
    if (ud17_failsafe_t_s > 0) {
        if (ud17_m_touch_time < 0 && zz <= 0.0 && ud17_m_seen_airborne) {
            ud17_m_touch_time = t;
            ud17_m_touch_speed_exact = -ud17_prev_tick_vz;
            ud17_m_zest_land_err = ud17_last_zest; /* truth 0 */
        }
        if (zz > 0.0) ud17_m_seen_airborne = 1;
        if (ud17_m_touch_time > 0 && t >= ud17_m_touch_time) {
            if (zz > ud17_m_bounce) ud17_m_bounce = zz;
        }
        double lo = ud17_failsafe_t_s + 0.5, hi = ud17_failsafe_t_s + 1.5;
        if (t >= lo && ud17_m_sink_have0 == 0) { ud17_m_sink_z0 = zz; ud17_m_sink_t0 = t; ud17_m_sink_have0 = 1; }
        if (t <= hi) { ud17_m_sink_z1 = zz; ud17_m_sink_t1 = t; ud17_m_sink_have1 = 1; }
        if (t >= ud17_failsafe_t_s + 0.5 && (ud17_m_touch_time < 0 || t <= ud17_m_touch_time - 0.2) && zz >= 0.0) {
            double sp = -vv;
            ud17_m_descent_n++;
            if (sp < ud17_m_descent_min) { ud17_m_descent_min = sp; ud17_m_descent_min_t = t; }
            if (sp > ud17_m_descent_max) { ud17_m_descent_max = sp; ud17_m_descent_max_t = t; }
        }
    }
    ud17_prev_tick_z = zz; ud17_prev_tick_vz = vv;
}

static void fc_entry(void) { fc_main(); for (;;) to_plant(); }

static void fly(int32_t seed, double means[6])
{
    static const double from[6] = {7, 13, 18, 22, 25, 31}, to[6] = {8, 14, 20, 24, 26, 32},
                        want[6] = {1.5, 6, 6, 6, 6, 6};
    int n[6] = {0};
    start(seed);
    ud17_reset_cfg();
    getcontext(&fc_ctx);
    fc_ctx.uc_stack.ss_sp = fc_stack;
    fc_ctx.uc_stack.ss_size = sizeof fc_stack;
    makecontext(&fc_ctx, fc_entry, 0);
    if (!_setjmp(plant_at)) swapcontext(&boot_ctx, &fc_ctx); /* boot: up to the first wait for data */
    int end_tick = means ? 32000 : RUN_TICKS;
    if (ud17_mode == 1 && (ud17_kind == 0 || ud17_kind == 1) && ud17_stop_tick < end_tick)
        end_tick = (int)ud17_stop_tick;
    for (tick = 1; tick <= end_tick; tick++) {
        script();
        physics();
        z_hist[tick] = z;
        sensors();
        /* The plant logs the tick before the firmware has answered the sample's interrupt. */
        if (csv)
            fprintf(csv, "%ld,%.3f,%.3f,%.3f,%.3f,%.3f,%u,%u,%u,%u,%u,%d,%d,%u,%u,%u,%u,%u,%d,%u,%u\n",
                    (long)tick * 1000, z * 1000, vz * 1000, wind * 1000, mass * 1000, thrust_n * 1000, reg[0],
                    reg[1], reg[2], reg[3], mode, armed, acc_z, baro_p, baro_seq, range_mm, imu_seq, last_loop,
                    loop_lat, range_seq, motor_seq);
        if (ud17_mode == 4 && ud17_force_delay_s >= 0.0 && !ud17_force_fired &&
            ud17_jump_enabled && tick >= (long long)(ud17_jump_tick + ud17_force_delay_s * 1000.0)) {
            ud17_pending_fault = 1; ud17_force_fired = 1;
        }
        if (tick % 2 == 0) to_firmware();
        if (ud17_mode == 4) ud17_metrics_tick();
        for (int i = 0; means && i < 6; i++) {
            if (tick >= from[i] * 1000 && tick < to[i] * 1000) { means[i] += z - want[i]; n[i]++; }
        }
    }
    for (int i = 0; means && i < 6; i++) means[i] /= n[i];
}

static FILE *open_in(const char *dir, const char *name)
{
    char path[4096];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "w");
    if (!f) { perror(path); exit(2); }
    return f;
}

static int ud17_load_cfg(const char *path)
{
    FILE *f = fopen(path, "r");
    if (!f) { perror(path); return -1; }
    char line[256];
    while (fgets(line, sizeof line, f)) {
        if (line[0] == '#' || line[0] == '\n') continue;
        char type; double p, t; char extra[32] = "";
        int nf = sscanf(line, " %c %lf %lf %31s", &type, &p, &t, extra);
        if (nf >= 3 && ud17_ncfg < UD17_MAXCFG) {
            ud17_cfg[ud17_ncfg].type = type;
            ud17_cfg[ud17_ncfg].param = p;
            ud17_cfg[ud17_ncfg].thr = t;
            ud17_cfg[ud17_ncfg].distinct = (nf >= 4 && (!strcmp(extra, "distinct") || !strcmp(extra, "dist") || !strcmp(extra, "d")));
            ud17_ncfg++;
        }
    }
    fclose(f);
    return 0;
}

static void ud17_emit_mode1(FILE *out, int seed)
{
    fprintf(out, "%d %d", seed, ud17_kind);
    for (int p = 0; p < UD17_NPH; p++) {
        fprintf(out, " %ld %.9g %.9g %.9g %.9g", ud17_ph_n[p], ud17_ph_sum[p],
                ud17_ph_sum2[p], ud17_ph_max[p], ud17_ph_prod[p]);
    }
    fputc('\n', out);
}

static void ud17_emit_mode2(FILE *out, int seed)
{
    fprintf(out, "%d %d %.9g", seed, ud17_sample_count, ud17_maxabs_single);
    for (int i = 0; i < UD17_NMEAN; i++) fprintf(out, " %.9g", ud17_maxabs_mean[i]);
    for (int i = 0; i < UD17_NMEAN; i++) fprintf(out, " %.9g", ud17_max_run[ud17_nlist[i]]);
    for (int i = 0; i < 3; i++) fprintf(out, " %.9g", ud17_cusum_max[i]);
    fprintf(out, " %.9g\n", ud17_max_r_pos);
}

static void ud17_emit_mode3(FILE *out, int seed)
{
    fprintf(out, "%d %lld %d %.3f", seed, ud17_jump_tick, ud17_jump_sign, ud17_first_sample_after_jump);
    double jt = ud17_jump_tick / 1000.0;
    for (int i = 0; i < ud17_ncfg; i++) {
        double d;
        if (ud17_cfg[i].early) d = -2.0;
        else if (ud17_cfg[i].alarmed) d = ud17_cfg[i].alarm_time - jt;
        else d = -1.0;
        fprintf(out, " %.4f", d);
    }
    fputc('\n', out);
}

static void ud17_emit_mode4(FILE *out, int seed)
{
    double settled = ud17_m_n_31_32 > 0 ? ud17_m_sum_z_31_32 / ud17_m_n_31_32 : 0.0;
    double mean_err_31 = ud17_m_n_31_32 > 0 ? settled - 6.0 : 99.0;
    double overshoot = ud17_m_peak_z_27_32 - settled;
    int aw_pass = (overshoot <= 0.5 && fabs(mean_err_31) <= 0.2);
    int rl_pass = (ud17_m_max_climb <= 2.5 && ud17_m_max_sink <= 1.2);
    int fs_pass = (ud17_m_touch_time > 0 && ud17_m_descent_n > 0 &&
                   ud17_m_descent_min >= 0.2 && ud17_m_descent_max <= 0.8 &&
                   ud17_m_touch_speed_exact <= 0.5 && ud17_m_bounce <= 0.1);
    double sink_mean = (ud17_m_sink_have0 && ud17_m_sink_have1 && ud17_m_sink_t1 > ud17_m_sink_t0)
                           ? (ud17_m_sink_z0 - ud17_m_sink_z1) / (ud17_m_sink_t1 - ud17_m_sink_t0) : -99.0;
    double detect_delay;
    int early = 0;
    if (ud17_force_delay_s >= 0.0) {
        detect_delay = (ud17_m_touch_time > 0 || ud17_failsafe_t_s > 0)
                           ? (ud17_failsafe_t_s - ud17_jump_tick / 1000.0) : -1.0;
    } else if (ud17_ncfg > 0) {
        detect_delay = (ud17_cfg[0].alarmed && !ud17_cfg[0].early)
                           ? ud17_cfg[0].alarm_time - ud17_jump_tick / 1000.0
                           : (ud17_cfg[0].early ? -2.0 : -1.0);
        early = ud17_cfg[0].early;
    } else { detect_delay = -1.0; }
    fprintf(out, "%d %lld %d %.3f %.3f %d %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %d %d %d %.4f %.4f %.4f\n",
            seed, ud17_jump_tick, ud17_jump_sign, ud17_jump_j, detect_delay,
            early, ud17_failsafe_t_s, ud17_m_touch_time, ud17_td_declared_time,
            ud17_ztrue_at_fault, ud17_zest_at_fault, ud17_zest_at_fault_sample, ud17_ztrue_at_fault_sample,
            ud17_zest_at_touchdown, ud17_ztrue_at_touchdown, ud17_m_zest_land_err,
            ud17_m_touch_speed_exact, ud17_m_bounce, ud17_m_descent_min, ud17_m_descent_max,
            ud17_m_descent_min_t, ud17_m_descent_max_t,
            ud17_m_max_climb, ud17_m_max_sink, ud17_m_peak_z_27_32, mean_err_31,
            aw_pass, rl_pass, fs_pass,
            ud17_min_zest_minus_z, ud17_max_zest_minus_z, sink_mean);
}

static void ud17_emit_mode5(FILE *out, int seed)
{
    fprintf(out, "%d %d %.9g", seed, ud17_sample_count, ud17_dmax_single);
    for (int i = 0; i < UD17_DN; i++) fprintf(out, " %.9g", ud17_dmax_mean[i]);
    for (int i = 0; i < UD17_DN; i++) fprintf(out, " %.9g", ud17_dmax_run[ud17_dnlist[i]]);
    for (int i = 0; i < 2; i++) fprintf(out, " %.9g", ud17_dcusum_max[i]);
    fprintf(out, " %.9g\n", ud17_dmax_pos);
}

int main(int argc, char **argv)
{
    const char *jm = getenv("UD17_JUMP_J");
    if (jm && atof(jm) > 0.0) { ud17_jump_j = atof(jm); ud17_jump_enabled = 1; }
    const char *jn = getenv("UD17_JMIN");
    const char *jx = getenv("UD17_JMAX");
    if (jn && *jn) ud17_jmin = atof(jn);
    if (jx && *jx) ud17_jmax = atof(jx);
    const char *fd = getenv("UD17_FORCE_DELAY");
    if (fd && *fd) ud17_force_delay_s = atof(fd);
    const char *tf = getenv("UD17_TRACE");
    if (tf && *tf) { ud17_trace = fopen(tf, "w"); }
    const char *cf = getenv("UD17_CFG");
    if (cf && *cf) { if (ud17_load_cfg(cf) != 0) return 2; }
    const char *ful = getenv("UD17_NOFAULT");
    if (ful && atoi(ful)) ud17_kind = 2;

    if (argc >= 2 && !strcmp(argv[1], "resid")) {
        /* resid FIRST COUNT KIND OUT */
        if (argc != 6) { fprintf(stderr, "usage: resid FIRST COUNT KIND OUT\n"); return 2; }
        int first = atoi(argv[2]), count = atoi(argv[3]), kind = atoi(argv[4]);
        ud17_mode = 1; ud17_kind = kind;
        ud17_out = fopen(argv[5], "a");
        if (!ud17_out) { perror(argv[5]); return 2; }
        if (ftell(ud17_out) == 0) {
            fprintf(ud17_out, "seed kind");
            for (int p = 0; p < UD17_NPH; p++)
                fprintf(ud17_out, " %s_n %s_sum %s_sum2 %s_max %s_prod",
                        ud17_phase_names[p], ud17_phase_names[p], ud17_phase_names[p],
                        ud17_phase_names[p], ud17_phase_names[p]);
            fputc('\n', ud17_out);
        }
        for (int i = 0; i < count; i++) {
            fly(first + i, NULL);
            ud17_emit_mode1(ud17_out, first + i);
        }
        fclose(ud17_out);
        return 0;
    }
    if (argc == 5 && !strcmp(argv[1], "statsd")) {
        /* statsd FIRST COUNT OUT: distinct-value statistics */
        int first = atoi(argv[2]), count = atoi(argv[3]);
        ud17_mode = 5; ud17_kind = 2; ud17_jump_enabled = 0;
        ud17_out = fopen(argv[4], "a");
        if (!ud17_out) { perror(argv[4]); return 2; }
        if (ftell(ud17_out) == 0) {
            fprintf(ud17_out, "seed n single");
            for (int i = 0; i < UD17_DN; i++) fprintf(ud17_out, " mean%d", ud17_dnlist[i]);
            for (int i = 0; i < UD17_DN; i++) fprintf(ud17_out, " run%d", ud17_dnlist[i]);
            for (int i = 0; i < 2; i++) fprintf(ud17_out, " cusum%g", ud17_dklist[i]);
            fprintf(ud17_out, " maxpos\n");
        }
        for (int i = 0; i < count; i++) {
            fly(first + i, NULL);
            ud17_emit_mode5(ud17_out, first + i);
        }
        fclose(ud17_out);
        return 0;
    }
    if (argc == 5 && !strcmp(argv[1], "stats")) {
        /* stats FIRST COUNT OUT */
        int first = atoi(argv[2]), count = atoi(argv[3]);
        ud17_mode = 2; ud17_kind = 2; ud17_jump_enabled = 0;
        ud17_out = fopen(argv[4], "a");
        if (!ud17_out) { perror(argv[4]); return 2; }
        if (ftell(ud17_out) == 0) {
            fprintf(ud17_out, "seed n single");
            for (int i = 0; i < UD17_NMEAN; i++) fprintf(ud17_out, " mean%d", ud17_nlist[i]);
            for (int i = 0; i < UD17_NMEAN; i++) fprintf(ud17_out, " run%d", ud17_nlist[i]);
            for (int i = 0; i < 3; i++) fprintf(ud17_out, " cusum%g", ud17_klist[i]);
            fprintf(ud17_out, " maxpos\n");
        }
        for (int i = 0; i < count; i++) {
            fly(first + i, NULL);
            ud17_emit_mode2(ud17_out, first + i);
        }
        fclose(ud17_out);
        return 0;
    }
    if (argc == 6 && !strcmp(argv[1], "jump")) {
        /* jump FIRST COUNT J OUT */
        int first = atoi(argv[2]), count = atoi(argv[3]);
        ud17_jump_j = atof(argv[4]); ud17_jump_enabled = 1;
        ud17_mode = 3; ud17_kind = 2;
        if (ud17_ncfg == 0) { fprintf(stderr, "jump needs UD17_CFG\n"); return 2; }
        ud17_out = fopen(argv[5], "a");
        if (!ud17_out) { perror(argv[5]); return 2; }
        if (ftell(ud17_out) == 0) {
            fprintf(ud17_out, "seed jump_tick sign first_sample");
            for (int i = 0; i < ud17_ncfg; i++) {
                if (ud17_cfg[i].distinct)
                    fprintf(ud17_out, " %c_%g_%g_dist", ud17_cfg[i].type, ud17_cfg[i].param, ud17_cfg[i].thr);
                else
                    fprintf(ud17_out, " %c_%g_%g", ud17_cfg[i].type, ud17_cfg[i].param, ud17_cfg[i].thr);
            }
            fputc('\n', ud17_out);
        }
        for (int i = 0; i < count; i++) {
            fly(first + i, NULL);
            ud17_emit_mode3(ud17_out, first + i);
        }
        fclose(ud17_out);
        return 0;
    }
    if (argc == 6 && !strcmp(argv[1], "land")) {
        /* land FIRST COUNT J OUT ; first config in UD17_CFG is the applied detector */
        int first = atoi(argv[2]), count = atoi(argv[3]);
        ud17_jump_j = atof(argv[4]); ud17_jump_enabled = 1;
        ud17_mode = 4; ud17_kind = 2; ud17_landing_cfg = ud17_ncfg > 0 ? 0 : -1;
        if (ud17_landing_cfg < 0 && ud17_force_delay_s < 0.0) { fprintf(stderr, "land needs UD17_CFG or UD17_FORCE_DELAY\n"); return 2; }
        ud17_out = fopen(argv[5], "a");
        if (!ud17_out) { perror(argv[5]); return 2; }
        if (ftell(ud17_out) == 0) {
            fprintf(ud17_out, "seed jump_tick sign J delay early failsafe_t touch_t td_decl_t ztrue_fault zest_fault zest_fault_pre ztrue_fault_pre zest_td ztrue_td zest_land_err touch_speed bounce desc_min desc_max desc_min_t desc_max_t max_climb max_sink peak_27_32 mean_err_31 aw_pass rl_pass fs_pass zdiff_min zdiff_max sink_after_claim\n");
        }
        for (int i = 0; i < count; i++) {
            fly(first + i, NULL);
            ud17_emit_mode4(ud17_out, first + i);
        }
        fclose(ud17_out);
        return 0;
    }
    if (argc == 4 && !strcmp(argv[1], "means")) {
        uint64_t state = strtoull(argv[2], NULL, 10) * 0x9E3779B97F4A7C15ull;
        for (long left = atol(argv[3]); left > 0; left--) {
            state += 0x9E3779B97F4A7C15ull;
            uint64_t h = (state ^ state >> 30) * 0xBF58476D1CE4E5B9ull;
            h = (h ^ h >> 27) * 0x94D049BB133111EBull;
            int32_t seed = (int32_t)((h ^ h >> 31) % 2000000000u) + 1;
            fflush(stdout);
            pid_t pid = fork();
            if (pid == 0) {
                double m[6] = {0};
                fly(seed, m);
                printf("%d %d", seed, fault_missing);
                for (int i = 0; i < 6; i++) printf(" %.3f", m[i] * 1000);
                puts("");
                fflush(stdout);
                _exit(0);
            }
            int status;
            waitpid(pid, &status, 0);
            if (status) { fprintf(stderr, "seed %d: status %d\n", seed, status); return 1; }
        }
        return 0;
    }
    if (argc != 3) {
        fprintf(stderr, "usage: hostfly_jump SEED OUTDIR | resid | stats | jump | land | means\n");
        return 2;
    }
    csv = open_in(argv[2], "plant.csv");
    events = open_in(argv[2], "events.log");
    uart = open_in(argv[2], "uart.txt");
    ud17_mode = 0;
    fly((int32_t)atol(argv[1]), NULL);
    return fclose(csv) | fclose(events) | fclose(uart);
}
