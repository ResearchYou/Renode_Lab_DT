/* From offsets to a clock rate. */
#include "gridsync.h"

void servo_update(struct servo *s, int64_t offset_ns, struct servo_out *out)
{
	/* TODO (feedback control): bring the offset to zero and keep it there although the crystal
	 * is wrong by a rate you do not know (problem.md, section 5). */
	(void)s;
	(void)offset_ns;
	out->step = false;
	out->rate_ppb = 0;
}
