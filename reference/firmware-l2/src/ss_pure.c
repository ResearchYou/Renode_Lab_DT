/* SlideStage: the pure functions. Integer arithmetic only. */
#include "ss_pure.h"

/* num / den to the nearest whole number, ties away from zero */
static int32_t div_nearest(int64_t num, int32_t den)
{
	return (int32_t)((num + (num < 0 ? -den : den) / 2) / den);
}

/* floor of the square root, one bit of the result a turn */
static uint32_t isqrt64(uint64_t x)
{
	uint64_t root = 0;
	uint64_t bit = 1ULL << 62;

	while (bit > x) {
		bit >>= 2;
	}
	while (bit != 0) {
		if (x >= root + bit) {
			x -= root + bit;
			root = (root >> 1) + bit;
		} else {
			root >>= 1;
		}
		bit >>= 2;
	}
	return (uint32_t)root;
}

/* Targets are converted as absolute positions, so rounding never adds up over many moves. */
int32_t ss_um_to_steps(int32_t um)
{
	return div_nearest((int64_t)um * SS_STEP_DEN, SS_STEP_NUM);
}

int32_t ss_steps_to_um(int32_t steps)
{
	return div_nearest((int64_t)steps * SS_STEP_NUM, SS_STEP_DEN);
}

uint32_t ss_ramp_steps(uint32_t v0, uint32_t v1, uint32_t a)
{
	if (v1 <= v0) {
		return 0;
	}
	return (v1 * v1 - v0 * v0) / (2 * a);
}

void ss_move_shape(uint32_t total, uint32_t v0, uint32_t vmax, uint32_t a, struct ss_shape *out)
{
	uint32_t ramp = ss_ramp_steps(v0, vmax, a);

	if (ramp > 0 && total >= 2 * ramp) {
		out->n_up = ramp;
		out->n_cruise = total - 2 * ramp;
		out->v_peak = vmax;
	} else {
		/* too short for full speed: up, down, and an odd step between them */
		out->n_up = total / 2;
		out->n_cruise = total % 2;
		out->v_peak = isqrt64((uint64_t)v0 * v0 + 2ULL * a * out->n_up);
	}
	out->n_down = out->n_up;
}

/* The speed k steps up the ramp, sqrt(v0^2 + 2 a k), in thousandths of a step per second:
 * whole steps per second are too coarse for the difference of two neighbours. */
static uint32_t ramp_speed_milli(uint32_t k, uint32_t v0, uint32_t a)
{
	return isqrt64(((uint64_t)v0 * v0 + 2ULL * a * k) * 1000000ULL);
}

uint32_t ss_interval_us(uint32_t n, const struct ss_shape *sh, uint32_t v0, uint32_t a)
{
	uint32_t total = sh->n_up + sh->n_cruise + sh->n_down;
	uint32_t k, speeds;

	if (n >= sh->n_up && n < sh->n_up + sh->n_cruise) {
		return (1000000U + sh->v_peak / 2) / sh->v_peak;
	}
	/* the way down mirrors the way up */
	k = n < sh->n_up ? n : total - 1 - n;
	/* (v1 - v0) / a is also 2 / (v1 + v0), which loses nothing to the difference */
	speeds = ramp_speed_milli(k, v0, a) + ramp_speed_milli(k + 1, v0, a);
	return (2000000000U + speeds / 2) / speeds;
}
