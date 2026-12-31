/* SlideStage smoke: the pure functions, same integer arithmetic as stage.py. */
#include <math.h>

#include "ss.h"
#include "ss_pure.h"

static uint32_t isqrt64(uint64_t x)
{
	uint64_t r = 0, b = (uint64_t)1 << 62;

	while (b > x) {
		b >>= 2;
	}
	while (b) {
		if (x >= r + b) {
			x -= r + b;
			r = (r >> 1) + b;
		} else {
			r >>= 1;
		}
		b >>= 2;
	}
	return (uint32_t)r;
}

static void mul64(uint64_t a, uint64_t b, uint64_t *hi, uint64_t *lo)
{
	uint64_t a0 = a & 0xffffffffULL, a1 = a >> 32;
	uint64_t b0 = b & 0xffffffffULL, b1 = b >> 32;
	uint64_t p00 = a0 * b0;
	uint64_t p01 = a0 * b1;
	uint64_t p10 = a1 * b0;
	uint64_t p11 = a1 * b1;
	uint64_t mid = (p00 >> 32) + (p01 & 0xffffffffULL) + (p10 & 0xffffffffULL);

	*lo = (p00 & 0xffffffffULL) | (mid << 32);
	*hi = p11 + (p01 >> 32) + (p10 >> 32) + (mid >> 32);
}

/* floor(sqrt(x * 2^40)) without a 128-bit integer type: x < 2^27 in this model */
static uint64_t v_scaled(uint64_t x)
{
	uint64_t n_hi = x >> 24;
	uint64_t n_lo = x << 40;
	uint64_t lo = 0, hi = (uint64_t)1 << 40;

	while (lo + 1 < hi) {
		uint64_t mid = (lo + hi) >> 1;
		uint64_t mh, ml;

		mul64(mid, mid, &mh, &ml);
		if (mh < n_hi || (mh == n_hi && ml <= n_lo)) {
			lo = mid;
		} else {
			hi = mid;
		}
	}
	return lo;
}

int32_t ss_um_to_steps(int32_t um)
{
	int64_t num = (int64_t)um * SS_STEP_DEN;
	int sign = num < 0 ? -1 : 1;
	int64_t a = num < 0 ? -num : num;
	int64_t q = (a * 2 + SS_STEP_NUM) / (2 * SS_STEP_NUM);

	return (int32_t)(sign * q);
}

int32_t ss_steps_to_um(int32_t steps)
{
	int64_t num = (int64_t)steps * SS_STEP_NUM;
	int sign = num < 0 ? -1 : 1;
	int64_t a = num < 0 ? -num : num;
	int64_t q = (a * 2 + SS_STEP_DEN) / (2 * SS_STEP_DEN);

	return (int32_t)(sign * q);
}

uint32_t ss_ramp_steps(uint32_t v0, uint32_t v1, uint32_t a)
{
	if (v1 <= v0) {
		return 0;
	}
	return (v1 * v1 - v0 * v0) / (2 * a);
}

bool ss_move_shape(uint32_t total, uint32_t v0, uint32_t vmax, uint32_t a,
		   struct ss_shape *out)
{
	uint32_t r;

	if (total == 0) {
		out->n_up = out->n_cruise = out->n_down = 0;
		out->v_peak = v0;
		return true;
	}
	r = ss_ramp_steps(v0, vmax, a);
	if (r > 0 && total >= 2 * r) {
		out->n_up = r;
		out->n_cruise = total - 2 * r;
		out->n_down = r;
		out->v_peak = vmax;
		return true;
	}
	if (total % 2 == 0) {
		uint32_t up = total / 2;
		uint64_t x = (uint64_t)v0 * v0 + (uint64_t)2 * a * up;

		out->n_up = up;
		out->n_cruise = 0;
		out->n_down = up;
		out->v_peak = (uint32_t)isqrt64((uint64_t)x);
	} else {
		uint32_t up = (total - 1) / 2;
		uint64_t x = (uint64_t)v0 * v0 + (uint64_t)2 * a * up;

		out->n_up = up;
		out->n_cruise = 1;
		out->n_down = up;
		out->v_peak = (uint32_t)isqrt64((uint64_t)x);
	}
	return true;
}

static uint32_t ramp_interval_us(uint32_t k, uint32_t v0, uint32_t a)
{
	uint64_t v1 = v_scaled((uint64_t)v0 * v0 + (uint64_t)2 * a * k);
	uint64_t v2 = v_scaled((uint64_t)v0 * v0 + (uint64_t)2 * a * (k + 1));
	uint64_t num = 1000000ULL * (v2 - v1);
	uint64_t den = (uint64_t)a * (1u << 20);
	uint64_t q = (num + den / 2) / den;

	return q < 1 ? 1 : (uint32_t)q;
}

static uint32_t speed_interval_us(uint32_t v)
{
	uint32_t q;

	if (v == 0) {
		return 1000000;
	}
	q = (1000000u + v / 2) / v;
	return q < 1 ? 1 : q;
}

uint32_t ss_interval_us(uint32_t n, const struct ss_shape *sh, uint32_t v0, uint32_t a)
{
	uint32_t total = sh->n_up + sh->n_cruise + sh->n_down;

	if (n >= total) {
		return 1;
	}
	if (n < sh->n_up) {
		return ramp_interval_us(n, v0, a);
	}
	if (n < sh->n_up + sh->n_cruise) {
		return speed_interval_us(sh->v_peak);
	}
	uint32_t j = n - sh->n_up - sh->n_cruise;
	uint32_t k = sh->n_down - 1 - j;

	return ramp_interval_us(k, v0, a);
}

uint32_t ss_deadline_us(uint32_t total, bool reversed)
{
	uint64_t d;
	struct ss_shape sh;

	if (total == 0) {
		return 1000;
	}
	ss_move_shape(total, SS_V_START, SS_V_MAX, SS_ACCEL, &sh);
	double ideal;

	if (sh.n_up == 0) {
		ideal = 1000000.0 * total / SS_V_START;
	} else {
		uint64_t vp_s = v_scaled((uint64_t)SS_V_START * SS_V_START
					 + (uint64_t)2 * SS_ACCEL * sh.n_up);
		double ramp = 2.0 * 1000000.0 * (double)(vp_s - (uint64_t)SS_V_START * (1u << 20))
			      / ((double)SS_ACCEL * (1u << 20));
		double cruise = sh.n_cruise ? 1000000.0 * sh.n_cruise / sh.v_peak : 0.0;

		ideal = ceil(ramp + cruise);
	}
	d = (uint64_t)ideal * 125;
	d = (d + 99) / 100;
	if (reversed) {
		d += SS_PAUSE_US;
	}
	return (uint32_t)d;
}