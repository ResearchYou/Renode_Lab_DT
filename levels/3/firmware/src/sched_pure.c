#include "sched.h"

void sched_dm_order(const uint32_t deadline[4], uint8_t order[4])
{
	for (int i = 0; i < 4; i++) {
		int place = i;

		while (place > 0 && deadline[order[place - 1]] > deadline[i]) {
			order[place] = order[place - 1];
			place--;
		}
		order[place] = i;
	}
}

bool sched_response_times(const uint32_t cost_us[4], const uint32_t period_us[4],
			  const uint32_t deadline_us[4], const uint8_t order[4], uint32_t resp_us[4])
{
	bool ok = true;

	for (int pos = 0; pos < 4; pos++) {
		int j = order[pos];
		uint32_t r = cost_us[j];

		while (r <= deadline_us[j]) {
			uint32_t next = cost_us[j];

			for (int above = 0; above < pos; above++) {
				int h = order[above];

				next += (r + period_us[h] - 1) / period_us[h] * cost_us[h];
			}
			if (next == r) {
				break;
			}
			r = next;
		}
		resp_us[j] = r <= deadline_us[j] ? r : SCHED_MISSES;
		ok = ok && r <= deadline_us[j];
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
