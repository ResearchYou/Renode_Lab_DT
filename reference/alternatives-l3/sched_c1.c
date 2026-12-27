/* One thread a job, deadline-monotonic priorities, absolute sleeps to the grid. A job counts
 * its own steps and gives the release up at its budget; a step that never returns is cut from
 * outside, by a one-shot timer that the switch hooks stop and start, one tick added: a supervisor above every job
 * aborts the thread and creates it again for the next release. k overruns in a window, or the
 * bench's command, change to the emergency table for the releases due from then on. */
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
static uint8_t priority[CAGE_JOBS];
static uint32_t release[CAGE_JOBS];	/* the release a job is in */
static K_THREAD_STACK_DEFINE(sup_stack, STACK);
static struct k_thread supervisor_thread;
static K_SEM_DEFINE(expired, 0, CAGE_JOBS);
static atomic_t cut_jobs;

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

/* --- mechanism --- */
static struct k_timer budget[CAGE_JOBS];
static uint32_t left[CAGE_JOBS], since[CAGE_JOBS];	/* cycles */
static volatile bool armed[CAGE_JOBS];

/* from the timer handler: the supervisor runs when the handler returns, so the job does not */
static void expire(int j)
{
	armed[j] = false;
	atomic_set_bit(&cut_jobs, j);
	k_sem_give(&expired);
}

static void run_timer(int j)
{
	since[j] = k_cycle_get_32();
	/* + 1: k_timer_start() counts the tick in progress as the first one */
	k_timer_start(&budget[j], K_TICKS(k_cyc_to_ticks_ceil32(left[j]) + 1), K_NO_WAIT);
}

static int current_job(void)
{
	for (int j = 0; j < CAGE_JOBS; j++) {
		if (k_current_get() == &threads[j]) {
			return j;
		}
	}
	return -1;
}

void sys_trace_thread_switched_in_user(void)
{
	int j = current_job();

	if (j >= 0 && armed[j]) {
		run_timer(j);
	}
}

void sys_trace_thread_switched_out_user(void)
{
	int j = current_job();

	if (j >= 0 && armed[j]) {
		uint32_t ran = k_cycle_get_32() - since[j];

		k_timer_stop(&budget[j]);
		left[j] -= MIN(ran, left[j]);
	}
}

static void on_budget(struct k_timer *timer)
{
	expire(timer - budget);
}

static void mech_init(void)
{
	for (int j = 0; j < CAGE_JOBS; j++) {
		k_timer_init(&budget[j], on_budget, NULL);
	}
}

/* by the job, around a release */
static void arm(int j)
{
	unsigned int key = irq_lock();

	left[j] = k_us_to_cyc_ceil32(table.budget_steps[j] * table.step_us);
	armed[j] = true;
	run_timer(j);
	irq_unlock(key);
}

static void disarm(int j)
{
	unsigned int key = irq_lock();

	armed[j] = false;
	k_timer_stop(&budget[j]);
	irq_unlock(key);
}
/* --- end of mechanism --- */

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

	for (uint32_t n = POINTER_TO_UINT(p2);; n++) {
		int64_t due = sched_release_tick(t0, table.period_ticks[j], n);
		bool done;

		/* a late release starts at once: an absolute sleep to a past tick takes a tick */
		if (k_uptime_ticks() < due) {
			k_sleep(K_TIMEOUT_ABS_TICKS(due));
		}
		if (!owed(j, n, due)) {
			continue;
		}
		release[j] = n;
		cage_begin(j, n);
		arm(j);
		done = work(j);
		disarm(j);
		if (!done) {
			overrun(j, n);
		} else if (k_uptime_ticks() >= due + table.deadline_ticks[j]) {
			cage_miss(j, n);
		}
	}
}

static void start(int j, uint32_t first)
{
	k_thread_create(&threads[j], stacks[j], STACK, job, INT_TO_POINTER(j),
			UINT_TO_POINTER(first), NULL, K_PRIO_PREEMPT(priority[j]), 0, K_NO_WAIT);
}

/* cooperative: nothing of the cut thread runs between the decision and the abort */
static void supervisor(void *p1, void *p2, void *p3)
{
	for (;;) {
		k_sem_take(&expired, K_FOREVER);
		for (int j = 0; j < CAGE_JOBS; j++) {
			if (atomic_test_and_clear_bit(&cut_jobs, j)) {
				k_thread_abort(&threads[j]);
				overrun(j, release[j]);
				start(j, release[j] + 1);
			}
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
	k_thread_create(&supervisor_thread, sup_stack, STACK, supervisor, NULL, NULL, NULL,
			K_PRIO_COOP(0), 0, K_NO_WAIT);
	t0 = cage_start();
	mech_init();
	for (int pos = 0; pos < CAGE_JOBS; pos++) {
		priority[order[pos]] = pos + 1;
	}
	for (int pos = 0; pos < CAGE_JOBS; pos++) {
		start(order[pos], 0);
	}
	k_sleep(K_FOREVER);
}
