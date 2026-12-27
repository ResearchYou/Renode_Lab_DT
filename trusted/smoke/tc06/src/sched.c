/* One thread a job, deadline-monotonic priorities, absolute sleeps to the grid. A job counts
 * its own steps and gives the release up at its budget; a step that never returns is cut from
 * outside, by the thread's runtime statistics read at each tick: a supervisor above every job
 * aborts the thread and creates it again for the next release. k overruns in a window, or the
 * bench's command, change to the emergency table for the releases due from then on. */
#include <zephyr/kernel.h>
#include <zephyr/kernel_structs.h>
#include <zephyr/sys/sys_io.h>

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
static struct k_timer tick;
static volatile bool armed[CAGE_JOBS];
static uint64_t base[CAGE_JOBS], limit[CAGE_JOBS];

/* tc06 diagnostic: two writes to the bench's MARK register make one record, a tag
 * (0xF1: a tick, bit 8 = the accounting was stopped, low byte = the job it interrupted, 4 =
 * another thread; 0xF2: a release ended or cut (bit 8), low byte = the job) and a value
 * (k_cycle_get_32(); execution_cycles - base). */
static void mark(uint32_t tag, uint64_t value)
{
	unsigned int key = irq_lock();

	sys_write32(tag, 0x5000007Cu);
	sys_write32(value > UINT32_MAX ? UINT32_MAX : (uint32_t)value, 0x5000007Cu);
	irq_unlock(key);
}

/* from the timer handler: the supervisor runs when the handler returns, so the job does not */
static void expire(int j)
{
	armed[j] = false;
	atomic_set_bit(&cut_jobs, j);
	k_sem_give(&expired);
}

static uint64_t used(int j)
{
	k_thread_runtime_stats_t stats;

	k_thread_runtime_stats_get(&threads[j], &stats);
	return stats.execution_cycles;
}

static void on_tick(struct k_timer *timer)
{
	uint32_t cur = 4;

	for (int j = 0; j < CAGE_JOBS; j++) {
		if (_kernel.cpus[0].current == &threads[j]) {
			cur = j;
		}
	}
	mark(0xF1000000u | (_kernel.cpus[0].usage0 == 0) << 8 | cur, k_cycle_get_32());
	for (int j = 0; j < CAGE_JOBS; j++) {
		if (armed[j]) {
			uint64_t charged = used(j) - base[j];

			if (charged >= limit[j]) {
				mark(0xF2000100u | j, charged);
				expire(j);
			}
		}
	}
}

static void mech_init(void)
{
	for (int j = 0; j < CAGE_JOBS; j++) {
		/* one tick over: the statistics also charge the job interrupts and switches */
		limit[j] = k_us_to_cyc_ceil64(table.budget_steps[j] * table.step_us + CAGE_TICK_US);
	}
	k_timer_init(&tick, on_tick, NULL);
	k_timer_start(&tick, K_TICKS(1), K_TICKS(1));
}

/* by the job, around a release */
static void arm(int j)
{
	base[j] = used(j);
	compiler_barrier();
	armed[j] = true;
}

static void disarm(int j)
{
	armed[j] = false;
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
		mark(0xF2000000u | j, used(j) - base[j]);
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
