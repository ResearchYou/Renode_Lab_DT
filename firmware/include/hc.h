/* HelioCharge: the board (given, harness-owned) and the functions the participant writes. */
#ifndef HC_H
#define HC_H

#include <stdint.h>

#define HC_V_LIM_MV 14400
#define HC_V_BULK_MV 14200
#define HC_DUTY_MAX 950                 /* thousandths */

enum hc_stage { HC_BULK = 0, HC_ABSORB = 1 };

/* yours, pure, in the host suite */
int hc_counts_to_mv(int raw, int full_mv);          /* also mA, given the full scale */
int hc_power_mw(int mv, int ma);
int hc_mean_power_mw(const int *mv, const int *ma, int n);
int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step);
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
