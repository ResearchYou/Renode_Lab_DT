/* What the notches have to remember between two blocks. TODO: this is enough for one of the three. */
#ifndef NOTCH_STATE_H
#define NOTCH_STATE_H

#include "gara_audio.h"

struct notch {
	int32_t x1, x2; /* the last two inputs */
	int32_t y1, y2; /* the last two outputs, with GUARD more bits */
};

#endif
