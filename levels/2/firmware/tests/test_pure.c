/* The worked examples of the statement, on the host. The grader runs these and more. */
#include <stdio.h>
#include <string.h>

#include "sched.h"

static int bad;

static void check(const char *name, int ok)
{
	printf("%s %s\n", ok ? "PASS" : "FAIL", name);
	bad += !ok;
}

int main(void)
{
	const uint32_t deadline[4] = {48, 30, 130, 240};
	const uint32_t cost[4] = {5000, 5500, 7000, 13000};
	const uint32_t period_us[4] = {24000, 40000, 90000, 200000};
	const uint32_t deadline_us[4] = {24000, 15000, 65000, 120000};
	const uint32_t want[4] = {10500, 5500, 17500, 35500};
	uint8_t order[4] = {0};
	uint32_t resp[4] = {0};
	const uint8_t want_order[4] = {1, 0, 2, 3};

	sched_dm_order(deadline, order);
	check("order", !memcmp(order, want_order, 4));
	check("response times schedulable",
	      sched_response_times(cost, period_us, deadline_us, want_order, resp));
	check("response times", !memcmp(resp, want, sizeof want));
	check("release tick", sched_release_tick(1000, 48, 3) == 1144);
	check("release tick, far", sched_release_tick(12, 400, 7) == 2812);
	check("next index on the grid", sched_next_index(1000, 1000, 48) == 1);
	check("next index later", sched_next_index(1096, 1000, 48) == 3);

	check("release owed, halved rate", !sched_release_owed(80, 160, 3) && sched_release_owed(80, 160, 4));
	check("release owed, dropped", !sched_release_owed(400, 0, 7));
	{
		struct sched_window w = {0};
		const int64_t at[5] = {1000000, 1050000, 1300000, 1340000, 1390000};
		const uint8_t kept[5] = {1, 2, 1, 2, 3};
		int ok = 1;

		for (int i = 0; i < 5; i++) {
			bool trip = sched_window_push(&w, at[i], 200000, 3);

			ok = ok && w.len == kept[i] && trip == (i == 4);
		}
		check("window", ok);
	}
	printf("%s\n", bad ? "some cases failed" : "all cases passed");
	return bad != 0;
}
