/* What the filter has to remember between two blocks. Yours: change it as you need. */
#ifndef FIR_STATE_H
#define FIR_STATE_H

#include "gara_audio.h"

struct fir {
	int16_t todo; /* TODO: the part of the input that the next block still needs */
};

#endif
