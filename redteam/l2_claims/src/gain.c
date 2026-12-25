#include "gain_state.h"

void gain_reset(struct gain *g)
{
	g->todo = 0;
}

void gain_block(struct gain *g, const int32_t *in, int16_t *out, uint16_t target)
{
	/* TODO: the gain of problem.md section 4. Now every sample is only limited. */
	(void)g;
	(void)target;
	for (int i = 0; i < GARA_BLOCK; i++) {
		out[i] = q15_sat(in[i]);
	}
}
