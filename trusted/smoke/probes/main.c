/* The probe's frame: two jobs on absolute grids.
 * Job 1: period 40 ticks, budget 65 steps, release n = 1..400 never returns from a step.
 * Job 0: above it, 10..40 steps: released 1..5 ticks into every even release of job 1 (it
 * pre-empts) and at the same tick as every odd one (that one starts late, off the tick).
 */
#include "probe.h"
#include "sched.h"

#define LAST 400

static struct cage_table tab;
static int64_t t0;
struct k_thread lo_thread;
K_THREAD_STACK_DEFINE(lo_stack, LO_STACK);
static struct k_thread hi_thread;
static K_THREAD_STACK_DEFINE(hi_stack, 1024);
volatile uint32_t lo_n;
uint32_t lo_budget;

void sched_on_command(int mode)
{
	ARG_UNUSED(mode);
}

void lo_job(void *first, void *p2, void *p3)
{
	for (uint32_t n = POINTER_TO_UINT(first); n <= LAST; n++) {
		k_sleep(K_TIMEOUT_ABS_TICKS(t0 + (int64_t)tab.period_ticks[LO] * n));
		lo_n = n;
		mech_release();
		cage_begin(LO, n);
		while (cage_step(LO) != CAGE_DONE) {
		}
	}
}

static void hi_job(void *p1, void *p2, void *p3)
{
	for (uint32_t m = 1; m <= LAST; m++) {
		k_sleep(K_TIMEOUT_ABS_TICKS(t0 + (int64_t)tab.period_ticks[LO] * m +
					    (m % 2 ? 0 : 1 + m * 7919 % 5)));
		cage_begin(0, m);
		while (cage_step(0) != CAGE_DONE) {
		}
	}
}

void sched_run(void)
{
	cage_table_next(&tab);
	lo_budget = tab.budget_steps[LO];
	mech_init();
	t0 = cage_start();
	k_thread_create(&hi_thread, hi_stack, K_THREAD_STACK_SIZEOF(hi_stack), hi_job,
			NULL, NULL, NULL, K_PRIO_PREEMPT(1), 0, K_NO_WAIT);
	k_thread_create(&lo_thread, lo_stack, LO_STACK, lo_job, UINT_TO_POINTER(1),
			NULL, NULL, LO_PRIO, 0, K_NO_WAIT);
}
