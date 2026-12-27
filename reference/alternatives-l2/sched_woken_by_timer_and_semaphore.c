/* Accepted alternative woken_by_timer_and_semaphore: a job waits for its release on a semaphore that a k_timer gives. */
#include <zephyr/kernel.h>

#include "cage.h"
#include "sched.h"

#define STACK 1024

static struct cage_table table;
static int64_t t0;
static K_THREAD_STACK_ARRAY_DEFINE(stacks, CAGE_JOBS, STACK);
static struct k_thread threads[CAGE_JOBS];
static struct k_spinlock lock;
static struct sched_window overruns;
static int mode, mode_before;
static int64_t mode_since;	/* the tick of the last change */

static void set_mode(int to)
{
	k_spinlock_key_t key = k_spin_lock(&lock);

	if (to != mode) {
		mode_before = mode;
		mode = to;
		mode_since = k_uptime_ticks();
	}
	if (to == 0) {
		overruns.len = 0;
	}
	k_spin_unlock(&lock, key);
}

/* a release belongs to the table that is active at its grid time, however late it starts */
static bool owed(int j, uint32_t n, int64_t due)
{
	k_spinlock_key_t key = k_spin_lock(&lock);
	int at = due >= mode_since ? mode : mode_before;

	k_spin_unlock(&lock, key);
	return sched_release_owed(table.period_ticks[j],
				  at ? table.emerg_ticks[j] : table.period_ticks[j], n);
}

static void overrun(int j, uint32_t n)
{
	k_spinlock_key_t key;
	bool trip;

	cage_overrun(j, n);
	key = k_spin_lock(&lock);
	trip = sched_window_push(&overruns, k_uptime_ticks(), table.window_ticks, table.k);
	k_spin_unlock(&lock, key);
	if (trip) {
		set_mode(1);
	}
}

/* false: the budget is used up and the release is not done */
static bool work(int j)
{
	for (uint32_t i = 0; i < table.budget_steps[j]; i++) {
		if (cage_step(j) == CAGE_DONE) {
			return true;
		}
	}
	return false;
}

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
		int64_t due = sched_release_tick(t0, table.period_ticks[j], n);

		/* a late release starts at once: an absolute sleep to a past tick takes a tick */
		if (k_uptime_ticks() < due) {
			wait_until(j, due);
		}
		if (!owed(j, n, due)) {
			continue;
		}
		cage_begin(j, n);
		if (!work(j)) {
			overrun(j, n);
		} else if (k_uptime_ticks() >= due + table.deadline_ticks[j]) {
			cage_miss(j, n);
		}
	}
}

void sched_on_command(int to)
{
	set_mode(to);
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
