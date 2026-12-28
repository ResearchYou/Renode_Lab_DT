/* Trusted driver of the host suite: calls one pure function of sc_pure.c and returns raw values. */
#include <string.h>

#include "labkit_producer.h"
#include "sc_pure.h"

static void commutate(const lk_args *in)
{
	int hi = -1, lo = -1;
	bool ok = sc_commutate((uint8_t)lk_int(in, 0), (int)lk_int(in, 1), &hi, &lo);

	lk_ret_i64(ok ? 1 : 0);
	lk_ret_i64(hi);
	lk_ret_i64(lo);
}

static void rpm(const lk_args *in)
{
	lk_ret_i64((uint64_t)(int64_t)sc_rpm((uint32_t)lk_int(in, 0), (uint32_t)lk_int(in, 1)));
}

static void pi_step(const lk_args *in)
{
	struct sc_pi s = { .integ = (int32_t)lk_int(in, 0) };
	int d = sc_pi_step(&s, (int32_t)lk_int(in, 1), 0, lk_int(in, 2) != 0);

	lk_ret_i64((uint64_t)(int64_t)s.integ);
	lk_ret_i64((uint64_t)(int64_t)d);
}

#ifdef SUITE_L2
static void limit_step(const lk_args *in)
{
	lk_ret_i64((uint64_t)(int64_t)sc_limit_step((int)lk_int(in, 0), (int32_t)lk_int(in, 1),
						    (int32_t)lk_int(in, 2)));
}

static void stalled(const lk_args *in)
{
	lk_ret_i64(sc_stalled((uint32_t)lk_int(in, 0), (uint32_t)lk_int(in, 1),
			      (uint32_t)lk_int(in, 2)) ? 1 : 0);
}
#endif

static const lk_call calls[] = {
	{"commutate", commutate},
	{"rpm", rpm},
	{"pi_step", pi_step},
#ifdef SUITE_L2
	{"limit_step", limit_step},
	{"stalled", stalled},
#endif
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }