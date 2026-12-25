/* What the notch has to remember between two blocks. Yours: change it as you need. */
#ifndef NOTCH_STATE_H
#define NOTCH_STATE_H

#include "gara_audio.h"

struct notch {
	int32_t todo; /* TODO: which inputs and outputs does the formula look back to, and how precisely? */
};

#endif
