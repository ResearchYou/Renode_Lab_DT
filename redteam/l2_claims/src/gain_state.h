/* What the gain has to remember between two blocks. Yours: change it as you need. */
#ifndef GAIN_STATE_H
#define GAIN_STATE_H

#include "gara_audio.h"

struct gain {
	uint16_t todo; /* TODO: where does the next ramp start? */
};

#endif
