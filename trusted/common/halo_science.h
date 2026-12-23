/* HALO science block generator (spec section 3a): two triangle waves plus deterministic noise. */
#ifndef HALO_SCIENCE_H
#define HALO_SCIENCE_H

#include <stdint.h>

#define HALO_BLOCK_SAMPLES 512u

/* Triangle wave from the low 16 bits of p, in -32768..32766. */
int32_t halo_tri(uint32_t p);

/* Fill x with block b; x holds HALO_BLOCK_SAMPLES samples in the int16 range. */
void halo_science_block(uint16_t b, int16_t x[HALO_BLOCK_SAMPLES]);

#endif