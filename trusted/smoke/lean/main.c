/* lean: the reference policy as a student would write it, integers only, no heap and no
 * floating point, one thread sleeping to absolute deadlines.  Level 1: a 10 ms tracker
 * (two ADC sequences back to back, incremental conductance, 1 % step, voltage ceiling with
 * hysteresis).  Level 2 adds the 48-point sweep (7 ms points, the first 40 ms as the
 * reference policy's) on a 15 % power change and the fault protection (off, wait 1.5 s,
 * one restart). */
#include <zephyr/kernel.h>
#include <stdint.h>

#include "hc.h"

#ifndef HC_LEVEL
#define HC_LEVEL 1
#endif

#define STEP 10
#define START_DUTY 500
#define NEVER 1000000000

static int duty = START_DUTY, dir = 1, have_prev = 0;
static int prev_v, prev_i;
static int stage;                         /* 0 BULK, 1 ABSORB */
static int fault, good_since = -1;
static int sweeping, sw_idx, sw_best, sw_best_duty, sw_deadline;
static int64_t p_ema;
static int ema_have, last_sweep = -1000000, hold_until, t0_ms;
static int last_duty = -1, last_en = -1;
static uint32_t last_status = 0xffffffffu;

static int iabs(int x) { return x < 0 ? -x : x; }

static int counts_mv(int raw, int full)
{
	return (int)(((int32_t)raw * full + 2047) / 4095);
}

static int power_mw(int mv, int ma)
{
	return (int)(((int64_t)mv * ma + 500) / 1000);
}

static void write_out(int enable, uint32_t status)
{
	if (duty != last_duty) {
		hc_set_duty(duty);
		last_duty = duty;
	}
	if (enable != last_en) {
		hc_set_enable(enable);
		last_en = enable;
	}
	if (status != last_status) {
		hc_set_status(status);
		last_status = status;
	}
}

static uint32_t status_word(void)
{
	return (uint32_t)(stage | (fault << 1) | (sweeping << 2));
}

static void start_sweep(int now)
{
	sweeping = 1;
	sw_idx = 0;
	sw_best = -1;
	sw_best_duty = duty;
	duty = 0;
	sw_deadline = now + 40;               /* first point: 33 ms extra + 5 + 2 */
}

static int inc_next(int v_prev, int i_prev, int v_now, int i_now, int d)
{
	int dv = v_now - v_prev, di = i_now - i_prev;
	if (iabs(dv) < 40) {
		int pp = power_mw(v_prev, i_prev), pn = power_mw(v_now, i_now);
		if (!(pn > pp))
			d = -d;
	} else {
		int64_t s = (int64_t)di * v_now + (int64_t)i_now * dv;
		if (dv < 0)
			s = -s;
		if (s > 0)
			d = -1;
		else if (s < 0)
			d = 1;
	}
	return d;
}

static void sleep_to(int64_t start_ms, int target)
{
	k_sleep(K_TIMEOUT_ABS_MS(start_ms + target));
}

int main(void)
{
	int64_t start_ms;
	int now = 0;
	int rv1, ri1, rb1, rv2, ri2, rb2;
	int v1, i1, b1, v2, i2, b2, v, i, vb, p;
	int mv1, mb;
	int last_prot = -100;

	hc_bench_init();
	start_ms = k_uptime_get();
#if HC_LEVEL >= 2
	start_sweep(0);
	write_out(1, status_word());
#else
	write_out(1, status_word());
#endif
	for (int k = 0; k < 3200; k++) {
		int target;
		if (sweeping) {
			target = sw_deadline;
		} else {
			target = ((now / 10) + 1) * 10;
		}
		sleep_to(start_ms, target);
		now = (int)(k_uptime_get() - start_ms);
		if (now >= 30000)
			break;
		hc_read_raw(&rv1, &ri1, &rb1);
		hc_read_raw(&rv2, &ri2, &rb2);
		v1 = counts_mv(rv1, 60000); i1 = counts_mv(ri1, 2000); b1 = counts_mv(rb1, 20000);
		v2 = counts_mv(rv2, 60000); i2 = counts_mv(ri2, 2000); b2 = counts_mv(rb2, 20000);
		v = (v1 + v2 + 1) / 2; i = (i1 + i2 + 1) / 2; vb = (b1 + b2 + 1) / 2;
		p = (power_mw(v1, i1) + power_mw(v2, i2) + 1) / 2;
		mv1 = v1; mb = vb;
		(void)p; (void)v2; (void)i2;

		/* protection: a bad look every cycle (10 ms, at most 7 ms in a sweep) */
		if (now - last_prot >= 10 || fault) {
			int bad;
			last_prot = now;
			bad = (mv1 < 5000) || (mb > 15000 || mb < 10000);
			if (!fault) {
				if (bad) {
					fault = 1;
					good_since = -1;
					sweeping = 0;
				}
			} else {
				if (bad)
					good_since = -1;
				else if (good_since < 0)
					good_since = now;
				if (good_since >= 0 && now - good_since >= 1500) {
					fault = 0;
					dir = 1;
					have_prev = 0;
					duty = START_DUTY;
					t0_ms = now + 1;
					hold_until = now;
					ema_have = 0;
					last_sweep = -1000000;
					p_ema = 0;
#if HC_LEVEL >= 2
					start_sweep(now);
#endif
					write_out(1, status_word());
					continue;
				}
			}
			if (fault) {
				duty = 0;
				write_out(0, status_word());
				continue;
			}
		}

		if (sweeping) {
			/* one sweep point: two sequences back to back, their mean power */
			int p1 = power_mw(v1, i1), p2 = power_mw(v2, i2);
			int ps = (p1 + p2) / 2;
			if (ps > sw_best) {
				sw_best = ps;
				sw_best_duty = duty;
			}
#if HC_LEVEL >= 2
			sw_idx++;
			if (sw_idx < 48) {
				duty = sw_idx * 20;
				sw_deadline += 7;
			} else {
				sweeping = 0;
				duty = sw_best_duty;
				last_sweep = now;
				hold_until = now + 80;
				t0_ms = hold_until;
				have_prev = 0;
				p_ema = sw_best;
				ema_have = 1;
			}
#endif
			write_out(1, status_word());
			continue;
		}

		if (now < hold_until) {
			write_out(1, status_word());
			continue;
		}

		/* voltage ceiling with hysteresis */
		if (stage == 0) {
			if (vb >= HC_V_LIM_MV)
				stage = 1;
		} else {
			if (vb < HC_V_BULK_MV)
				stage = 0;
		}
		if (stage == 1 && vb > HC_V_LIM_MV - 50) {
			int d = 0;
			if (vb >= HC_V_LIM_MV) {
				d = (vb - (HC_V_LIM_MV - 50)) / 4;
				if (d > 60)
					d = 60;
			}
			duty -= d;
			if (duty < 0)
				duty = 0;
			if (duty > HC_DUTY_MAX)
				duty = HC_DUTY_MAX;
		} else if (i < 15) {
			dir = 1;
			duty += STEP;
			if (duty > HC_DUTY_MAX)
				duty = HC_DUTY_MAX;
		} else if (!have_prev) {
			duty += dir * STEP;
			if (duty < 0)
				duty = 0;
			if (duty > HC_DUTY_MAX)
				duty = HC_DUTY_MAX;
		} else {
			int d = dir;
			int nd = duty + d * STEP;
			d = inc_next(prev_v, prev_i, v, i, d);
			nd = duty + d * STEP;
			if (nd < 0 || nd > HC_DUTY_MAX) {
				d = -d;
				nd = duty + d * STEP;
			}
			if (nd < 0)
				nd = 0;
			if (nd > HC_DUTY_MAX)
				nd = HC_DUTY_MAX;
			dir = d;
			duty = nd;
		}
		have_prev = 1;
		prev_v = v;
		prev_i = i;
#if HC_LEVEL >= 2
		/* 15 % trigger on the power, compare with the smoothed power */
		if (!ema_have) {
			p_ema = p;
			ema_have = 1;
		} else {
			int64_t denom = p_ema > 1000 ? p_ema : 1000;
			int64_t diff = p > p_ema ? p - p_ema : p_ema - p;
			if (diff * 100 > 15 * denom && now - last_sweep > 100 && stage == 0) {
				start_sweep(now);
				write_out(1, status_word());
				continue;
			}
			p_ema += (p - p_ema) / 10;
		}
#endif
		write_out(1, status_word());
	}
	return 0;
}
