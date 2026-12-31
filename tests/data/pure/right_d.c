/* Design (d): interval as the difference of two times since ramp start, each rounded down. */
#include "ss.h"
#include <math.h>

static int32_t round_div(int64_t num, int64_t den)
{
	int64_t a = num < 0 ? -num : num;
	int64_t q = (2 * a + den) / (2 * den);
	return (int32_t)(num < 0 ? -q : q);
}

int32_t ss_um_to_steps(int32_t um) { return round_div((int64_t)um * SS_STEP_DEN, SS_STEP_NUM); }
int32_t ss_steps_to_um(int32_t steps) { return round_div((int64_t)steps * SS_STEP_NUM, SS_STEP_DEN); }

uint32_t ss_ramp_steps(uint32_t v0, uint32_t v1, uint32_t a)
{
	if (v1 <= v0) return 0;
	return (uint32_t)(((uint64_t)v1 * v1 - (uint64_t)v0 * v0) / (2ULL * a));
}

void ss_move_shape(uint32_t total, uint32_t v0, uint32_t vmax, uint32_t a, struct ss_shape *out)
{
	if (!out) return;
	out->n_up = out->n_cruise = out->n_down = 0;
	out->v_peak = v0;
	if (total == 0) return;
	uint32_t r = ss_ramp_steps(v0, vmax, a);
	if (total >= 2 * r) {
		out->n_up = r; out->n_down = r; out->n_cruise = total - 2 * r; out->v_peak = vmax;
	} else {
		uint32_t h = total / 2;
		out->n_up = h; out->n_down = h; out->n_cruise = total - 2 * h;
		out->v_peak = (uint32_t)sqrt((double)v0 * v0 + 2.0 * a * h);
	}
}

static uint32_t ramp_time_us(uint32_t k, uint32_t v0, uint32_t a)
{
	double s = sqrt((double)v0 * v0 + 2.0 * a * k);
	return (uint32_t)((s - v0) / a * 1000000.0);
}

uint32_t ss_interval_us(uint32_t n, const struct ss_shape *sh, uint32_t v0, uint32_t a)
{
	uint32_t total = sh->n_up + sh->n_cruise + sh->n_down;
	if (n >= total) return 1;
	if (n >= sh->n_up && n < sh->n_up + sh->n_cruise) {
		if (!sh->v_peak) return 1;
		uint32_t v = 1000000U / sh->v_peak;
		return v < 1 ? 1 : v;
	}
	uint32_t k = n < sh->n_up ? n : total - 1 - n;
	uint32_t iv = ramp_time_us(k + 1, v0, a) - ramp_time_us(k, v0, a);
	return iv < 1 ? 1 : iv;
}
