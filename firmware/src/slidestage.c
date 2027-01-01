/* SlideStage: the target side. Yours to write; this stub builds and does nothing.
 * The steps are made in an interrupt; the processor sleeps between them. */
#include "ss.h"

/* Missing: the timer and its interrupt, the step pulses with DIR and ENABLE, the soft limits,
 * the pause after a change of direction and the answer. */
void ss_start(void)
{
}

void ss_move(int32_t x_um, int32_t y_um)
{
	(void)x_um; (void)y_um;
}

void ss_home(void)
{
}
