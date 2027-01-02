/* HelioCharge: the board (given, harness-owned) and the functions the participant writes. */
#ifndef HC_H
#define HC_H

#include <stdint.h>

#define HC_V_LIM_MV 14400
#define HC_V_BULK_MV 14200
#define HC_DUTY_MAX 950                 /* thousandths */

enum hc_stage { HC_BULK = 0, HC_ABSORB = 1 };

/* yours, pure, in the host suite */
/* ADC counts 0..4095 of a full scale in mV (or mA) to that unit, raw * full / 4095 to the
 * nearest; judged at the corners 0, 1, 2, 1000, 2047, 2048, 3000, 4094 and 4095. */
int hc_counts_to_mv(int raw, int full_mv);          /* also mA, given the full scale */
/* mV times mA to mW, to the nearest, half up; judged exactly up to 60 V times 2 A. */
int hc_power_mw(int mv, int ma);
/* The mean power in mW of n readings, n 1 to 64; judged within 1 mW of the exact mean, however
 * you round on the way; the arrays are not written. */
int hc_mean_power_mw(const int *mv, const int *ma, int n);
/* The new duty in thousandths, 0..HC_DUTY_MAX, and the direction +1 or -1 in *dir (before and
 * after); judged where perturb-and-observe and incremental conductance agree: the voltage moved
 * against the last step and the power rose (go on) or fell (turn), by step thousandths; at 0 or
 * 950 an inward demand moves inward, an outward one moves inward or stays. */
int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step);
/* HC_BULK or HC_ABSORB from the stage so far and the battery in mV; judged: HC_V_LIM_MV starts
 * the hold, below HC_V_BULK_MV ends it. */
int hc_charge_stage(int stage, int vbat_mv);

/* the board */
uint64_t hc_now_us(void);
void hc_read_raw(int *vp, int *ip, int *vb);        /* 12-bit counts, 60 V / 2 A / 20 V */
void hc_set_duty(int permille);                     /* TIM4 CH1, ARR 999 */
void hc_set_enable(int on);                         /* PE0, high = on */
void hc_set_status(uint32_t status);                /* model register 0x50000000 */

/* yours, target side */
void hc_start(void);                                /* set up, outputs off, return */
void hc_tick(void);                                 /* one look at the plant */

void hc_bench_init(void);                           /* harness */

#endif
