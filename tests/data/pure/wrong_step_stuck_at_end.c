/* right_a.c with one change: stays at an end for good. */
#include <stdint.h>
#include "hc_pure.h"

int hc_counts_to_mv(int raw, int full_mv)
{
	return (int)(((int64_t)raw * full_mv + 2047) / 4095);
}

int hc_power_mw(int mv, int ma)
{
	return (int)(((int64_t)mv * ma + 500) / 1000);
}

int hc_mean_power_mw(const int *mv, const int *ma, int n)
{
	int64_t uw = 0;

	for (int k = 0; k < n; k++)
		uw += (int64_t)mv[k] * ma[k];
	return (int)((uw + 500LL * n) / (1000LL * n));
}

int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step)
{
	int64_t before = (int64_t)v_prev * i_prev;
	int64_t now = (int64_t)v_now * i_now;

	if (now < before)
		*dir = -*dir;
	if (duty <= 0 || duty >= HC_DUTY_MAX)
		return duty;
	duty += *dir * step;
	if (duty < 0)
		duty = 0;
	if (duty > HC_DUTY_MAX)
		duty = HC_DUTY_MAX;
	return duty;
}

int hc_charge_stage(int stage, int vbat_mv)
{
	if (stage == HC_BULK)
		return vbat_mv >= HC_V_LIM_MV ? HC_ABSORB : HC_BULK;
	return vbat_mv < HC_V_BULK_MV ? HC_BULK : HC_ABSORB;
}
