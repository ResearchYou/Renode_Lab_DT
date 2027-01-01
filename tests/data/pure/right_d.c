/* Accepted design (d): a table of structs, one setting per point.  A proved point is one whose
 * two detection bits read exactly as the setting. */
#include <stddef.h>

#include "rl_pure.h"

enum setting { ANY, NORMAL, REVERSE };

struct route {
	enum setting p1;
	enum setting p2;
	enum rl_section first;
	enum rl_section second;
};

static const struct route table[RL_ROUTES] = {
	{ NORMAL,  ANY,     RL_T1, RL_M  },
	{ REVERSE, ANY,     RL_T1, RL_L  },
	{ ANY,     NORMAL,  RL_T2, RL_M  },
	{ ANY,     REVERSE, RL_T2, RL_L  },
	{ NORMAL,  ANY,     RL_T1, RL_AW },
	{ REVERSE, ANY,     RL_T1, RL_AW },
	{ ANY,     NORMAL,  RL_T2, RL_AE },
	{ ANY,     REVERSE, RL_T2, RL_AE },
};

static const struct route *find(int route)
{
	return route >= 1 && route <= RL_ROUTES ? &table[route - 1] : NULL;
}

static int proved(enum setting want, int n, int r)
{
	switch (want) {
	case NORMAL:
		return n && !r;
	case REVERSE:
		return r && !n;
	default:
		return 1;
	}
}

int rl_conflict(int a, int b)
{
	const struct route *x = find(a), *y = find(b);

	if (!x || !y)
		return 0;
	return x->first == y->first || x->first == y->second ||
	       x->second == y->first || x->second == y->second;
}

int rl_points_need(int route, int point)
{
	const struct route *x = find(route);

	if (!x)
		return ANY;
	return point == RL_P1 ? x->p1 : x->p2;
}

int rl_admits(int route, unsigned int free_mask)
{
	const struct route *x = find(route);

	return x && ((free_mask >> x->first) & 1u) && ((free_mask >> x->second) & 1u);
}

int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)
{
	const struct route *x = find(route);

	if (!x || !rl_admits(route, free_mask))
		return 0;
	return proved(x->p1, p1_n, p1_r) && proved(x->p2, p2_n, p2_r);
}
