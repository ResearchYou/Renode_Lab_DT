/* Your phase sequencer: what the next phase is, what the lamps show, how long a crossing
 * needs. The declarations are in include/corridor.h, the rules in the statement (problem.md).
 * These functions are tested on the grader's computer without the emulator.
 */
#include "corridor.h"

/* The flashing green clearance must let a pedestrian cross the whole width at 1.2 m/s of the
 * street (the bench runs ten times faster), and is never shorter than that time (rule R6). */
uint32_t clearance_ms(uint32_t width_mm)
{
	(void)width_mm;
	return 0;
}

/* The six phases follow in the order of the statement (rule R3); every phase has the duration
 * the statement and the plan give it (rules R3 and R5). Return 1 and set *next when ph has
 * lasted long enough, otherwise 0. *consume is 1 when this step takes one pending request. */
int seq_step(enum phase ph, uint32_t elapsed_ms, int pending,
	     const struct plan *p, uint32_t width_mm,
	     enum phase *next, int *consume)
{
	(void)ph;
	(void)elapsed_ms;
	(void)pending;
	(void)p;
	(void)width_mm;
	(void)next;
	*consume = 0;
	return 0;
}

/* The lamp mask of a phase: never two conflicting lamps (rule R2), exactly one lamp in each of
 * the three groups unless a flashing lamp is in its dark half (rule R7). */
uint32_t seq_aspects(enum phase ph, uint8_t ped_mode, int flash_on,
		     int preempt_group, uint32_t ped_clear_ms)
{
	(void)ph;
	(void)ped_mode;
	(void)flash_on;
	(void)preempt_group;
	(void)ped_clear_ms;
	return LAMP_MAIN_R | LAMP_CROSS_R | LAMP_PED_R;
}
