/* RailLock harness: the desk registers (0x50000000), the outputs PD0..PD9 (P1 drive, P1
 * direction, P2 drive, P2 direction, green SW SE M1 L1 M2 L2) and the inputs PE0..PE9 (track
 * circuits AW T1 M L T2 AE, then P1 normal, P1 reverse, P2 normal, P2 reverse). */
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/sys_io.h>

#include "rl.h"

#define DESK 0x50000000u
#define R_OP    0x00
#define R_ROUTE 0x04
#define R_ST    0x08
#define R_REQ   0x0C
#define R_LOCKS 0x10
#define R_ANS_N 0x14

#define RCC_AHB1ENR 0x40023830u
#define GPIOD_BASE_ 0x40020C00u
#define GPIOE_BASE_ 0x40021000u
#define MODER 0x00
#define IDR   0x10
#define BSRR  0x18

static void pin(int bit, int val)
{
	sys_write32(val ? (1u << bit) : (1u << (bit + 16)), GPIOD_BASE_ + BSRR);
}

void rl_bench_init(void)
{
	uint32_t m;

	sys_write32(sys_read32(RCC_AHB1ENR) | (1u << 3) | (1u << 4), RCC_AHB1ENR);
	sys_write32(0x3ffu << 16, GPIOD_BASE_ + BSRR);          /* all outputs low */
	m = sys_read32(GPIOD_BASE_ + MODER);
	for (int i = 0; i < 10; i++) {
		m = (m & ~(3u << (2 * i))) | (1u << (2 * i));
	}
	sys_write32(m, GPIOD_BASE_ + MODER);
	sys_write32(sys_read32(GPIOE_BASE_ + MODER) & ~0x000fffffu, GPIOE_BASE_ + MODER);
	printk("RL_BOOT in=%03x\n", (unsigned int)(sys_read32(GPIOE_BASE_ + IDR) & 0x3ffu));
}

uint64_t rl_now_us(void)
{
	return k_ticks_to_us_floor64((uint64_t)k_uptime_ticks());
}

int rl_tc(int section)
{
	return (int)((sys_read32(GPIOE_BASE_ + IDR) >> section) & 1u);
}

int rl_det(int point, int reverse)
{
	return (int)((sys_read32(GPIOE_BASE_ + IDR) >> (6 + 2 * point + (reverse ? 1 : 0))) & 1u);
}

int rl_request(struct rl_request *req)
{
	uint32_t op = sys_read32(DESK + R_OP);

	if (op == 0) {
		return 0;
	}
	req->op = (int)op;
	req->n = sys_read32(DESK + R_REQ);
	req->route = (int)sys_read32(DESK + R_ROUTE);
	return 1;
}

void rl_answer(uint32_t n, enum rl_answer st)
{
	sys_write32(n, DESK + R_ANS_N);
	sys_write32((uint32_t)st, DESK + R_ST);
}

void rl_drive(int point, int on, int reverse)
{
	if (on) {
		pin(2 * point + 1, reverse);
	}
	pin(2 * point, on);
}

void rl_green(int signal, int on)
{
	pin(4 + signal, on);
}

void rl_locks(unsigned int mask)
{
	sys_write32(mask, DESK + R_LOCKS);
}
