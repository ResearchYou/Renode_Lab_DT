/* One thread a job, deadline-monotonic priorities, absolute sleeps to the grid. */
#include <zephyr/kernel.h>

#include "cage.h"
#include "sched.h"

#define STACK 1024

static struct cage_table table;
static int64_t t0;
static K_THREAD_STACK_ARRAY_DEFINE(stacks, CAGE_JOBS, STACK);
static struct k_thread threads[CAGE_JOBS];

static void job(void *p1, void *p2, void *p3)
{
	int j = POINTER_TO_INT(p1);

	for (uint32_t n = 0;; n++) {
		k_sleep(K_TIMEOUT_ABS_TICKS(sched_release_tick(t0, table.period_ticks[j], n)));
		cage_begin(j, n);
		while (cage_step(j) != CAGE_DONE) {
		}
	}
}

void sched_on_command(int mode)
{
	ARG_UNUSED(mode);
}

void sched_run(void)
{
	uint8_t order[CAGE_JOBS];
	uint32_t cost[CAGE_JOBS], period[CAGE_JOBS], deadline[CAGE_JOBS], resp[CAGE_JOBS];
	bool ok = false;

	while (!ok) {
		cage_table_next(&table);
		for (int j = 0; j < CAGE_JOBS; j++) {
			cost[j] = table.budget_steps[j] * table.step_us;
			period[j] = table.period_ticks[j] * CAGE_TICK_US;
			deadline[j] = table.deadline_ticks[j] * CAGE_TICK_US;
		}
		sched_dm_order(deadline, order);
		ok = sched_response_times(cost, period, deadline, order, resp);
		cage_analysis(order, resp, ok);
	}
	t0 = cage_start();
	for (int pos = 0; pos < CAGE_JOBS; pos++) {
		int j = order[pos];

		k_thread_create(&threads[j], stacks[j], STACK, job, INT_TO_POINTER(j), NULL, NULL,
				K_PRIO_PREEMPT(pos + 1), 0, K_NO_WAIT);
	}
	k_sleep(K_FOREVER);
}
