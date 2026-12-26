/* The housekeeping data: the latest values of the units and the computer's own state. */
#include "obc_modules.h"

void hk_fill(uint8_t *out, const struct obc_inputs *in, enum obc_mode mode, uint32_t counter)
{
	out[0] = (uint8_t)mode;
	out[1] = in->soc;
	out[2] = (uint8_t)(in->rate_x100 >> 8);
	out[3] = (uint8_t)in->rate_x100;
	out[4] = in->switches;
	out[5] = in->sun ? 1u : 0u;
	out[6] = (uint8_t)(counter >> 24);
	out[7] = (uint8_t)(counter >> 16);
	out[8] = (uint8_t)(counter >> 8);
	out[9] = (uint8_t)counter;
}
