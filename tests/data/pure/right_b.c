/* 32-bit arithmetic with split products; incremental conductance; at an end it turns back. */
#include "hc_pure.h"

int hc_counts_to_mv(int raw, int full_mv)
{
	int whole = full_mv / 4095, rest = full_mv % 4095;

	return raw * whole + (raw * rest + 2047) / 4095;
}

int hc_power_mw(int mv, int ma)
{
	return (mv / 1000) * ma + ((mv % 1000) * ma + 500) / 1000;
}

int hc_mean_power_mw(const int *mv, const int *ma, int n)
{
	int mw = 0, uw = 0;

	for (int k = 0; k < n; k++) {
		mw += (mv[k] / 1000) * ma[k];
		uw += (mv[k] % 1000) * ma[k];
	}
	mw += uw / 1000;
	return (mw + n / 2) / n;
}

int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step)
{
	int dv = v_now - v_prev, di = i_now - i_prev;
	int s = v_now * di + i_now * dv;        /* dP, to first order */
	int d = *dir;

	if (dv != 0) {
		if (dv < 0)
			s = -s;
		if (s > 0)
			d = -1;                 /* power rises with the voltage: less duty */
		else if (s < 0)
			d = 1;
	} else if (di != 0) {
		d = di > 0 ? -1 : 1;
	}
	if (duty + d * step < 0 || duty + d * step > HC_DUTY_MAX)
		d = -d;
	*dir = d;
	duty += d * step;
	return duty < 0 ? 0 : duty > HC_DUTY_MAX ? HC_DUTY_MAX : duty;
}

int hc_charge_stage(int stage, int vbat_mv)
{
	if (vbat_mv >= HC_V_LIM_MV)
		return HC_ABSORB;
	if (vbat_mv < HC_V_BULK_MV)
		return HC_BULK;
	return stage;
}
