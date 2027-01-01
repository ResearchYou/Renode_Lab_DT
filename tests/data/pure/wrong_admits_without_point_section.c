/* WRONG, one change to right_a.c: the point's section is left out of admits. */
#include "rl_pure.h"

#define BIT(s) (1u << (s))

static const unsigned int owns[RL_ROUTES + 1] = {
	0,
	BIT(RL_T1) | BIT(RL_M),  BIT(RL_T1) | BIT(RL_L),
	BIT(RL_T2) | BIT(RL_M),  BIT(RL_T2) | BIT(RL_L),
	BIT(RL_T1) | BIT(RL_AW), BIT(RL_T1) | BIT(RL_AW),
	BIT(RL_T2) | BIT(RL_AE), BIT(RL_T2) | BIT(RL_AE),
};
static const int need[RL_ROUTES + 1][RL_POINTS] = {
	{0, 0}, {1, 0}, {2, 0}, {0, 1}, {0, 2}, {1, 0}, {2, 0}, {0, 1}, {0, 2},
};

static int known(int route)
{
	return route >= 1 && route <= RL_ROUTES;
}

int rl_conflict(int a, int b)
{
	return known(a) && known(b) && (owns[a] & owns[b]) != 0;
}

int rl_points_need(int route, int point)
{
	return known(route) ? need[route][point] : 0;
}

int rl_admits(int route, unsigned int free_mask)
{
	return known(route) && (free_mask & owns[route] & ~(BIT(RL_T1) | BIT(RL_T2))) ==
			       (owns[route] & ~(BIT(RL_T1) | BIT(RL_T2)));
}

int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)
{
	const int det[RL_POINTS][2] = { {p1_n, p1_r}, {p2_n, p2_r} };
	int p;

	if (!rl_admits(route, free_mask))
		return 0;
	for (p = RL_P1; p <= RL_P2; p++) {
		int want = rl_points_need(route, p);

		if (want && !det[p][want - 1])
			return 0;
	}
	return 1;
}
