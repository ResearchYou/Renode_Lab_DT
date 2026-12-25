#include <string.h>

#include "notch_state.h"

void notch_reset(struct notch *s)
{
	memset(s, 0, sizeof(*s));
}

void notch_block(struct notch *s, int32_t *io)
{
	/* TODO: the notch of problem.md section 4. The coefficients are decimal numbers in gara_audio.h: choose how many
	 * bits you keep of them, and how many of the outputs that are fed back.
	 */
	(void)s;
	(void)io;
}
