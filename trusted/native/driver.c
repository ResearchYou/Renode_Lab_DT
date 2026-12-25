/* The participant's functions behind labkit's judge: every call returns what they returned. The cases
 * are in suite.py, on the grader's side. */
#include "labkit_producer.h"

#include "fir_state.h"

static struct fir filters[2];

static void sat(const lk_args *in) { lk_ret_i64(q15_sat((int32_t)lk_int(in, 0))); }
static void reset(const lk_args *in) { fir_reset(&filters[lk_int(in, 0) & 1]); }

/* The memory of a filter before its first reset is not zero on every machine. */
static void dirty(const lk_args *in)
{
	(void)in;
	memset(filters, 0x5A, sizeof(filters));
}

/* filter, 128 samples (little-endian) -> 128 samples */
static void block(const lk_args *in)
{
	int16_t x[GARA_BLOCK] = {0}, y[GARA_BLOCK];

	memcpy(x, lk_bytes(in, 1), lk_len(in, 1) < sizeof(x) ? lk_len(in, 1) : sizeof(x));
	memset(y, 0x5A, sizeof(y));
	fir_block(&filters[lk_int(in, 0) & 1], x, y);
	lk_ret_bytes(y, sizeof(y));
}

static const lk_call calls[] = {{"q15_sat", sat}, {"fir_reset", reset}, {"dirty", dirty}, {"fir_block", block}};

int main(void)
{
	return lk_serve(calls, sizeof(calls) / sizeof(calls[0]));
}
