/* SteadyCut level 2, pure functions: level 1's commutation, speed and speed law, plus the
 * current limiter step and the stall predicate. No clock and no wire here; the host suite runs
 * these.
 */
#include "sc_pure.h"

/* Hall code -> (high phase, low phase) for forward rotation; 0 = A, 1 = B, 2 = C. */
static const int8_t table[8][2] = {
	{-1, -1}, {0, 2}, {1, 0}, {1, 2}, {2, 1}, {0, 1}, {2, 0}, {-1, -1},
};

bool sc_commutate(uint8_t code, int dir, int *hi, int *lo)
{
	if (code > 7 || table[code][0] < 0) {
		return false;
	}
	int h = table[code][0];
	int l = table[code][1];

	if (dir < 0) {
		int t = h;

		h = l;
		l = t;
	}
	if (hi) {
		*hi = h;
	}
	if (lo) {
		*lo = l;
	}
	return true;
}

int32_t sc_rpm(uint32_t period_us, uint32_t since_us)
{
	uint32_t t = period_us > since_us ? period_us : since_us;

	if (t == 0) {
		return 0;
	}
	if (t < 100) {
		t = 100;
	}
	return (int32_t)(5000000u / t);
}

int sc_pi_step(struct sc_pi *s, int32_t target, int32_t rpm, bool hold)
{
	int32_t err = target - rpm;

	if (!hold) {
		s->integ += err;
	}
	int32_t out = err * 24 / 100 + s->integ / 420;

	if (out < 0) {
		return 0;
	}
	if (out > 1000) {
		return 1000;
	}
	return (int)out;
}

int sc_limit_step(int bound, int32_t ma, int32_t limit_ma)
{
	/* one 200 us look of the limiter: a hundredth of the error in mA, in permille */
	int next = bound + (int)((limit_ma - ma) / 100);

	if (next < 0) {
		return 0;
	}
	if (next > 1000) {
		return 1000;
	}
	return next;
}

bool sc_stalled(uint32_t now_us, uint32_t last_edge_us, uint32_t limit_us)
{
	uint32_t d = now_us - last_edge_us;

	return d < 0x80000000u && d > limit_us;
}
