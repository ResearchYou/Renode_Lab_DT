/* The pure functions of the interlocking. */
#include "rl_pure.h"

#define BIT(s) (1u << (s))

/* The route table: the two sections behind each route's signal.  One of them holds the route's
 * point, so everything else about a route's point follows from this. */
static const unsigned int owns[RL_ROUTES + 1] = {
	0,
	BIT(RL_T1) | BIT(RL_M),  BIT(RL_T1) | BIT(RL_L),
	BIT(RL_T2) | BIT(RL_M),  BIT(RL_T2) | BIT(RL_L),
	BIT(RL_T1) | BIT(RL_AW), BIT(RL_T1) | BIT(RL_AW),
	BIT(RL_T2) | BIT(RL_AE), BIT(RL_T2) | BIT(RL_AE),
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
	if (!known(route) || point != ((owns[route] & BIT(RL_T1)) ? RL_P1 : RL_P2)) {
		return 0;
	}
	/* the table's odd routes are the straight ones, through M */
	return (route & 1) ? 1 : 2;
}

int rl_admits(int route, unsigned int free_mask)
{
	return known(route) && (free_mask & owns[route]) == owns[route];
}

int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)
{
	int need;

	/* route 0 is no route: red */
	if (!rl_admits(route, free_mask)) {
		return 0;
	}
	need = rl_points_need(route, RL_P1);
	if (need) {
		return need == 1 ? p1_n : p1_r;
	}
	return rl_points_need(route, RL_P2) == 1 ? p2_n : p2_r;
}
