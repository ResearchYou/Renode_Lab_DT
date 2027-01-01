/* The pure functions of the interlocking.  Your code goes here.
 * Missing: every answer.  No routes conflict, need a point, are admitted or may show green. */
#include "rl_pure.h"

int rl_conflict(int a, int b)
{
	(void)a;
	(void)b;
	return 0;
}

int rl_points_need(int route, int point)
{
	(void)route;
	(void)point;
	return 0;
}

int rl_admits(int route, unsigned int free_mask)
{
	(void)route;
	(void)free_mask;
	return 0;
}

int rl_aspect(int route, int p1_n, int p1_r, int p2_n, int p2_r, unsigned int free_mask)
{
	(void)route;
	(void)p1_n;
	(void)p1_r;
	(void)p2_n;
	(void)p2_r;
	(void)free_mask;
	return 0;
}
