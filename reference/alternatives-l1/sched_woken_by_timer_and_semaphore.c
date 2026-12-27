/* Accepted alternative woken_by_timer_and_semaphore: a job waits for its release on a semaphore that a k_timer gives. */
#include <zephyr/kernel.h>

#include "cage.h"
#include "sched.h"

#define STACK 1024

static struct cage_table table;
static int64_t t0;
static K_THREAD_STACK_ARRAY_DEFINE(stacks, CAGE_JOBS, STACK);
static struct k_thread threads[CAGE_JOBS];

static struct k_timer alarms[CAGE_JOBS];
static struct k_sem wake[CAGE_JOBS];

static void on_alarm(struct k_timer *timer)
{
	k_sem_give(&wake[timer - alarms]);
}

static void wait_until(int j, int64_t due)
{
	k_timer_start(&alarms[j], K_TIMEOUT_ABS_TICKS(due), K_NO_WAIT);
	k_sem_take(&wake[j], K_FOREVER);
}

static void job(void *p1, void *p2, void *p3)
{
	int j = POINTER_TO_INT(p1);

	for (uint32_t n = 0;; n++) {
		wait_until(j, sched_release_tick(t0, table.period_ticks[j], n));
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
	for (int j = 0; j < CAGE_JOBS; j++) {
		k_sem_init(&wake[j], 0, 1);
		k_timer_init(&alarms[j], on_alarm, NULL);
	}
	t0 = cage_start();
	for (int pos = 0; pos < CAGE_JOBS; pos++) {
		int j = order[pos];

		k_thread_create(&threads[j], stacks[j], STACK, job, INT_TO_POINTER(j), NULL, NULL,
				K_PRIO_PREEMPT(pos + 1), 0, K_NO_WAIT);
	}
	k_sleep(K_FOREVER);
}
