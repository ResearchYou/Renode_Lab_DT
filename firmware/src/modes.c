/* TODO: SAFE, DETUMBLE and NOMINAL: the rate debounce and the switch table of the mode
 * (include/obc_modules.h). */
#include "obc_modules.h"

enum obc_mode modes_step(struct modes *m, const struct obc_inputs *in)
{
	ARG_UNUSED(in);
	return m->mode;
}

struct switches modes_switches(enum obc_mode mode, const struct obc_inputs *in, bool payload_ok)
{
	struct switches sw = {false, false, false};

	ARG_UNUSED(mode);
	ARG_UNUSED(in);
	ARG_UNUSED(payload_ok);
	return sw;
}
