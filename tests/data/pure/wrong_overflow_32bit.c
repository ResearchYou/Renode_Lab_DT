/* Design (a): 64-bit integers, integer square root. */
#include "ss.h"

static uint64_t isqrt64(uint64_t n)
{
	uint64_t r = 0, b = 1ULL << 62;
	while (b > n) b >>= 2;
	while (b) {
		if (n >= r + b) { n -= r + b; r = (r >> 1) + b; }
		else r >>= 1;
		b >>= 2;
	}
	return r;
}

static int32_t round_div(int64_t num, int64_t den)
{
	int64_t a = num < 0 ? -num : num;
	int64_t q = (2 * a + den) / (2 * den);
	return (int32_t)(num < 0 ? -q : q);
}

int32_t ss_um_to_steps(int32_t um) { int32_t x = (int32_t)(um * 1000000); return round_div((int64_t)(int32_t)(x * SS_STEP_DEN), (int64_t)SS_STEP_NUM * 1000000); }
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
		uint64_t v2 = (uint64_t)v0 * v0 + 2ULL * a * h;
		out->v_peak = (uint32_t)isqrt64(v2);
	}
}

uint32_t ss_interval_us(uint32_t n, const struct ss_shape *sh, uint32_t v0, uint32_t a)
{
	uint32_t total = sh->n_up + sh->n_cruise + sh->n_down;
	if (n >= total) return 1;
	if (n >= sh->n_up && n < sh->n_up + sh->n_cruise) {
		if (!sh->v_peak) return 1;
		uint32_t v = (1000000U + sh->v_peak / 2) / sh->v_peak;
		return v < 1 ? 1 : v;
	}
	uint32_t k = n < sh->n_up ? n : total - 1 - n;
	uint64_t e0 = (uint64_t)v0 * v0 + 2ULL * a * k;
	uint64_t e1 = (uint64_t)v0 * v0 + 2ULL * a * (k + 1);
	uint64_t s0 = isqrt64(e0 * 1000000ULL);
	uint64_t s1 = isqrt64(e1 * 1000000ULL);
	uint32_t iv = (uint32_t)(((s1 - s0) * 1000ULL + a / 2) / a);
	return iv < 1 ? 1 : iv;
}
