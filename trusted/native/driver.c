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

/* A queue is n entries of 10 bytes: nonce u16 LE, due i64 LE. */
static void unpack_defer(const lk_args *in, int arg, struct meter_defer *q, int n)
{
	const uint8_t *b = lk_bytes(in, arg);
	size_t len = lk_len(in, arg);

	if (n < 0 || n > METER_DEFER_MAX || len != (size_t)n * 10) {
		lk_die("bad defer queue argument");
	}
	for (int i = 0; i < n; i++) {
		const uint8_t *p = b + i * 10;
		uint64_t due = 0;

		for (int k = 0; k < 8; k++) {
			due |= (uint64_t)p[2 + k] << (8 * k);
		}
		q[i].nonce = (uint16_t)(p[0] | (p[1] << 8));
		q[i].due = (int64_t)due;
	}
}

static void pack_defer(struct meter_defer *q, int n)
{
	uint8_t b[METER_DEFER_MAX * 10];

	for (int i = 0; i < n; i++) {
		uint64_t due = (uint64_t)q[i].due;

		b[i * 10] = (uint8_t)q[i].nonce;
		b[i * 10 + 1] = (uint8_t)(q[i].nonce >> 8);
		for (int k = 0; k < 8; k++) {
			b[i * 10 + 2 + k] = (uint8_t)(due >> (8 * k));
		}
	}
	lk_ret_bytes(b, (size_t)n * 10);
}

static void defer_insert(const lk_args *in)
{
	struct meter_defer q[METER_DEFER_MAX] = {0};
	int n = (int)lk_int(in, 1);
	int cap = (int)lk_int(in, 2);

	unpack_defer(in, 0, q, n);
	n = meter_defer_insert(q, n, cap, (uint16_t)lk_int(in, 3), lk_int(in, 4));
	lk_ret_u64((uint64_t)n);
	pack_defer(q, n);
}

static void defer_take(const lk_args *in)
{
	struct meter_defer q[METER_DEFER_MAX] = {0};
	int n = (int)lk_int(in, 1);
	int64_t now = lk_int(in, 2);
	uint16_t nonce = 0;
	bool ok;

	unpack_defer(in, 0, q, n);
	ok = meter_defer_take(q, &n, now, &nonce);
	lk_ret_u64(ok);
	lk_ret_u64(ok ? nonce : 0);
	lk_ret_u64((uint64_t)n);
	pack_defer(q, n);
}
#endif

static const lk_call calls[] = {
	{"crc8", crc8},
	{"parse_request", parse_request},
	{"build_answer", build_answer},
	{"grid_next", grid_next},
#ifdef SUITE_L2
	{"grid_change", grid_change},
	{"defer_insert", defer_insert},
	{"defer_take", defer_take},
#endif
};

int main(void) { return lk_serve(calls, sizeof calls / sizeof calls[0]); }
