/* Faults of the other units are level 2: at level 1 nothing is done. Given at level 1. */
#include "obc_modules.h"

struct fault_out fault_step(struct fault *f, const struct obc_inputs *in, uint32_t now_ms)
{
	struct fault_out out = {false, false};

	ARG_UNUSED(f);
	ARG_UNUSED(in);
	ARG_UNUSED(now_ms);
	return out;
}
