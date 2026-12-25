/* The participant's functions behind labkit's judge: every call returns what they returned. The cases
 * are in suite.py, on the grader's side. GARA_LEVEL is 1 or 2. */
#include "labkit_producer.h"

#include "fir_state.h"
#include "notch_state.h"
#if GARA_LEVEL >= 2
#include "gain_state.h"

static struct gain gains[2];
#endif

static struct fir filters[2];
static struct notch notches[2];

static void sat(const lk_args *in) { lk_ret_i64(q15_sat((int32_t)lk_int(in, 0))); }
static void reset(const lk_args *in) { fir_reset(&filters[lk_int(in, 0) & 1]); }
static void quiet(const lk_args *in) { notch_reset(&notches[lk_int(in, 0) & 1]); }

/* The memory of a filter before its first reset is not zero on every machine. */
static void dirty(const lk_args *in)
{
	(void)in;
	memset(filters, 0x5A, sizeof(filters));
	memset(notches, 0x5A, sizeof(notches));
#if GARA_LEVEL >= 2
	memset(gains, 0x5A, sizeof(gains));
#endif
}

static void take(const lk_args *in, void *to, size_t size)
{
	memset(to, 0, size);
	memcpy(to, lk_bytes(in, 1), lk_len(in, 1) < size ? lk_len(in, 1) : size);
}

/* filter, 128 samples of 16 bits (little-endian) -> 128 values of 32 bits */
static void block(const lk_args *in)
{
	int16_t x[GARA_BLOCK];
	int32_t y[GARA_BLOCK];

	take(in, x, sizeof(x));
	memset(y, 0x5A, sizeof(y));
	fir_block(&filters[lk_int(in, 0) & 1], x, y);
	lk_ret_bytes(y, sizeof(y));
}

/* notch, 128 values of 32 bits -> the same */
static void hum(const lk_args *in)
{
	int32_t io[GARA_BLOCK];

	take(in, io, sizeof(io));
	notch_block(&notches[lk_int(in, 0) & 1], io);
	lk_ret_bytes(io, sizeof(io));
}

#if GARA_LEVEL >= 2
static void unity(const lk_args *in) { gain_reset(&gains[lk_int(in, 0) & 1]); }

/* gain, 128 values of 32 bits, target -> 128 samples of 16 bits */
static void louder(const lk_args *in)
{
	int32_t x[GARA_BLOCK];
	int16_t y[GARA_BLOCK];

	take(in, x, sizeof(x));
	memset(y, 0x5A, sizeof(y));
	gain_block(&gains[lk_int(in, 0) & 1], x, y, (uint16_t)lk_int(in, 2));
	lk_ret_bytes(y, sizeof(y));
}
#endif

static const lk_call calls[] = {
	{"q15_sat", sat}, {"dirty", dirty}, {"fir_reset", reset}, {"fir_block", block}, {"notch_reset", quiet}, {"notch_block", hum},
#if GARA_LEVEL >= 2
	{"gain_reset", unity}, {"gain_block", louder},
#endif
};

int main(void)
{
	return lk_serve(calls, sizeof(calls) / sizeof(calls[0]));
}
