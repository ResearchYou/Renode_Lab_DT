/* HALO Rice coder (spec section 3a): the encoder and the decoder the validator checks with.
 *
 * Samples are differenced from the previous one (0 before the first), zigzagged and coded in
 * groups of 64 with a 4-bit parameter k each. A quotient of 24 or more escapes into 17 raw bits.
 */
#ifndef HALO_RICE_H
#define HALO_RICE_H

#include <stddef.h>
#include <stdint.h>

#define HALO_GROUP 64u
#define HALO_MAX_SAMPLES 2048u
#define HALO_K_MAX 15u
#define HALO_ESCAPE_Q 24u
#define HALO_ESCAPE_BITS 17u
#define HALO_ESCAPE_COST 41u
#define HALO_K_BITS 4u

/* Decoder errors, all negative. The decode buffer takes the packed bytes. */
#define HALO_RICE_ERR_LEN (-1)     /* nbytes is not ceil(nbits / 8) */
#define HALO_RICE_ERR_SHORT (-2)   /* the bits run out before n samples */
#define HALO_RICE_ERR_LEFT (-3)    /* bits left over after n samples */
#define HALO_RICE_ERR_PAD (-4)     /* the padding bits of the last byte are not zero */
#define HALO_RICE_ERR_RANGE (-5)   /* a decoded sample leaves the int16 range */
#define HALO_RICE_ERR_ARG (-6)     /* n is not a multiple of 64 within 1..2048, or nbits is bogus */

/* Encodes n samples (n a multiple of 64, at most 2048) into out; returns bytes written, 0 if cap
 * is too small. *nbits receives the bit count before padding (padded bits are zero). */
size_t halo_rice_encode(const int16_t *x, size_t n, uint8_t *out, size_t cap, uint32_t *nbits);

/* Decodes nbits bits of in (exactly ceil(nbits/8) bytes, padding bits zero) into n samples.
 * Returns 0 or a HALO_RICE_ERR_*. */
int halo_rice_decode(const uint8_t *in, size_t nbytes, uint32_t nbits, size_t n, int16_t *x);

/* The same for a block that must have exactly `want` samples, the length of x. n comes from the
 * participant's frame header; any other n is HALO_RICE_ERR_ARG and nothing is written to x. */
int halo_rice_decode_block(const uint8_t *in, size_t nbytes, uint32_t nbits, size_t n, int16_t *x,
                           size_t want);

#endif
