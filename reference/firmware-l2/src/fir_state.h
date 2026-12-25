/* What the filter has to remember between two blocks. */
#ifndef FIR_STATE_H
#define FIR_STATE_H

#include "gara_audio.h"

struct fir {
	int16_t past[GARA_TAPS - 1]; /* the last 62 inputs, oldest first */
};

#endif
