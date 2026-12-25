/* From offsets to a clock rate: one step, then a PI controller. */
#include "sources.h"

#define SAMPLES_PER_S 8
/* Softer than at level 1: the median answers two samples late, and 2.8 and 2 ring with that delay. */
#define KP_X10 20 /* 2.0 per second */
#define KI 1      /* per second squared */

void servo_update(struct servo *s, int64_t offset_ns, struct servo_out *out)
{
	if (!s->stepped) {
		s->stepped = true;
		out->step = true;
		out->step_ns = -offset_ns;
		return;
	}
	s->integral_ppb -= offset_ns * KI / SAMPLES_PER_S;
	out->step = false;
	out->rate_ppb = (int32_t)(s->integral_ppb - offset_ns * KP_X10 / 10);
}

int32_t servo_hold(struct servo *s)
{
	/* The integral is the crystal's error; the proportional part is only the last noise. */
	return (int32_t)s->integral_ppb;
}
