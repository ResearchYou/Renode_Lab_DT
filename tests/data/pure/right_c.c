/* Accepted design (c): everything computed from the route number.  Conflict and admits hand
 * back bit patterns, so "yes" is any nonzero value. */
#include "rl_pure.h"

static int point_of(int route)
{
	return ((route - 1) / 2) % 2;
}

static int is_reverse(int route)
{
	return (route - 1) % 2;
}

static unsigned int sections_of(int route)
{
	unsigned int at_point, other;

	if (route < 1 || route > RL_ROUTES)
		return 0u;
	at_point = 1u << (point_of(route) ? RL_T2 : RL_T1);
	if (route <= 4)
		other = 1u << (RL_M + is_reverse(route));
	else
		other = 1u << (point_of(route) ? RL_AE : RL_AW);
	return at_point | other;
}

int rl_conflict(int a, int b)
{
	return (int)(sections_of(a) & sections_of(b));
}

int rl_points_need(int route, int point)
{
	if (route < 1 || route > RL_ROUTES || point != point_of(route))
		return 0;
	return 1 + is_reverse(route);
}

int rl_admits(int route, unsigned int free_mask)
{
	unsigned int want = sections_of(route);

	if (!want || (want & ~free_mask))
		return 0;
	return (int)want;
}

int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)
{
	int n, r;

	if (!rl_admits(route, free_mask))
		return 0;
	n = point_of(route) ? p2_n : p1_n;
	r = point_of(route) ? p2_r : p1_r;
	return is_reverse(route) ? r : n;
}
