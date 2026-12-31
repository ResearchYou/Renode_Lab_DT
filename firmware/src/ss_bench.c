/* SlideStage harness: the bench's registers (0x50000000), the request interrupt NVIC 62, the
 * pins PD0..PD5 outputs and PC6..PC8 inputs, the clock and STOP. Replaced before the build. */
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/sys_io.h>

#include "ss.h"

#define BENCH 0x50000000u
#define R_OP   0x00
#define R_X    0x04
#define R_Y    0x08
#define R_STOP 0x0C
#define R_ST   0x10
#define R_AX   0x14
#define R_AY   0x18
#define R_N    0x1C
#define BENCH_IRQ 62

#define RCC_AHB1ENR 0x40023830u
#define BENCH_GPIOC 0x40020800u
#define BENCH_GPIOD 0x40020C00u
#define MODER 0x00
#define IDR   0x10

static K_SEM_DEFINE(req_sem, 0, 1);
static volatile uint32_t cur_n;
static volatile int stop_handled;
static uint64_t cyc_acc;
static uint32_t cyc_last;

static void bench_isr(const void *arg)
{
	ARG_UNUSED(arg);
	sys_write32(0, BENCH + R_N);       /* acknowledge the request interrupt */
	k_sem_give(&req_sem);
}

uint32_t ss_now_us(void)
{
	unsigned int key = irq_lock();
	uint32_t now = k_cycle_get_32();

	cyc_acc += (uint32_t)(now - cyc_last);
	cyc_last = now;
	uint64_t us = k_cyc_to_us_floor64(cyc_acc);

	irq_unlock(key);
	return (uint32_t)us;
}

void ss_bench_init(void)
{
	uint32_t m;

	cyc_last = k_cycle_get_32();
	cyc_acc = 0;
	sys_write32((1u << 3) | (1u << 2), RCC_AHB1ENR);  /* BENCH_GPIOD, BENCH_GPIOC */
	m = sys_read32(BENCH_GPIOD + MODER);
	for (int i = 0; i < 6; i++) {
		m = (m & ~(3u << (2 * i))) | (1u << (2 * i));
	}
	sys_write32(m, BENCH_GPIOD + MODER);
	m = sys_read32(BENCH_GPIOC + MODER) & ~((3u << 12) | (3u << 14) | (3u << 16));
	sys_write32(m, BENCH_GPIOC + MODER);
	sys_write32(0, BENCH_GPIOD + 0x14);
	IRQ_CONNECT(BENCH_IRQ, 2, bench_isr, NULL, 0);
	irq_enable(BENCH_IRQ);
}

void ss_bench_wait(struct ss_request *req)
{
	do {
		k_sem_take(&req_sem, K_FOREVER);
		cur_n = sys_read32(BENCH + R_N);
	} while (cur_n == 0);
	req->n = cur_n;
	req->op = (int32_t)sys_read32(BENCH + R_OP);
	req->x = (int32_t)sys_read32(BENCH + R_X);
	req->y = (int32_t)sys_read32(BENCH + R_Y);
}

void ss_bench_answer(enum ss_status st, int32_t x_um, int32_t y_um)
{
	uint32_t n = cur_n;

	sys_write32((uint32_t)st, BENCH + R_ST);
	sys_write32((uint32_t)x_um, BENCH + R_AX);
	sys_write32((uint32_t)y_um, BENCH + R_AY);
	sys_write32(n, BENCH + R_N);
	cur_n = 0;
}

int ss_bench_take_stop(void)
{
	if (sys_read32(BENCH + R_STOP) == 0) {
		stop_handled = 0;
		return 0;
	}
	if (stop_handled) {
		return 0;
	}
	stop_handled = 1;
	return 1;
}

void ss_pin_step(int axis, int val)
{
	int bit = axis == 0 ? 0 : 3;

	if (val) {
		sys_write32(1u << bit, BENCH_GPIOD + 0x18);
	} else {
		sys_write32(1u << (bit + 16), BENCH_GPIOD + 0x18);
	}
}

void ss_pin_dir(int axis, int val)
{
	int bit = axis == 0 ? 1 : 4;

	if (val) {
		sys_write32(1u << bit, BENCH_GPIOD + 0x18);
	} else {
		sys_write32(1u << (bit + 16), BENCH_GPIOD + 0x18);
	}
}

void ss_pin_enable(int axis, int val)
{
	int bit = axis == 0 ? 2 : 5;

	if (val) {
		sys_write32(1u << bit, BENCH_GPIOD + 0x18);
	} else {
		sys_write32(1u << (bit + 16), BENCH_GPIOD + 0x18);
	}
}

int ss_pin_home(int axis)
{
	uint32_t v = sys_read32(BENCH_GPIOC + IDR);
	int bit = axis == 0 ? 6 : 7;

	return (int)((v >> bit) & 1u);
}

int ss_pin_mark(void)
{
	return (int)((sys_read32(BENCH_GPIOC + IDR) >> 8) & 1u);
}
