/* Trusted driver of the host suite: calls one pure function and returns the raw result. */
#include "labkit_producer.h"
#include "meter.h"

static void crc8(const lk_args *in)
{
	lk_ret_u64(meter_crc8(lk_bytes(in, 0), lk_len(in, 0)));
}

static void parse_request(const lk_args *in)
{
	struct meter_request rq = {0};
	bool ok;

	if (lk_len(in, 0) != METER_REQ_LEN) {
		return;
	}
	ok = meter_parse_request(lk_bytes(in, 0), &rq);
	lk_ret_u64(ok);
	/* the fields of a refused frame are not asked */
	lk_ret_u64(ok ? rq.cmd : 0);
	lk_ret_u64(ok ? rq.arg : 0);
	lk_ret_u64(ok ? rq.nonce : 0);
}

static void build_answer(const lk_args *in)
{
	struct meter_request rq = {.cmd = (uint8_t)lk_int(in, 0), .nonce = (uint16_t)lk_int(in, 1)};
	uint8_t out[METER_ANS_LEN] = {0};

	meter_build_answer(out, &rq, (uint32_t)lk_int(in, 2), (int16_t)lk_int(in, 3));
	lk_ret_bytes(out, sizeof(out));
}

static void grid_next(const lk_args *in)
{
	struct meter_grid g = {.origin = lk_int(in, 0), .period = (uint32_t)lk_int(in, 1)};

	lk_ret_i64(meter_grid_next(&g, lk_int(in, 2)));
}

#ifdef SUITE_L2
static void grid_change(const lk_args *in)
{
	struct meter_grid g = {.origin = lk_int(in, 0), .period = (uint32_t)lk_int(in, 1)};

	meter_grid_change(&g, lk_int(in, 2), (uint32_t)lk_int(in, 3));
	lk_ret_i64(g.origin);
	lk_ret_u64(g.period);
}
#endif

static const lk_call calls[] = {
	{"crc8", crc8},
	{"parse_request", parse_request},
	{"build_answer", build_answer},
	{"grid_next", grid_next},
#ifdef SUITE_L2
	{"grid_change", grid_change},
#endif
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
