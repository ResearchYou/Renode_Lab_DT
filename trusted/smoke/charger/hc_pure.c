/* lean's arithmetic behind the signatures of hc.h: integers only, no heap, no Zephyr. */
#include <stdint.h>

#include "hc_pure.h"

static int iabs(int x)
{
	return x < 0 ? -x : x;
}

int hc_counts_to_mv(int raw, int full_mv)
{
	return (int)(((int32_t)raw * full_mv + 2047) / 4095);
}

int hc_power_mw(int mv, int ma)
{
	return (int)(((int64_t)mv * ma + 500) / 1000);
}

int hc_mean_power_mw(const int *mv, const int *ma, int n)
{
	int64_t sum = 0;

	for (int k = 0; k < n; k++)
		sum += (int64_t)mv[k] * ma[k];
	return (int)((sum + 500 * (int64_t)n) / (1000 * (int64_t)n));
}

/* Incremental conductance; with the voltage as it was, perturb and observe. */
static int inc_next(int v_prev, int i_prev, int v_now, int i_now, int d)
{
	int dv = v_now - v_prev, di = i_now - i_prev;

	if (iabs(dv) < 40) {
		if (!(hc_power_mw(v_now, i_now) > hc_power_mw(v_prev, i_prev)))
			d = -d;
	} else {
		int64_t s = (int64_t)di * v_now + (int64_t)i_now * dv;

		if (dv < 0)
			s = -s;
		if (s > 0)
			d = -1;
		else if (s < 0)
			d = 1;
	}
	return d;
}

int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step)
{
	int d = inc_next(v_prev, i_prev, v_now, i_now, *dir);
	int nd = duty + d * step;

	if (nd < 0 || nd > HC_DUTY_MAX) {
		d = -d;
		nd = duty + d * step;
	}
	if (nd < 0)
		nd = 0;
	if (nd > HC_DUTY_MAX)
		nd = HC_DUTY_MAX;
	*dir = d;
	return nd;
}

int hc_charge_stage(int stage, int vbat_mv)
{
	if (stage == HC_BULK)
		return vbat_mv >= HC_V_LIM_MV ? HC_ABSORB : HC_BULK;
	return vbat_mv < HC_V_BULK_MV ? HC_BULK : HC_ABSORB;
}
