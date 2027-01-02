/* Every power rounded for itself; perturb and observe from a table of signs. */
#include "hc_pure.h"

static int rounded(int num, int den)
{
	return (num + den / 2) / den;
}

int hc_counts_to_mv(int raw, int full_mv)
{
	return rounded(raw * full_mv, 4095);
}

int hc_power_mw(int mv, int ma)
{
	return rounded(mv * ma, 1000);
}

int hc_mean_power_mw(const int *mv, const int *ma, int n)
{
	int sum = 0;

	for (int k = 0; k < n; k++)
		sum += hc_power_mw(mv[k], ma[k]);
	return rounded(sum, n);
}

int hc_step(int v_prev, int i_prev, int v_now, int i_now, int duty, int *dir, int step)
{
	/* [last direction down, up][power fell, equal, rose] */
	static const int next[2][3] = { { 1, -1, -1 }, { -1, 1, 1 } };
	int dp = hc_power_mw(v_now, i_now) - hc_power_mw(v_prev, i_prev);
	int d = next[*dir > 0][dp < 0 ? 0 : dp == 0 ? 1 : 2];
	int out = duty + d * step;

	*dir = d;
	if (out > HC_DUTY_MAX)
		out = HC_DUTY_MAX;
	if (out < 0)
		out = 0;
	return out;
}

int hc_charge_stage(int stage, int vbat_mv)
{
	int holding = stage == HC_ABSORB;

	holding = holding ? vbat_mv >= HC_V_BULK_MV : vbat_mv >= HC_V_LIM_MV;
	return holding ? HC_ABSORB : HC_BULK;
}
