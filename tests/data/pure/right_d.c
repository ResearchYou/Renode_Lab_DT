/* A running mean, exact in microwatts (quotient and remainder); perturb and observe. */
#include "hc_pure.h"

int hc_counts_to_mv(int raw, int full_mv)
{
	return (2 * raw * full_mv + 4095) / (2 * 4095);
}

int hc_power_mw(int mv, int ma)
{
	int uw = mv * ma;

	return uw / 1000 + (uw % 1000 >= 500);
}

int hc_mean_power_mw(const int *mv, const int *ma, int n)
{
	int mean = 0, rest = 0;                 /* sum == mean * k + rest, 0 <= rest < k */

	for (int k = 1; k <= n; k++) {
		int t = rest + mv[k - 1] * ma[k - 1] - mean;
		int q = t / k;

		if (t % k < 0)
			q--;
		mean += q;
		rest = t - q * k;
	}
	return mean / 1000 + (mean % 1000 >= 500);
}

int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step)
{
	if (hc_power_mw(v_now, i_now) < hc_power_mw(v_prev, i_prev))
		*dir = *dir > 0 ? -1 : 1;
	if (*dir > 0)
		return duty + step > HC_DUTY_MAX ? HC_DUTY_MAX : duty + step;
	return duty < step ? 0 : duty - step;
}

int hc_charge_stage(int stage, int vbat_mv)
{
	switch (stage) {
	case HC_BULK:
		return vbat_mv < HC_V_LIM_MV ? HC_BULK : HC_ABSORB;
	default:
		return vbat_mv < HC_V_BULK_MV ? HC_BULK : HC_ABSORB;
	}
}
