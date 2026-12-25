/* Offsets from exchanges in which some messages waited in a queue. */
#include "sources.h"

bool filter_offset(struct filter *f, const struct sample *in, int32_t asymmetry_ns, int64_t *offset_ns)
{
	/* TODO (robust estimation, asymmetry): this is level 1. Some messages now wait, and the two
	 * directions of the cable differ (problem.md, section 4). */
	(void)f;
	(void)asymmetry_ns;
	*offset_ns = exchange_offset(in);
	return true;
}
