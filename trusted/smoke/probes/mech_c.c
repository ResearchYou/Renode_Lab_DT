/* (C) A one-shot timer for the budget, stopped when the job is switched out and armed with
 * the rest when it is switched in (the tracing hooks of CONFIG_TRACING_USER). The handler
 * aborts; a thread creates again.
 */
#include "probe.h"

#ifndef CHARGE_EXTRA
#define CHARGE_EXTRA 1
#endif

static struct k_timer budget;
static K_SEM_DEFINE(over, 0, 1);
static volatile bool armed;
static uint32_t left, since;
static K_THREAD_STACK_DEFINE(sup_stack, 1024);
static struct k_thread sup_thread;

static void arm(void)
{
	since = k_cycle_get_32();
	/* + 1: k_timer_start() counts the tick in progress as the first one */
	k_timer_start(&budget, K_TICKS(k_cyc_to_ticks_ceil32(left) + CHARGE_EXTRA), K_NO_WAIT);
}

void sys_trace_thread_switched_in_user(void)
{
	if (armed && k_current_get() == &lo_thread) {
		arm();
	}
}

void sys_trace_thread_switched_out_user(void)
{
	if (armed && k_current_get() == &lo_thread) {
		uint32_t ran = k_cycle_get_32() - since;

		k_timer_stop(&budget);
		left -= MIN(ran, left);
	}
}

static void on_budget(struct k_timer *timer)
{
	armed = false;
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
	k_timer_init(&budget, on_budget, NULL);
	k_thread_create(&sup_thread, sup_stack, K_THREAD_STACK_SIZEOF(sup_stack), supervisor,
			NULL, NULL, NULL, K_PRIO_COOP(0), 0, K_NO_WAIT);
}

void mech_release(void)
{
	left = k_us_to_cyc_ceil32(lo_budget * 50);
	armed = true;
	arm();
}
