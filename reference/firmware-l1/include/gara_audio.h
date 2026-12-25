/* The functions you write. The host tests call q15_sat, fir_reset and fir_block; main.c calls the engine.
 * Given: the grader uses its own copy. */
#ifndef GARA_AUDIO_H
#define GARA_AUDIO_H

#include <stdint.h>

#define GARA_BLOCK 128 /* samples in one half of a buffer: 8 ms at 16,000 Hz */
#define GARA_TAPS  63

/* The low-pass filter: q15, so 32768 stands for 1.0. The magnitudes add up to 63958, that is 1.952. */
extern const int16_t gara_fir[GARA_TAPS];

struct fir; /* what the filter remembers between two blocks: you define it in src/fir_state.h */

/* q15.c: the value itself when it fits 16 bits, otherwise the nearest limit, 32767 or -32768. */
int16_t q15_sat(int32_t value);

/* fir.c: forget everything, as if only zeros had come so far. */
void fir_reset(struct fir *f);

/* fir.c: filter the next 128 samples. The samples of the calls before count as the past. */
void fir_block(struct fir *f, const int16_t *in, int16_t *out);

/* engine.c: called once after the start. Set up filter, buffers and interrupt, then start the codec. */
void engine_start(void);

/* engine.c: called again and again from the main thread. It may block. */
void engine_work(void);

#endif
