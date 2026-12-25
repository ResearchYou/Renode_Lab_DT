#include <string.h>

#include "notch_state.h"

/* Bits of the output that are kept behind the binary point. The feedback stands still within
 * 1/2 / (2 pi 50 / 16000)^2 = 1297 units of the last bit: 0.3 steps with 12 bits.
 * At 150 and 250 Hz it is less. */
#define GUARD 12

/* Coefficients with 30 bits behind the binary point; 1.99 still fits 32 bits. */
#define Q30(c) ((int32_t)((c) * (1 << 30) + ((c) < 0 ? -0.5 : 0.5)))

static const struct {
	int32_t b0, b1, a2;
} coefficients[NOTCHES] = {
	{Q30(NOTCH_50_B0), Q30(NOTCH_50_B1), Q30(NOTCH_50_A2)},
	{Q30(NOTCH_150_B0), Q30(NOTCH_150_B1), Q30(NOTCH_150_A2)},
	{Q30(NOTCH_250_B0), Q30(NOTCH_250_B1), Q30(NOTCH_250_A2)},
};

void notch_reset(struct notch *s)
{
	memset(s, 0, sizeof(*s));
}

static void section_block(struct section *s, int64_t b0, int64_t b1, int64_t a2, int32_t *io)
{
	for (int i = 0; i < GARA_BLOCK; i++) {
		int32_t x = io[i];
		int64_t sum = b0 * (x + s->x2) + b1 * s->x1;

		sum = sum * (1 << GUARD) - b1 * s->y1 - a2 * s->y2;
		int32_t y = (int32_t)((sum + (1 << 29)) >> 30);

		s->x2 = s->x1;
		s->x1 = x;
		s->y2 = s->y1;
		s->y1 = y;
		io[i] = (y + (1 << (GUARD - 1))) >> GUARD;
	}
}

void notch_block(struct notch *s, int32_t *io)
{
	for (int k = 0; k < NOTCHES; k++) {
		section_block(&s->section[k], coefficients[k].b0, coefficients[k].b1, coefficients[k].a2, io);
	}
}
