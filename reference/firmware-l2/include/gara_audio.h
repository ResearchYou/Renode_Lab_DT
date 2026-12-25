/* The functions you write. The host tests call all but the engine's; main.c calls the engine.
 * Given: the grader uses its own copy. */
#ifndef GARA_AUDIO_H
#define GARA_AUDIO_H

#include <stdint.h>

#define GARA_BLOCK 128 /* samples in one half of a buffer: 8 ms at 16,000 Hz */
#define GARA_TAPS  63

/* The low-pass filter: q15, so 32768 stands for 1.0. The magnitudes add up to 63958, that is 1.952. */
extern const int16_t gara_fir[GARA_TAPS];

/* The notches at 50, 150 and 250 Hz: 20, 30 and 40 Hz wide (problem.md section 3). You choose how to hold these numbers. */
#define NOTCH_50_B0 0.996088350
#define NOTCH_50_B1 (-1.991792689)
#define NOTCH_50_A2 0.992176700
#define NOTCH_150_B0 0.994143941
#define NOTCH_150_B1 (-1.984839416)
#define NOTCH_150_A2 0.988287882
#define NOTCH_250_B0 0.992207064
#define NOTCH_250_B1 (-1.974858631)
#define NOTCH_250_A2 0.984414127

struct fir; /* what the filter remembers between two blocks: you define it in src/fir_state.h */

struct notch; /* what the three notches remember: you define it in src/notch_state.h */
struct gain; /* the gain in use: you define it in src/gain_state.h */

/* q15.c: the value itself when it fits 16 bits, otherwise the nearest limit, 32767 or -32768. */
int16_t q15_sat(int32_t value);

/* fir.c: forget everything, as if only zeros had come so far. */
void fir_reset(struct fir *f);

/* fir.c: filter the next 128 samples. The samples of the calls before count as the past.
 * out is in steps of the input, but not limited: it can be beyond 16 bits. */
void fir_block(struct fir *f, const int16_t *in, int32_t *out);

/* notch.c: forget everything. */
void notch_reset(struct notch *s);

/* notch.c: take the hum at 50, 150 and 250 Hz out of the next 128 samples, in place. Not limited either. */
void notch_block(struct notch *s, int32_t *io);

/* gain.c: the gain in use becomes 1.0. */
void gain_reset(struct gain *g);

/* gain.c: multiply 128 samples, then limit them to 16 bits. The gain moves in a straight line from the one in use
 * to the target (4096 is 1.0) and reaches it with the last sample. */
void gain_block(struct gain *g, const int32_t *in, int16_t *out, uint16_t target);

/* engine.c: called once after the start. Set up filter, buffers and interrupt, then start the codec. */
void engine_start(void);

/* engine.c: called again and again from the main thread. It may block. */
void engine_work(void);

#endif
