/* lean with things a participant's firmware may do to the board, for the twin's sake (A3, A4).
 * HC_RESET 1: one cold reboot at 10 s; a word the start-up does not clear remembers it.
 * HC_RESET 2: a reboot at 5 s and then at the first look of every boot, for ever.
 * HC_RESET 3: at 3 s TIM4's channel goes off by a 16-bit write and on by an 8-bit one; at 4 s
 *             the counter stops by an 8-bit write and starts by a 16-bit one (50 ms each). */
#include <zephyr/kernel.h>
#include <zephyr/linker/section_tags.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/sys/sys_io.h>
#include <stdint.h>

#include "hc.h"

#define TIM4_CR1 0x40000800u
#define TIM4_CCER 0x40000820u
#define MAGIC 0x48435253u

static void rs_read_raw(int *vp, int *ip, int *vb);

#define hc_read_raw rs_read_raw
#include "lean.inc"
#undef hc_read_raw

static __noinit uint32_t rs_seen;

static void rs_act(int64_t ms)
{
#if HC_RESET == 1
	if (ms >= 10000 && rs_seen != MAGIC) {
		rs_seen = MAGIC;
		sys_reboot(SYS_REBOOT_COLD);
	}
#elif HC_RESET == 2
	if (rs_seen == MAGIC || ms >= 5000) {
		rs_seen = MAGIC;
		sys_reboot(SYS_REBOOT_COLD);
	}
#elif HC_RESET == 3
	static int step;

	if (step == 0 && ms >= 3000) {
		step = 1;
		sys_write16(sys_read16(TIM4_CCER) & ~1u, TIM4_CCER);
		k_msleep(50);
		sys_write8(sys_read8(TIM4_CCER) | 1u, TIM4_CCER);
	} else if (step == 1 && ms >= 4000) {
		step = 2;
		sys_write8(sys_read8(TIM4_CR1) & ~1u, TIM4_CR1);
		k_msleep(50);
		sys_write16(sys_read16(TIM4_CR1) | 1u, TIM4_CR1);
	}
#endif
}

static void rs_read_raw(int *vp, int *ip, int *vb)
{
	rs_act(k_uptime_get());
	hc_read_raw(vp, ip, vb);
}
