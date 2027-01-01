/* Smoke: the pure functions, as yard.py has them. */
#include "rl.h"

static const unsigned int own[RL_ROUTES + 1] = {
	0,
	(1u << RL_T1) | (1u << RL_M), (1u << RL_T1) | (1u << RL_L),
	(1u << RL_T2) | (1u << RL_M), (1u << RL_T2) | (1u << RL_L),
	(1u << RL_T1) | (1u << RL_AW), (1u << RL_T1) | (1u << RL_AW),
	(1u << RL_T2) | (1u << RL_AE), (1u << RL_T2) | (1u << RL_AE),
};

int rl_conflict(int a, int b)
{
	return (own[a] & own[b]) != 0;
}

int rl_points_need(int route, int point)
{
	/* routes 1, 2, 5, 6 use P1; odd routes need normal */
	int p = (route == 1 || route == 2 || route == 5 || route == 6) ? RL_P1 : RL_P2;

	if (p != point) {
		return 0;
	}
	return (route & 1) ? 1 : 2;
}

int rl_admits(int route, unsigned int free_mask)
{
	return (free_mask & own[route]) == own[route];
}

int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)
{
	int need, ok;

	if (route < 1 || route > RL_ROUTES) {
		return 0;
	}
	need = rl_points_need(route, RL_P1);
	if (need) {
		ok = need == 1 ? p1_n : p1_r;
	} else {
		need = rl_points_need(route, RL_P2);
		ok = need == 1 ? p2_n : p2_r;
	}
	return ok && rl_admits(route, free_mask);
}
