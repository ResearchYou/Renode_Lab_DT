/* Accepted alternative switch_at_critical_release: the table changes at the next release of the critical job. */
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
static int mode, mode_before, wanted;
static int64_t wanted_at;	/* when the change was asked for */
static int64_t mode_since;	/* the tick of the last change */

static void set_mode(int to)
{
	k_spinlock_key_t key = k_spin_lock(&lock);

	if (to != wanted) {
		wanted = to;
		wanted_at = k_uptime_ticks();
	}
	if (to == 0) {
		overruns.len = 0;
	}
	k_spin_unlock(&lock, key);
}

/* by the critical job at its release: the table changes there */
static void change(int64_t due)
{
	k_spinlock_key_t key = k_spin_lock(&lock);

	/* a release of the critical job that runs late was due before the request: not this one */
	if (wanted != mode && due >= wanted_at) {
		mode_before = mode;
		mode = wanted;
		mode_since = due;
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

static void job(void *p1, void *p2, void *p3)
{
	int j = POINTER_TO_INT(p1);

	for (uint32_t n = 0;; n++) {
		int64_t due = sched_release_tick(t0, table.period_ticks[j], n);

		/* a late release starts at once: an absolute sleep to a past tick takes a tick */
		if (k_uptime_ticks() < due) {
			k_sleep(K_TIMEOUT_ABS_TICKS(due));
		}
		if (j == table.critical) {
			change(due);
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
	t0 = cage_start();
	for (int pos = 0; pos < CAGE_JOBS; pos++) {
		int j = order[pos];

		k_thread_create(&threads[j], stacks[j], STACK, job, INT_TO_POINTER(j), NULL, NULL,
				K_PRIO_PREEMPT(pos + 1), 0, K_NO_WAIT);
	}
	k_sleep(K_FOREVER);
}
