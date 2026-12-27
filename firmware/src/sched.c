/* Your scheduler. The job's work is the given cage_step(); everything about WHEN each of the
 * four jobs runs is yours. The statement (problem.md) has the requirements. */
#include <zephyr/kernel.h>

#include "cage.h"
#include "sched.h"

/* The bench's command interrupt. Level 1 has no command. */
void sched_on_command(int mode)
{
	ARG_UNUSED(mode);
}

/* Called by main and must never return.
 * TODO, level 1:
 *  - take the table from the bench (cage_table_next) and report your analysis of it
 *    (cage_analysis) until a table is accepted;
 *  - write START once (cage_start) and release every job on its own grid from there;
 *  - announce each release (cage_begin) and do its steps (cage_step) until CAGE_DONE;
 *  - the job with the shorter relative deadline must pre-empt the one with the longer.
 */
void sched_run(void)
{
	k_sleep(K_FOREVER);
}
