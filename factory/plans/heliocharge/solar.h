/* solar.h: shared types of the HelioCharge host model (plant.c, designs.c, solar.py).
 * The panel, buck and sensing constants are copied from factory/spikes/mppt-probe/plant2.c. */
#ifndef SOLAR_H
#define SOLAR_H

#include <stdint.h>

#define MAXSKY 64
#define MAXSHADOW 8
#define RUN_MS 30000
#define BIN_MS 10
#define NBINS (RUN_MS / BIN_MS)
#define MAXOUT 4000
#define DUTY_MAX 950            /* permille; given by the statement */

#define HC_V_LIM_MV 14400       /* charge voltage, given by the statement */
#define HC_V_BULK_MV 14200      /* back to tracking below this, given by the statement */

enum { FAULT_NONE = 0, FAULT_SHORT = 1, FAULT_BATOFF = 2 };
enum { BULK = 0, ABSORB = 1 };

/* ------------------------------------------------------------------ one run of the bench */
typedef struct {
    int nstr;                   /* series strings of 18 cells: S = 3 (54), L = 4 (72) */
    double kt;                  /* the panel's voltage against 25 degrees: cold above 1, warm below */
    double rc;                  /* cable and connectors between the panel and the converter, ohm */
    double v0;                  /* battery open voltage at t = 0, V */
    double kv;                  /* V of open voltage per As charged */
    double rbat;                /* battery plus leads, ohm */
    int nsky;
    double sky_t[MAXSKY], sky_g[MAXSKY];
    int nsh;
    double sh_t0[MAXSHADOW], sh_t1[MAXSHADOW], sh_f[MAXSHADOW];
    int fault;                  /* FAULT_* */
    double f_t0, f_t1;          /* s */
    uint64_t noise_seed;
} Plan;

/* ------------------------------------------------------------------ what the trusted side logs */
typedef struct {
    float e_panel[NBINS];       /* J taken from the panel */
    float e_mpp[NBINS];         /* J at the true maximum power point */
    float vb[NBINS];            /* mean true battery terminal voltage, V */
    uint8_t soft[NBINS];        /* the ideal charger is near the charge voltage: no harvest */
    uint8_t hard[NBINS];        /* the ideal charger is clearly voltage limited */
    int nout;
    int out_ms[MAXOUT];         /* changes of the pair (enable, duty is zero) */
    uint8_t out_en[MAXOUT], out_dz[MAXOUT];
    int overflow;
    int sweeps;
} RunLog;

/* ------------------------------------------------------------------ the board: all the firmware sees */
typedef struct {
    int raw_vp, raw_ip, raw_vb; /* 12-bit counts: 60 V, 2 A, 20 V full scale */
    int now_ms;
    int duty;                   /* written by the firmware, permille */
    int enable;                 /* written by the firmware */
    uint32_t status;            /* written by the firmware, not judged */
} Board;

/* ------------------------------------------------------------------ pure functions (the student's) */
enum {                          /* planted faults of the pure functions */
    P_OK = 0, P_TRUNCATE, P_DIV4096, P_STAGE_NO_HYST, P_STEP_NO_CLAMP, P_MEAN_OVERFLOW,
    P_NVARIANTS
};

int hc_counts_to_mv(int raw, int full_mv, int variant);          /* also mA, given the full scale */
int hc_power_mw(int mv, int ma, int variant);
int hc_mean_power_mw(const int *mv, const int *ma, int n, int variant);
int hc_po_step(int p_prev, int p_now, int duty, int *dir, int step, int variant);
int hc_inc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step, int variant);
int hc_charge_stage(int stage, int vbat_mv, int variant);

/* ------------------------------------------------------------------ a design (reference or mutant) */
enum { T_PO = 0, T_INC, T_PNOV, T_FIXED, T_VOCFRAC, T_TABLE, T_SILENT, T_CURRENT, T_HOLD };
enum { SW_NONE = 0, SW_PERIODIC, SW_TRIG, SW_START, SW_STEADY };
enum { CV_OK = 0, CV_NONE, CV_HOLD, CV_OFF_LATCH, CV_ONOFF, CV_SIGN };

typedef struct {
    int track;
    int step;                   /* permille; T_FIXED: the duty of panel S */
    int step_l;                 /* T_FIXED: the duty of panel L */
    int period_ms, settle_ms, avg_n;
    int vstep_mv;
    int voc_every_ms;           /* T_VOCFRAC: 0 = once */
    int voc_pct;                /* T_VOCFRAC: percent of the open voltage */
    int tab_rc;                 /* T_TABLE: the wiring its table was learnt on, tenths of an ohm */
    int invert;                 /* the tracker's direction has the wrong sign */
    int cv;                     /* CV_* */
    int vb_full_mv;             /* range the firmware assumes for the battery voltage */
    int power_int16;            /* the tracker keeps power in a 16-bit signed integer */
    int sweep;                  /* SW_* */
    int sweep_every_ms;
    int sweep_lo, sweep_hi, sweep_step, sweep_settle_ms, sweep_avg;
    int sweep_endlast;
    int protect;                /* bit 0: panel short, bit 1: battery off */
    int duty_only;              /* on a fault: duty 0 but enable stays */
    int prot_period_ms;         /* the protection looks every this many ms */
    int confirm_n;              /* faulty looks in a row before it acts */
    int restart_wait_ms;        /* good readings this long, then one restart; -1 = never restart */
    int retry_ms;               /* > 0: blind restart every retry_ms while faulted */
    int write_delay_ms;         /* outputs reach the board this late */
    int track_first;            /* order of handling inside one wake: 1 = tracker, then protection */
    int pure;                   /* P_* */
    int trig_pct;               /* a sweep starts when the power changes by this many percent */
    int lag;                    /* compares the power read before the last step (no settling) */
} Cfg;

typedef struct Fw Fw;

Fw *fw_new(const Cfg *c);
void fw_free(Fw *f);
void fw_tick(Fw *f, Board *b);

/* ------------------------------------------------------------------ plant */
double hc_pmax(double g, double f, int nstr);
double hc_voc(double g, double f, int nstr);
double hc_current(double vp, double g, double f, int nstr);
void hc_mpp(double g, double f, int nstr, double kt, double rc, double *v, double *p);
void hc_ideal(const Plan *p, uint8_t *soft, uint8_t *hard, float *voc);
void hc_run(const Plan *p, const Cfg *c, RunLog *log);

#endif
