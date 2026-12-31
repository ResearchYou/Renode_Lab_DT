/* SlideStage: the pure functions. Yours to write; this stub builds and returns zeros. */
#include "ss_pure.h"

int32_t ss_um_to_steps(int32_t um)
{
	(void)um;
	return 0;
}

int32_t ss_steps_to_um(int32_t steps)
{
	(void)steps;
	return 0;
}

uint32_t ss_ramp_steps(uint32_t v0, uint32_t v1, uint32_t a)
{
	(void)v0; (void)v1; (void)a;
	return 0;
}

bool ss_move_shape(uint32_t total, uint32_t v0, uint32_t vmax, uint32_t a, struct ss_shape *out)
{
	(void)total; (void)v0; (void)vmax; (void)a;
	if (out) {
		out->n_up = out->n_cruise = out->n_down = 0;
		out->v_peak = v0;
	}
	return true;
}

uint32_t ss_interval_us(uint32_t n, const struct ss_shape *sh, uint32_t v0, uint32_t a)
{
	(void)n; (void)sh; (void)v0; (void)a;
	return 1000;
}

uint32_t ss_deadline_us(uint32_t total, bool reversed)
{
	(void)total; (void)reversed;
	return 0;
}
