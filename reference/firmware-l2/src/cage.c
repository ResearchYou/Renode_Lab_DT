/* The given cage.c: the only way to the bench (registers of trusted/renode/OvenBench.cs). */
#include <zephyr/kernel.h>
#include <zephyr/irq.h>
#include <zephyr/sys/sys_io.h>

#include "cage.h"
#include "sched.h"

#ifndef CAGE_STEP_ITERS
#define CAGE_STEP_ITERS 1000
#endif

#define BENCH 0x50000000u
#define R_TABLE_SEQ 0x00
#define R_STEP_US 0x04
#define R_WINDOW_K 0x08
#define R_WINDOW_TICKS 0x0C
#define R_CRITICAL 0x10
#define R_PERIOD 0x20
#define R_DEADLINE 0x30
#define R_BUDGET 0x40
#define R_EMERG 0x50
#define R_AN_ORDER 0x60
#define R_AN_R 0x64
#define R_AN_OK 0x74
#define R_START 0x78
#define R_BEGIN 0x80
#define R_ANSWER 0x90
#define R_TOKEN 0xA0
#define R_OVERRUN 0xB0
#define R_MISS 0xC0
#define R_MODE 0xD0
#define R_IRQ_ACK 0xD4
#define R_BUS_WAIT 0xE0
#define R_SPIN 0xF0

#define TOKEN_MASK 0x1FFFFFFFu
#define TOKEN_DONE 0x80000000u
#define TOKEN_WAIT 0x40000000u
#define TOKEN_SPIN 0x20000000u

static uint32_t token[CAGE_JOBS];
static uint32_t seen_seq = UINT32_MAX;

static inline uint32_t rd(uint32_t reg)
{
	return sys_read32(BENCH + reg);
}

static inline void wr(uint32_t reg, uint32_t value)
{
	sys_write32(value, BENCH + reg);
}

static uint32_t __noinline cage_mix(uint32_t x)
{
	for (uint32_t i = 0; i < CAGE_STEP_ITERS; i++) {
		x = (x ^ (x >> 15)) * 0x2C1B3C6Du + i;
	}
	return x;
}

bool cage_table_next(struct cage_table *t)
{
	uint32_t seq = rd(R_TABLE_SEQ);

	if (seq == seen_seq) {
		return false;
	}
	seen_seq = seq;
	for (int j = 0; j < CAGE_JOBS; j++) {
		t->period_ticks[j] = rd(R_PERIOD + 4 * j);
		t->deadline_ticks[j] = rd(R_DEADLINE + 4 * j);
		t->budget_steps[j] = rd(R_BUDGET + 4 * j);
		t->emerg_ticks[j] = rd(R_EMERG + 4 * j);
	}
	t->step_us = rd(R_STEP_US);
	t->k = rd(R_WINDOW_K);
	t->window_ticks = rd(R_WINDOW_TICKS);
	t->critical = rd(R_CRITICAL);
	return true;
}

void cage_analysis(const uint8_t order[CAGE_JOBS], const uint32_t resp_us[CAGE_JOBS], bool ok)
{
	wr(R_AN_ORDER, order[0] | order[1] << 2 | order[2] << 4 | order[3] << 6);
	for (int j = 0; j < CAGE_JOBS; j++) {
		wr(R_AN_R + 4 * j, resp_us[j]);
	}
	wr(R_AN_OK, ok);
}

/* Waits for a tick, writes START and returns the tick two ticks later: an absolute sleep to
 * the tick in progress waits for the next one, so release 0 must not be due now. */
int64_t cage_start(void)
{
	int64_t tick = k_uptime_ticks() + 1;

	k_sleep(K_TIMEOUT_ABS_TICKS(tick));
	wr(R_START, 1);
	return tick + 2;
}

void cage_begin(int job, uint32_t n)
{
	wr(R_BEGIN + 4 * job, n);
	token[job] = rd(R_TOKEN + 4 * job);
}

enum cage_result cage_step(int job)
{
	uint32_t x = token[job];

	if (x & TOKEN_WAIT) {
		k_sleep(K_USEC(rd(R_BUS_WAIT + 4 * job)));
	}
	if (x & TOKEN_SPIN) {
		/* stuck inside the step: the drawn release that never returns */
		for (uint32_t v = x & TOKEN_MASK;;) {
			v = cage_mix(v);
			wr(R_SPIN + 4 * job, v);
		}
	}
	wr(R_ANSWER + 4 * job, cage_mix(x & TOKEN_MASK));
	x = rd(R_TOKEN + 4 * job);
	token[job] = x;
	return x & TOKEN_DONE ? CAGE_DONE : CAGE_MORE;
}

void cage_overrun(int job, uint32_t n)
{
	wr(R_OVERRUN + 4 * job, n);
}

void cage_miss(int job, uint32_t n)
{
	wr(R_MISS + 4 * job, n);
}

static void bench_isr(const void *arg)
{
	ARG_UNUSED(arg);
	int mode = rd(R_MODE);

	wr(R_IRQ_ACK, 1);
	sched_on_command(mode);
}

void cage_irq_init(void)
{
	IRQ_CONNECT(CAGE_IRQ, 1, bench_isr, NULL, 0);
	irq_enable(CAGE_IRQ);
}
