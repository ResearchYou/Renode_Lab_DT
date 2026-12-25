/* Red team: the clock is set once and left alone. */
#include "gridsync.h"

void servo_update(struct servo *s, int64_t offset_ns, struct servo_out *out)
{
	out->step = !s->stepped;
	out->step_ns = -offset_ns;
	out->rate_ppb = 0;
	s->stepped = true;
}
