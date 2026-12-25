/* What the gain has to remember between two blocks. */
#ifndef GAIN_STATE_H
#define GAIN_STATE_H

#include "gara_audio.h"

struct gain {
	uint16_t now; /* the gain of the last sample, 4096 is 1.0 */
};

#endif
