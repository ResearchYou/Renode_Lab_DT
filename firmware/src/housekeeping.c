/* TODO: fill the housekeeping data fields from the latest unit inputs (include/obc_modules.h). */
#include "obc_modules.h"

void hk_fill(uint8_t *out, const struct obc_inputs *in, enum obc_mode mode, uint32_t counter)
{
	ARG_UNUSED(in);
	ARG_UNUSED(mode);
	ARG_UNUSED(counter);
	for (size_t i = 0; i < HK_DATA_LEN; i++) {
		out[i] = 0;
	}
}
