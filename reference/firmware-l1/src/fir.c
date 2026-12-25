#include <string.h>

#include "fir_state.h"

#define PAST (GARA_TAPS - 1)

void fir_reset(struct fir *f)
{
	memset(f, 0, sizeof(*f));
}

void fir_block(struct fir *f, const int16_t *in, int16_t *out)
{
	int16_t line[PAST + GARA_BLOCK]; /* the past, then the block */

	memcpy(line, f->past, sizeof(f->past));
	memcpy(&line[PAST], in, GARA_BLOCK * sizeof(*in));
	for (int i = 0; i < GARA_BLOCK; i++) {
		/* 1.952 * 32768 * 32768 is below 2^31: 32 bits hold every partial sum. */
		int32_t sum = 1 << 14; /* half of the last bit that stays: the shift then rounds */

		for (int k = 0; k < GARA_TAPS; k++) {
			sum += (int32_t)gara_fir[k] * line[PAST + i - k];
		}
		out[i] = q15_sat(sum >> 15);
	}
	memcpy(f->past, &line[GARA_BLOCK], sizeof(f->past));
}
