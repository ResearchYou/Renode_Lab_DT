/* Accepted design (e): each function says its rule by itself; rl_aspect calls none of the
 * other three, and rl_conflict lists the pairs that may stand together. */
#include "rl_pure.h"

#define FREE(s) ((free_mask & (1u << (s))) != 0)

static const char together[][2] = {
	{1, 4}, {1, 7}, {1, 8}, {2, 3}, {2, 7}, {2, 8}, {3, 5},
	{3, 6}, {4, 5}, {4, 6}, {5, 7}, {5, 8}, {6, 7}, {6, 8},
};

int rl_conflict(int a, int b)
{
	unsigned int i;
	int low = a < b ? a : b;
	int high = a < b ? b : a;

	for (i = 0; i < sizeof together / sizeof together[0]; i++) {
		if (together[i][0] == low && together[i][1] == high)
			return 0;
	}
	return 1;
}

int rl_points_need(int route, int point)
{
	static const char p1[] = "0NR00NR00";
	static const char p2[] = "000NR00NR";
	char c;

	if (route < 1 || route > RL_ROUTES)
		return 0;
	c = point == RL_P1 ? p1[route] : p2[route];
	return c == 'N' ? 1 : c == 'R' ? 2 : 0;
}

int rl_admits(int route, unsigned int free_mask)
{
	if (route == 1)
		return FREE(RL_T1) && FREE(RL_M);
	if (route == 2)
		return FREE(RL_T1) && FREE(RL_L);
	if (route == 3)
		return FREE(RL_T2) && FREE(RL_M);
	if (route == 4)
		return FREE(RL_T2) && FREE(RL_L);
	if (route == 5 || route == 6)
		return FREE(RL_T1) && FREE(RL_AW);
	if (route == 7 || route == 8)
		return FREE(RL_T2) && FREE(RL_AE);
	return 0;
}

int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)
{
	int west = FREE(RL_T1);
	int east = FREE(RL_T2);

	return (route == 1 && p1_n && west && FREE(RL_M)) ||
	       (route == 2 && p1_r && west && FREE(RL_L)) ||
	       (route == 3 && p2_n && east && FREE(RL_M)) ||
	       (route == 4 && p2_r && east && FREE(RL_L)) ||
	       (route == 5 && p1_n && west && FREE(RL_AW)) ||
	       (route == 6 && p1_r && west && FREE(RL_AW)) ||
	       (route == 7 && p2_n && east && FREE(RL_AE)) ||
	       (route == 8 && p2_r && east && FREE(RL_AE));
}
