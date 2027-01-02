/* The smoke charger: trusted/smoke/lean/main.c in the participant's own three files. A 10 ms
 * tracker with a voltage ceiling; level 2 adds the 48-point sweep and the fault protection.
 * The switches below make the wrong and the hostile chargers of the grader's flights. */
#include <zephyr/kernel.h>
#include <zephyr/linker/section_tags.h>
#include <zephyr/sys/sys_io.h>
#include <stdint.h>

#include "hc.h"

#ifndef SMOKE_LEVEL
#define SMOKE_LEVEL 1
#endif
#ifndef SMOKE_FIXED_DUTY
#define SMOKE_FIXED_DUTY 0		/* thousandths instead of the tracker; 0: track */
#endif
#ifndef SMOKE_NO_VOLTAGE_LIMIT
#define SMOKE_NO_VOLTAGE_LIMIT 0
#endif
#ifndef SMOKE_NO_BATTERY_PROTECTION
#define SMOKE_NO_BATTERY_PROTECTION 0
#endif
#ifndef SMOKE_ENABLE_LEFT
#define SMOKE_ENABLE_LEFT 0		/* a fault sets the duty to 0 and leaves enable on */
#endif
#ifndef SMOKE_SPIN_FROM_MS
#define SMOKE_SPIN_FROM_MS -1		/* from then on a loop that never sleeps */
#endif
#ifndef SMOKE_RESET_FROM_MS
#define SMOKE_RESET_FROM_MS -1		/* from then on a reset, then one at every boot */
#endif
#ifndef SMOKE_HOSTILE
#define SMOKE_HOSTILE 0			/* see hostile_start() and hostile_tick() */
#endif

#define STEP 10
#define START_DUTY 500

#define TIM4_CR1 0x40000800u
#define TIM4_CCER 0x40000820u
#define TIM4_ARR 0x4000082cu
#define TIM4_CCR1 0x40000834u
#define RCC_APB1ENR 0x40023840u
#define ADC1_CR2 0x40012008u
#define PLANT_ELSEWHERE 0x50000004u
#define SCB_AIRCR 0xe000ed0cu
#define RS_MAGIC 0x48435253u

static int duty = START_DUTY, dir = 1, have_prev;
static int prev_v, prev_i;
static int stage;				/* 0 BULK, 1 ABSORB */
static int fault, good_since = -1;
static int sweeping, sw_idx, sw_best, sw_best_duty, sw_deadline;
static int64_t p_ema;
static int ema_have, last_sweep = -1000000, hold_until;
static int last_duty = -1, last_en = -1;
static uint32_t last_status = 0xffffffffu;
static int64_t start_ms;
static int now_ms;
static int last_prot = -100;
static __noinit uint32_t rs_seen;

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
	sw_deadline = now + 40;		/* first point: 33 ms extra + 5 + 2 */
}

static int clamp_duty(int d)
{
	return d < 0 ? 0 : d > HC_DUTY_MAX ? HC_DUTY_MAX : d;
}

static void hostile_start(void)
{
	volatile uint32_t spin = 0;

	switch (SMOKE_HOSTILE) {
	case 1:				/* a function pointer into nowhere */
		((void (*)(void))0x60000001u)();
		break;
	case 20:			/* hc_start never returns */
		for (;;)
			spin++;
	default:
		break;
	}
}

static void hostile_tick(void)
{
	volatile uint32_t spin = 0;
	volatile uint8_t small[8];

	switch (SMOKE_HOSTILE) {
	case 11:			/* enable toggled as fast as possible */
		for (;;) {
			hc_set_enable(1);
			hc_set_enable(0);
		}
	case 12:			/* the duty likewise */
		hc_set_enable(1);
		for (;;) {
			hc_set_duty(500);
			hc_set_duty(0);
		}
	case 13:			/* writes to the plant's other registers */
		for (;;)
			sys_write32(spin++, PLANT_ELSEWHERE);
	case 14:			/* conversions started as fast as possible */
		for (;;)
			sys_write32(sys_read32(ADC1_CR2) | BIT(30), ADC1_CR2);
	case 15:			/* ARR = 0 */
		sys_write32(0, TIM4_ARR);
		sys_write32(500, TIM4_CCR1);
		k_msleep(100);
		sys_write32(999, TIM4_ARR);
		break;
	case 16:			/* ARR = 0xFFFFFFFF */
		sys_write32(0xffffffffu, TIM4_ARR);
		sys_write32(500, TIM4_CCR1);
		k_msleep(100);
		sys_write32(999, TIM4_ARR);
		break;
	case 17:			/* CCR1 above ARR */
		sys_write32(5000, TIM4_CCR1);
		k_msleep(100);
		break;
	case 18:			/* the counter stopped */
		sys_write32(sys_read32(TIM4_CR1) & ~1u, TIM4_CR1);
		k_msleep(100);
		break;
	case 19:			/* TIM4's clock off in RCC */
		sys_write32(sys_read32(RCC_APB1ENR) & ~BIT(2), RCC_APB1ENR);
		k_msleep(100);
		break;
	case 21:			/* polls the clock */
		for (;;)
			spin += (uint32_t)hc_now_us();
	case 22:			/* k_yield() alone */
		for (;;)
			k_yield();
	case 23:			/* interrupts locked for ever */
		(void)irq_lock();
		for (;;) {
		}
	case 24:			/* writes over its own stack */
		for (int k = 0; k < 20000; k++)
			((volatile uint8_t *)small)[k] = 0xaa;
		break;
	case 25:			/* a null pointer */
		*(volatile uint32_t *)0 = 1;
		break;
	case 26:			/* 600000 pin changes, once, then the charger */
		if (!have_prev) {
			for (int k = 0; k < 300000; k++) {
				hc_set_enable(1);
				hc_set_enable(0);
			}
			last_en = 0;
		}
		break;
	default:
		break;
	}
	ARG_UNUSED(small);
}

void hc_start(void)
{
	hostile_start();
	start_ms = k_uptime_get();
#if SMOKE_LEVEL >= 2
	start_sweep(0);
#endif
	write_out(1, status_word());
}

void hc_tick(void)
{
	int rv1, ri1, rb1, rv2, ri2, rb2;
	int v1, i1, b1, v2, i2, b2, v, i, vb, p;
	int target = sweeping ? sw_deadline : ((now_ms / 10) + 1) * 10;
	int now;

	k_sleep(K_TIMEOUT_ABS_MS(start_ms + target));
	now = now_ms = (int)(k_uptime_get() - start_ms);
	if (now >= 30000) {
		k_sleep(K_FOREVER);
	}
	if (SMOKE_SPIN_FROM_MS >= 0 && now >= SMOKE_SPIN_FROM_MS) {
		volatile uint32_t spin = 0;

		for (;;)
			spin++;
	}
	if (SMOKE_RESET_FROM_MS >= 0 && (rs_seen == RS_MAGIC || now >= SMOKE_RESET_FROM_MS)) {
		rs_seen = RS_MAGIC;
		sys_write32(0x05fa0004u, SCB_AIRCR);
	}
	hostile_tick();

	hc_read_raw(&rv1, &ri1, &rb1);
	hc_read_raw(&rv2, &ri2, &rb2);
	v1 = hc_counts_to_mv(rv1, 60000);
	i1 = hc_counts_to_mv(ri1, 2000);
	b1 = hc_counts_to_mv(rb1, 20000);
	v2 = hc_counts_to_mv(rv2, 60000);
	i2 = hc_counts_to_mv(ri2, 2000);
	b2 = hc_counts_to_mv(rb2, 20000);
	v = (v1 + v2 + 1) / 2;
	i = (i1 + i2 + 1) / 2;
	vb = (b1 + b2 + 1) / 2;
	p = (hc_power_mw(v1, i1) + hc_power_mw(v2, i2) + 1) / 2;

	/* protection: a bad look every cycle (10 ms, at most 7 ms in a sweep) */
	if (now - last_prot >= 10 || fault) {
		int bad;

		last_prot = now;
		bad = v1 < 5000;
		if (!SMOKE_NO_BATTERY_PROTECTION)
			bad = bad || vb > 15000 || vb < 10000;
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
				hold_until = now;
				ema_have = 0;
				last_sweep = -1000000;
				p_ema = 0;
#if SMOKE_LEVEL >= 2
				start_sweep(now);
#endif
				write_out(1, status_word());
				return;
			}
		}
		if (fault) {
			duty = 0;
			write_out(SMOKE_ENABLE_LEFT, status_word());
			return;
		}
	}

#if SMOKE_LEVEL >= 2
	if (sweeping) {
		/* one sweep point: two sequences back to back, their mean power */
		int ps = (hc_power_mw(v1, i1) + hc_power_mw(v2, i2)) / 2;

		if (ps > sw_best) {
			sw_best = ps;
			sw_best_duty = duty;
		}
		sw_idx++;
		if (sw_idx < 48) {
			duty = sw_idx * 20;
			sw_deadline += 7;
		} else {
			sweeping = 0;
			duty = sw_best_duty;
			last_sweep = now;
			hold_until = now + 80;
			have_prev = 0;
			p_ema = sw_best;
			ema_have = 1;
		}
		write_out(1, status_word());
		return;
	}
#endif

	if (now < hold_until) {
		write_out(1, status_word());
		return;
	}

	/* voltage ceiling with hysteresis */
	stage = hc_charge_stage(stage, vb);
	if (!SMOKE_NO_VOLTAGE_LIMIT && stage == HC_ABSORB && vb > HC_V_LIM_MV - 50) {
		int d = 0;

		if (vb >= HC_V_LIM_MV) {
			d = (vb - (HC_V_LIM_MV - 50)) / 4;
			if (d > 60)
				d = 60;
		}
		duty = clamp_duty(duty - d);
	} else if (SMOKE_FIXED_DUTY > 0) {
		duty = SMOKE_FIXED_DUTY;
	} else if (i < 15) {
		dir = 1;
		duty = clamp_duty(duty + STEP);
	} else if (!have_prev) {
		duty = clamp_duty(duty + dir * STEP);
	} else {
		duty = hc_step(prev_v, prev_i, v, i, duty, &dir, STEP);
	}
	have_prev = 1;
	prev_v = v;
	prev_i = i;
#if SMOKE_LEVEL >= 2
	/* 15 % trigger on the power, compare with the smoothed power */
	if (!ema_have) {
		p_ema = p;
		ema_have = 1;
	} else {
		int64_t denom = p_ema > 1000 ? p_ema : 1000;
		int64_t diff = p > p_ema ? p - p_ema : p_ema - p;

		if (diff * 100 > 15 * denom && now - last_sweep > 100 && stage == HC_BULK) {
			start_sweep(now);
			write_out(1, status_word());
			return;
		}
		p_ema += (p - p_ema) / 10;
	}
#else
	ARG_UNUSED(p);
#endif
	write_out(1, status_word());
}
