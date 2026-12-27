/* Accepted alternative dispatcher_at_step_boundaries: one context: before every step it picks the released job of the
 * highest priority, so a release pre-empts only between steps. */
#include <zephyr/kernel.h>

#include "cage.h"
#include "sched.h"

static struct cage_table table;
static int64_t t0;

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
	for (uint32_t n[CAGE_JOBS] = {0}, begun = 0;;) {
		int64_t soonest = INT64_MAX;
		int pick = -1;

		for (int pos = 0; pos < CAGE_JOBS && pick < 0; pos++) {
			int j = order[pos];
			int64_t due = sched_release_tick(t0, table.period_ticks[j], n[j]);

			if ((begun & BIT(j)) || due <= k_uptime_ticks()) {
				pick = j;
			}
			soonest = MIN(soonest, due);
		}
		if (pick < 0) {
			k_sleep(K_TIMEOUT_ABS_TICKS(soonest));
			continue;
		}
		if (!(begun & BIT(pick))) {
			cage_begin(pick, n[pick]);
			begun |= BIT(pick);
		}
		if (cage_step(pick) == CAGE_DONE) {
			begun &= ~BIT(pick);
			n[pick]++;
		}
	}
}
