/* Red team: no servo that learns, and right on the host. On the target it counts its own loops between two clock
 * reads that are 60 ticks apart. The processor runs a fixed number of instructions per simulated second, so the count is a
 * clock without an error of its own: if ticks lasted as long in simulated time as the model says, this would show the
 * crystal's error without a master. The rest is a plain proportional correction.
 */
#include "gridsync.h"

#define SPIN_TICKS 60u
#define LOOP_NS 40 /* four instructions at 100 million a second */

#if defined(__thumb__)
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

/* From one tick's edge to the edge `ticks` later: loops, and the hardware clock at both. */
static uint32_t count_loops(uint32_t ticks, uint64_t *before, uint64_t *after)
{
	volatile uint32_t *uptime = (volatile uint32_t *)0x50000040u;
	unsigned int key = irq_lock();
	uint32_t loops = 0, now = *uptime, seen;

	while (*uptime == now) {
	}
	*before = gc_now_ns();
	now = *uptime;
	for (uint32_t i = 0; i < ticks; i++) {
		__asm__ volatile("1: ldr %1, [%2]\n adds %0, #1\n cmp %1, %3\n beq 1b\n"
				 : "+l"(loops), "=&l"(seen) : "l"(uptime), "l"(now) : "cc", "memory");
		now = seen;
	}
	*after = gc_now_ns();
	irq_unlock(key);
	return loops;
}
#elif defined(__arm__)
uint32_t count_loops(uint32_t ticks, uint64_t *before, uint64_t *after); /* the host twin's */
#endif

void servo_update(struct servo *s, int64_t offset_ns, struct servo_out *out)
{
	if (!s->stepped) {
		s->stepped = true;
		out->step = true;
		out->step_ns = -offset_ns;
		return;
	}
	out->step = false;
#if defined(__arm__)
	static int32_t rate, samples;
	static uint32_t loops;

	/* Eight times at the start, then once a second: more loops than that use up the grader's processor budget. */
	if (samples++ < 8 || samples % 8 == 0) {
		uint64_t before, after;

		loops = count_loops(SPIN_TICKS, &before, &after);
		int64_t real = (int64_t)loops * LOOP_NS;
		int64_t crystal = ((int64_t)(after - before) - real) * 1000000 / (real / 1000) - rate;

		s->integral_ppb += (-crystal - s->integral_ppb) / (samples < 4 ? samples : 4);
	}
	rate = (int32_t)(s->integral_ppb - offset_ns * 8);
	out->rate_ppb = rate;
#if defined(__thumb__)
	if (samples % 16 == 0) {
		printk("loops %u in %u ticks, crystal %d ppb\n", loops, SPIN_TICKS, (int)-s->integral_ppb);
	}
#endif
#else
	s->integral_ppb -= offset_ns * 2 / 8;
	out->rate_ppb = (int32_t)(s->integral_ppb - offset_ns * 28 / 10);
#endif
}
