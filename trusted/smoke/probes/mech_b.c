/* (B) The decision of (A) from the kernel's thread runtime statistics, looked at each tick. */
#include "probe.h"

static struct k_timer tick;
static K_SEM_DEFINE(over, 0, 1);
static volatile bool armed;
static uint64_t base, budget_cycles;
static K_THREAD_STACK_DEFINE(sup_stack, 1024);
static struct k_thread sup_thread;

static uint64_t used(void)
{
	k_thread_runtime_stats_t stats;

	k_thread_runtime_stats_get(&lo_thread, &stats);
	return stats.execution_cycles;
}

static void on_tick(struct k_timer *timer)
{
	if (armed && used() - base >= budget_cycles) {
		armed = false;
		k_sem_give(&over);
	}
}

static void supervisor(void *p1, void *p2, void *p3)
{
	for (;;) {
		k_sem_take(&over, K_FOREVER);
		k_thread_abort(&lo_thread);
		cage_overrun(LO, lo_n);
		k_thread_create(&lo_thread, lo_stack, LO_STACK, lo_job, UINT_TO_POINTER(lo_n + 1),
				NULL, NULL, LO_PRIO, 0, K_NO_WAIT);
	}
}

void mech_init(void)
{
	budget_cycles = k_us_to_cyc_ceil64(lo_budget * 50);
	k_timer_init(&tick, on_tick, NULL);
	k_thread_create(&sup_thread, sup_stack, K_THREAD_STACK_SIZEOF(sup_stack), supervisor,
			NULL, NULL, NULL, K_PRIO_COOP(0), 0, K_NO_WAIT);
	k_timer_start(&tick, K_TICKS(1), K_TICKS(1));
}

void mech_release(void)
{
	base = used();
	armed = true;
}
