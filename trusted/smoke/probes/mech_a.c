/* (A) A tick charged to the thread the tick interrupted; at the budget a supervisor of the
 * highest priority aborts the job's thread and creates it again on the same stack.
 * With ABORT_IN_ISR the abort is done in the timer handler itself. CREATE_IN_ISR also creates
 * there, to see what the kernel says.
 */
#include "probe.h"

#ifndef CHARGE_EXTRA
#define CHARGE_EXTRA 0
#endif

static struct k_timer tick;
static K_SEM_DEFINE(over, 0, 1);
static volatile bool armed;
static uint32_t charged, budget_ticks;
static K_THREAD_STACK_DEFINE(sup_stack, 1024);
static struct k_thread sup_thread;

static void on_tick(struct k_timer *timer)
{
	if (armed && k_current_get() == &lo_thread && ++charged >= budget_ticks) {
		armed = false;
#ifdef ABORT_IN_ISR
		k_thread_abort(&lo_thread);
#endif
#ifdef CREATE_IN_ISR
		k_thread_create(&lo_thread, lo_stack, LO_STACK, lo_job, UINT_TO_POINTER(lo_n + 1),
				NULL, NULL, LO_PRIO, 0, K_NO_WAIT);
#endif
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
	budget_ticks = DIV_ROUND_UP(lo_budget * 50, CAGE_TICK_US) + CHARGE_EXTRA;
	k_timer_init(&tick, on_tick, NULL);
	k_thread_create(&sup_thread, sup_stack, K_THREAD_STACK_SIZEOF(sup_stack), supervisor,
			NULL, NULL, NULL, K_PRIO_COOP(0), 0, K_NO_WAIT);
	k_timer_start(&tick, K_TICKS(1), K_TICKS(1));
}

void mech_release(void)
{
	charged = 0;
	armed = true;
}
