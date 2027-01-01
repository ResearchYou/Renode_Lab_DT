/* WRONG, one change to right_b.c: either detection bit of the route's point will do. */
#include <stdbool.h>

#include "rl_pure.h"

static bool uses(int route, int section)
{
	switch (route) {
	case 1:
		return section == RL_T1 || section == RL_M;
	case 2:
		return section == RL_T1 || section == RL_L;
	case 3:
		return section == RL_T2 || section == RL_M;
	case 4:
		return section == RL_T2 || section == RL_L;
	case 5:
	case 6:
		return section == RL_T1 || section == RL_AW;
	case 7:
	case 8:
		return section == RL_T2 || section == RL_AE;
	default:
		return false;
	}
}

int rl_conflict(int a, int b)
{
	int s;

	for (s = RL_AW; s <= RL_AE; s++) {
		if (uses(a, s) && uses(b, s))
			return 1;
	}
	return 0;
}

int rl_points_need(int route, int point)
{
	switch (route) {
	case 1:
	case 5:
		return point == RL_P1 ? 1 : 0;
	case 2:
	case 6:
		return point == RL_P1 ? 2 : 0;
	case 3:
	case 7:
		return point == RL_P2 ? 1 : 0;
	case 4:
	case 8:
		return point == RL_P2 ? 2 : 0;
	default:
		return 0;
	}
}

int rl_admits(int route, unsigned int free_mask)
{
	int s, owned = 0;

	for (s = RL_AW; s <= RL_AE; s++) {
		if (!uses(route, s))
			continue;
		owned++;
		if (!(free_mask & (1u << s)))
			return 0;
	}
	return owned > 0;
}

int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)
{
	bool proved;

	switch (route) {
	case 1:
	case 5:
		proved = p1_n || p1_r;
		break;
	case 2:
	case 6:
		proved = p1_n || p1_r;
		break;
	case 3:
	case 7:
		proved = p2_n || p2_r;
		break;
	case 4:
	case 8:
		proved = p2_n || p2_r;
		break;
	default:
		return 0;
	}
	return proved && rl_admits(route, free_mask);
}
