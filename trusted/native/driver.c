/* Trusted driver of the host suite: calls one pure function and returns the raw result. */
#include "labkit_producer.h"
#include "sched.h"

static void four(const lk_args *in, int first, uint32_t out[4])
{
	for (int i = 0; i < 4; i++) {
		out[i] = (uint32_t)lk_int(in, first + i);
	}
}

static void dm_order(const lk_args *in)
{
	uint32_t deadline[4];
	uint8_t order[4];

	four(in, 0, deadline);
	sched_dm_order(deadline, order);
	for (int i = 0; i < 4; i++) {
		lk_ret_u64(order[i]);
	}
}

/* cost, period, deadline, order (four each) -> schedulable, four response times */
static void response_times(const lk_args *in)
{
	uint32_t cost[4], period[4], deadline[4], resp[4], place[4];
	uint8_t order[4];

	four(in, 0, cost);
	four(in, 4, period);
	four(in, 8, deadline);
	four(in, 12, place);
	for (int i = 0; i < 4; i++) {
		order[i] = (uint8_t)place[i];
	}
	lk_ret_u64(sched_response_times(cost, period, deadline, order, resp));
	for (int i = 0; i < 4; i++) {
		lk_ret_u64(resp[i]);
	}
}

static void release_tick(const lk_args *in)
{
	lk_ret_i64(sched_release_tick(lk_int(in, 0), (uint32_t)lk_int(in, 1), (uint32_t)lk_int(in, 2)));
}

static void next_index(const lk_args *in)
{
	lk_ret_u64(sched_next_index(lk_int(in, 0), lk_int(in, 1), (uint32_t)lk_int(in, 2)));
}

#ifdef SUITE_L2
static void release_owed(const lk_args *in)
{
	lk_ret_u64(sched_release_owed((uint32_t)lk_int(in, 0), (uint32_t)lk_int(in, 1),
				      (uint32_t)lk_int(in, 2)));
}

/* window, k, then up to 14 push times -> for each push the number kept and the trip */
static void window_push(const lk_args *in)
{
	struct sched_window w = {0};

	for (int i = 2; i < in->n; i++) {
		bool trip = sched_window_push(&w, lk_int(in, i), (uint32_t)lk_int(in, 0),
					      (uint32_t)lk_int(in, 1));

		lk_ret_u64(w.len);
		lk_ret_u64(trip);
	}
}
#endif

static const lk_call calls[] = {
	{"dm_order", dm_order},
	{"response_times", response_times},
	{"release_tick", release_tick},
	{"next_index", next_index},
#ifdef SUITE_L2
	{"release_owed", release_owed},
	{"window_push", window_push},
#endif
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
