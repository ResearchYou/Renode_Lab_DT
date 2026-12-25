#include "gain_state.h"

void gain_reset(struct gain *g)
{
	g->now = 4096;
}

void gain_block(struct gain *g, const int32_t *in, int16_t *out, uint16_t target)
{
	int32_t step = (int32_t)target - g->now;

	for (int i = 0; i < GARA_BLOCK; i++) {
		/* 12 bits of the gain and 7 of the ramp: 128 steps */
		int64_t gain = (int64_t)g->now * GARA_BLOCK + (int64_t)step * (i + 1);

		out[i] = q15_sat((int32_t)((in[i] * gain + (1 << 18)) >> 19));
	}
	g->now = target;
}
