/* The pure functions: no kernel, no registers. Built and tested on the host (tests/run.sh).
 * The statement says what each must return and gives worked examples. */
#include "sched.h"

/* TODO: job numbers, highest priority first. */
void sched_dm_order(const uint32_t deadline[4], uint8_t order[4])
{
	(void)deadline;
	for (int i = 0; i < 4; i++) {
		order[i] = 0;
	}
}

/* TODO: the worst-case response time of each job (SCHED_MISSES past its deadline) and
 * whether all jobs meet their deadlines. */
bool sched_response_times(const uint32_t cost_us[4], const uint32_t period_us[4],
			  const uint32_t deadline_us[4], const uint8_t order[4], uint32_t resp_us[4])
{
	(void)cost_us;
	(void)period_us;
	(void)deadline_us;
	(void)order;
	for (int i = 0; i < 4; i++) {
		resp_us[i] = 0;
	}
	return false;
}

/* TODO: the tick at which release n is due. */
int64_t sched_release_tick(int64_t t0, uint32_t period, uint32_t n)
{
	(void)t0;
	(void)period;
	(void)n;
	return -1;
}

/* TODO: the index of the first release that is due later than now. */
uint32_t sched_next_index(int64_t now, int64_t t0, uint32_t period)
{
	(void)now;
	(void)t0;
	(void)period;
	return UINT32_MAX;
}

/* Level 2. */
bool sched_release_owed(uint32_t period, uint32_t mode_period, uint32_t n)
{
	(void)period;
	(void)mode_period;
	(void)n;
	return false;
}

/* Level 2. */
bool sched_window_push(struct sched_window *w, int64_t now, uint32_t window, uint32_t k)
{
	(void)w;
	(void)now;
	(void)window;
	(void)k;
	return false;
}
