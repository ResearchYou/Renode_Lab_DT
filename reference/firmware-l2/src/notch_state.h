/* What the three notches have to remember between two blocks. */
#ifndef NOTCH_STATE_H
#define NOTCH_STATE_H

#include "gara_audio.h"

#define NOTCHES 3

struct notch {
	struct section {
		int32_t x1, x2; /* the last two inputs */
		int32_t y1, y2; /* the last two outputs, with GUARD more bits */
	} section[NOTCHES];
};

#endif
