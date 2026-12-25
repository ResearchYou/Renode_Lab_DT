/* Zephyr side of the PMU: sleep until GridClock interrupts, then let pmu.c work. Given.
 *
 * Nothing here polls: a loop that waits for a register without sleeping makes the simulation slower than
 * its processor budget, and the run then fails the check run-completes.
 */
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "gridclock.h"
#include "pmu.h"

#define GC_IRQ 62
#define GC_STATUS (*(volatile uint32_t *)0x50000000u)

K_SEM_DEFINE(wake, 0, 1);

static void gridclock_isr(const void *arg)
{
	ARG_UNUSED(arg);
	(void)GC_STATUS; /* reading the status takes the interrupt back */
	k_sem_give(&wake);
}

int main(void)
{
	static const char *const names[] = {"UNSYNC", "LOCKED", "HOLDOVER"};
	uint32_t next_print = 1000u;

	pmu_init();
	IRQ_CONNECT(GC_IRQ, 2, gridclock_isr, NULL, 0);
	irq_enable(GC_IRQ);
	printk("PMU time firmware up\n");
	for (;;) {
		(void)k_sem_take(&wake, K_FOREVER);
		pmu_wake();
		if (gc_uptime_ms() >= next_print) {
			next_print += 1000u;
			printk("%5u ms frames %u requests %u samples %u steps %u offset %lld ns rate %d ppb %s\n",
			       gc_uptime_ms(), pmu_stats.frames, pmu_stats.requests, pmu_stats.samples,
			       pmu_stats.steps, (long long)pmu_stats.offset_ns, (int)pmu_stats.rate_ppb,
			       names[(unsigned int)pmu_stats.quality % 3u]);
		}
	}
	return 0;
}
