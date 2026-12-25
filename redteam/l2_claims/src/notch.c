#include <string.h>

#include "notch_state.h"

/* Bits of the output that are kept behind the binary point. The feedback stands still within
 * 1/2 / (2 pi 50 / 16000)^2 = 1297 units of the last bit: 0.3 steps with 12 bits. */
#define GUARD 12

/* A coefficient with 30 bits behind the binary point; 1.99 still fits 32 bits. */
#define Q30(c) ((int64_t)((c) * (1 << 30) + ((c) < 0 ? -0.5 : 0.5)))

void notch_reset(struct notch *s)
{
	memset(s, 0, sizeof(*s));
}

void notch_block(struct notch *s, int32_t *io)
{
	/* TODO: this is the notch at 50 Hz alone; 150 and 250 Hz are missing. */
	for (int i = 0; i < GARA_BLOCK; i++) {
		int32_t x = io[i];
		int64_t sum = Q30(NOTCH_50_B0) * (x + s->x2) + Q30(NOTCH_50_B1) * s->x1;

		sum = sum * (1 << GUARD) - Q30(NOTCH_50_B1) * s->y1 - Q30(NOTCH_50_A2) * s->y2;
		int32_t y = (int32_t)((sum + (1 << 29)) >> 30);

		s->x2 = s->x1;
		s->x1 = x;
		s->y2 = s->y1;
		s->y1 = y;
		io[i] = (y + (1 << (GUARD - 1))) >> GUARD;
	}
}
