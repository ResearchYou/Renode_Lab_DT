/* The audio codec of the cabinet, as problem.md section 2 describes it. Given: the grader uses its own copy. */
#ifndef GARA_CODEC_H
#define GARA_CODEC_H

#include <stdint.h>

#define CODEC_BUFFER 256 /* samples in rx and in tx: two halves of 128 */
#define CODEC_IRQ    62  /* the codec's interrupt line */

/* Bits of codec_status() */
#define CODEC_HALF0 1u /* samples 0 to 127 of rx are new */
#define CODEC_HALF1 2u /* samples 128 to 255 of rx are new */
#define CODEC_LOST  4u /* the codec lost its clock: it stands still and will start again with half 0 */

/* Where the two buffers are: 256 samples each, 4-byte aligned, in SRAM (any static array is). */
void codec_buffers(const int16_t *rx, int16_t *tx);

/* Start the transfers, with the first sample of both buffers. */
void codec_run(void);

/* What happened since the last call. Reading clears the bits and ends the interrupt request. */
uint32_t codec_status(void);

/* The gain of the half that was filled last: 4096 is 1.0. */
uint16_t codec_gain(void);

/* This half of tx (0 or 1) is final: from here on it must not change until it has been played. */
void codec_done(unsigned int half);

#endif
