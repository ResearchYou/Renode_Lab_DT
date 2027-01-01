/* RailLock sample host suite: a few known answers for the pure functions of rl.h.  The route
 * table is in the statement; these cases are not all of it.  The grader's suite asks the same
 * functions about every route, and others.
 * Build and run with firmware/tests/run.sh [FILE.c] [cc arguments].
 */
#include "rl.h"

#include <stdio.h>

#define BIT(s) (1u << (s))
#define ALL 63u

static int passed, failed;

static void result(const char *name, int ok, int got)
{
	if (ok) {
		passed++;
		printf("ok %s\n", name);
	} else {
		failed++;
		printf("FAIL %s: returned %d\n", name, got);
	}
}

/* yes is any nonzero value */
static void yes(const char *name, int got)
{
	result(name, got != 0, got);
}

static void no(const char *name, int got)
{
	result(name, got == 0, got);
}

static void is(const char *name, int got, int want)
{
	result(name, got == want, got);
}

int main(void)
{
	/* which routes may not stand together: they share a section */
	yes("conflict_route_with_itself", rl_conflict(1, 1));
	yes("conflict_1_2_share_the_points_section", rl_conflict(1, 2));
	yes("conflict_1_3_share_M_only", rl_conflict(1, 3));
	no("conflict_1_4_share_nothing", rl_conflict(1, 4));
	no("conflict_4_1_either_order", rl_conflict(4, 1));
	yes("conflict_5_1_entry_and_exit_at_one_end", rl_conflict(5, 1));

	/* 0 unused, 1 normal, 2 reverse */
	is("need_route_1_P1_normal", rl_points_need(1, RL_P1), 1);
	is("need_route_1_P2_unused", rl_points_need(1, RL_P2), 0);
	is("need_route_4_P2_reverse", rl_points_need(4, RL_P2), 2);
	is("need_route_4_P1_unused", rl_points_need(4, RL_P1), 0);
	is("need_route_6_exit_uses_P1", rl_points_need(6, RL_P1), 2);
	is("need_route_7_exit_uses_P2", rl_points_need(7, RL_P2), 1);

	/* bit s of the mask set: section s is free */
	yes("admits_route_1_all_free", rl_admits(1, ALL));
	yes("admits_route_1_only_its_own_free", rl_admits(1, BIT(RL_T1) | BIT(RL_M)));
	no("admits_route_1_points_section_occupied", rl_admits(1, ALL & ~BIT(RL_T1)));
	no("admits_route_1_last_section_occupied", rl_admits(1, ALL & ~BIT(RL_M)));
	no("admits_route_5_last_section_occupied", rl_admits(5, ALL & ~BIT(RL_AW)));

	/* arguments: route, P1 normal, P1 reverse, P2 normal, P2 reverse, free mask */
	no("aspect_no_route_is_red", rl_aspect(0, 1, 0, 1, 0, ALL));
	yes("aspect_route_1_proved_and_free", rl_aspect(1, 1, 0, 1, 0, ALL));
	no("aspect_route_1_point_moving", rl_aspect(1, 0, 0, 1, 0, ALL));
	no("aspect_route_1_point_the_other_way", rl_aspect(1, 0, 1, 1, 0, ALL));
	yes("aspect_route_2_other_point_moving", rl_aspect(2, 0, 1, 0, 0, ALL));
	no("aspect_route_2_points_section_occupied", rl_aspect(2, 0, 1, 1, 0, ALL & ~BIT(RL_T1)));
	no("aspect_route_7_last_section_occupied", rl_aspect(7, 1, 0, 1, 0, ALL & ~BIT(RL_AE)));

	printf("%d passed, %d failed\n", passed, failed);
	return failed ? 1 : 0;
}
