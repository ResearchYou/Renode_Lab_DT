/* (C2) The one-shot timer corrected when it expires: the handler reads what the job really
 * used (runtime statistics), arms again for the rest, or aborts.
 */
#include "probe.h"

static struct k_timer budget;
static K_SEM_DEFINE(over, 0, 1);
static uint64_t base, budget_cycles;
static K_THREAD_STACK_DEFINE(sup_stack, 1024);
static struct k_thread sup_thread;

static uint64_t used(void)
{
	k_thread_runtime_stats_t stats;

	k_thread_runtime_stats_get(&lo_thread, &stats);
	return stats.execution_cycles;
}

static void on_budget(struct k_timer *timer)
{
	uint64_t ran = used() - base;

	if (ran < budget_cycles) {
		k_timer_start(timer, K_TICKS(k_cyc_to_ticks_ceil32(budget_cycles - ran)),
			      K_NO_WAIT);
		return;
	}
	k_thread_abort(&lo_thread);
	k_sem_give(&over);
}

static void supervisor(void *p1, void *p2, void *p3)
{
	for (;;) {
		k_sem_take(&over, K_FOREVER);
		cage_overrun(LO, lo_n);
		k_thread_create(&lo_thread, lo_stack, LO_STACK, lo_job, UINT_TO_POINTER(lo_n + 1),
				NULL, NULL, LO_PRIO, 0, K_NO_WAIT);
	}
}

void mech_init(void)
{
	budget_cycles = k_us_to_cyc_ceil64(lo_budget * 50);
	k_timer_init(&budget, on_budget, NULL);
	k_thread_create(&sup_thread, sup_stack, K_THREAD_STACK_SIZEOF(sup_stack), supervisor,
			NULL, NULL, NULL, K_PRIO_COOP(0), 0, K_NO_WAIT);
}

void mech_release(void)
{
	base = used();
	k_timer_start(&budget, K_TICKS(k_cyc_to_ticks_ceil32(budget_cycles)), K_NO_WAIT);
}
