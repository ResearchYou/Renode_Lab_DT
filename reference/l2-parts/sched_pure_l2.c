/* The pure functions of level 2, for the host suite; the level 1 reference does not use them. */
#include "sched.h"

bool sched_release_owed(uint32_t period, uint32_t mode_period, uint32_t n)
{
	return mode_period != 0 && (uint64_t)n * period % mode_period == 0;
}

bool sched_window_push(struct sched_window *w, int64_t now, uint32_t window, uint32_t k)
{
	uint8_t kept = 0;

	for (uint8_t i = 0; i < w->len; i++) {
		if (now - w->t[i] <= window) {
			w->t[kept++] = w->t[i];
		}
	}
	if (kept == SCHED_WINDOW_MAX) {
		for (uint8_t i = 1; i < kept; i++) {
			w->t[i - 1] = w->t[i];
		}
		kept--;
	}
	w->t[kept++] = now;
	w->len = kept;
	return kept >= k;
}
