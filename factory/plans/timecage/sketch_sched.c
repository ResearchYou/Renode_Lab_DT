/* TimeCage reference SKETCH: written only to count typed lines (SPEC.md section 1).
 * Never compiled, never run. Build step 3 replaces it by the reference under reference/. */
#include <zephyr/kernel.h>
#include "cage.h"

/* ---- pure functions (sched_pure.c in the scenario) ---- level 1 */
void sched_dm_order(const uint32_t deadline[CAGE_JOBS], uint8_t order[CAGE_JOBS])
{
	for (int i = 0; i < CAGE_JOBS; i++) {
		int pos = 0;
		for (int j = 0; j < CAGE_JOBS; j++) {
			pos += deadline[j] < deadline[i];
		}
		order[pos] = i;
	}
}

bool sched_response_times(const uint32_t cost[CAGE_JOBS], const uint32_t period[CAGE_JOBS],
			  const uint32_t deadline[CAGE_JOBS], const uint8_t order[CAGE_JOBS],
			  uint32_t resp[CAGE_JOBS])
{
	bool ok = true;

	for (int p = 0; p < CAGE_JOBS; p++) {
		int j = order[p];
		uint32_t r = cost[j], next;

		while (r <= deadline[j]) {
			next = cost[j];
			for (int q = 0; q < p; q++) {
				int h = order[q];
				next += (r + period[h] - 1) / period[h] * cost[h];
			}
			if (next == r) {
				break;
			}
			r = next;
		}
		resp[j] = r <= deadline[j] ? r : SCHED_MISSES;
		ok = ok && r <= deadline[j];
	}
	return ok;
}

int64_t sched_release_tick(int64_t t0, uint32_t period, uint32_t n)
{
	return t0 + (int64_t)period * n;
}

uint32_t sched_next_index(int64_t now, int64_t t0, uint32_t period)
{
	return now < t0 ? 0 : (uint32_t)((now - t0) / period) + 1;
}

/* level 2 */
bool sched_release_owed(uint32_t period, uint32_t mode_period, uint32_t n)
{
	return mode_period != 0 && ((uint64_t)n * period) % mode_period == 0;
}

bool sched_window_push(struct sched_window *w, int64_t now, uint32_t window, uint32_t k)
{
	int kept = 0;

	for (int i = 0; i < w->len; i++) {
		if (now - w->t[i] <= window) {
			w->t[kept++] = w->t[i];
		}
	}
	if (kept == SCHED_WINDOW_MAX) {
		for (int i = 1; i < kept; i++) {
			w->t[i - 1] = w->t[i];
		}
		kept--;
	}
	w->t[kept++] = now;
	w->len = kept;
	return kept >= k;
}

/* ---- the scheduler (sched.c) ---- level 1 */
static struct cage_table tab;
static int64_t t0;
static K_THREAD_STACK_ARRAY_DEFINE(stacks, CAGE_JOBS, 1024);
static struct k_thread threads[CAGE_JOBS];

/* level 2 */
static atomic_t emergency;
static struct sched_window window;
static struct k_spinlock lock;

static void set_mode(int m)
{
	atomic_set(&emergency, m);
}

void sched_on_command(int mode)
{
	if (!mode) {
		window.len = 0;
	}
	set_mode(mode);
}

static void overrun(int job, uint32_t n)
{
	cage_overrun(job, n);
	k_spinlock_key_t key = k_spin_lock(&lock);
	if (sched_window_push(&window, k_uptime_ticks(), tab.window_ticks, tab.k)) {
		set_mode(1);
	}
	k_spin_unlock(&lock, key);
}

static void release(int job, uint32_t n, int64_t due)
{
	uint32_t steps = 0;

	cage_begin(job, n);
	while (cage_step(job) != CAGE_DONE) {
		if (++steps == tab.budget_steps[job]) {		/* level 2 */
			overrun(job, n);
			return;
		}
	}
	if (k_uptime_ticks() > due) {				/* level 2 */
		cage_miss(job, n);
	}
}

static void job_thread(void *p1, void *p2, void *p3)
{
	int job = POINTER_TO_INT(p1);

	for (uint32_t n = 0;; n++) {
		int64_t at = sched_release_tick(t0, tab.period_ticks[job], n);

		k_sleep(K_TIMEOUT_ABS_TICKS(at));
		uint32_t mode_period = atomic_get(&emergency) ? tab.emerg_ticks[job]
							      : tab.period_ticks[job];
		if (sched_release_owed(tab.period_ticks[job], mode_period, n)) {
			release(job, n, at + tab.deadline_ticks[job]);
		}
	}
}

static bool analyse(void)
{
	uint32_t cost[CAGE_JOBS], period[CAGE_JOBS], deadline[CAGE_JOBS], resp[CAGE_JOBS];
	uint8_t order[CAGE_JOBS];

	for (int j = 0; j < CAGE_JOBS; j++) {
		cost[j] = tab.budget_steps[j] * tab.step_us;
		period[j] = tab.period_ticks[j] * CAGE_TICK_US;
		deadline[j] = tab.deadline_ticks[j] * CAGE_TICK_US;
	}
	sched_dm_order(deadline, order);
	bool ok = sched_response_times(cost, period, deadline, order, resp);
	cage_analysis(order, resp, ok);
	return ok;
}

void sched_run(void)
{
	while (cage_table_next(&tab) && !analyse()) {
	}
	uint8_t order[CAGE_JOBS];
	uint32_t deadline[CAGE_JOBS];

	for (int j = 0; j < CAGE_JOBS; j++) {
		deadline[j] = tab.deadline_ticks[j];
	}
	sched_dm_order(deadline, order);
	t0 = cage_start();
	for (int p = 0; p < CAGE_JOBS; p++) {
		int job = order[p];
		k_thread_create(&threads[job], stacks[job], 1024, job_thread, INT_TO_POINTER(job),
				NULL, NULL, K_PRIO_PREEMPT(p + 1), 0, K_NO_WAIT);
	}
}
