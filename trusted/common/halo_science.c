#include "halo_science.h"

/* Arithmetic right shift that is defined for negative values: round towards -infinity. */
static int32_t asr(int32_t v, unsigned s)
{
    return (v >= 0) ? v >> s : ~((~v) >> s);
}

static uint32_t xorshift32(uint32_t state)
{
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

int32_t halo_tri(uint32_t p)
{
    uint32_t q = p & 0xFFFFu;

    return (q < 0x8000u) ? (int32_t)(2u * q) - 0x8000 : 0x17FFE - (int32_t)(2u * q);
}

void halo_science_block(uint16_t b, int16_t x[HALO_BLOCK_SAMPLES])
{
    uint32_t state = 0x9E3779B9u ^ ((uint32_t)b * 0x85EBCA6Bu);
    uint32_t step1 = (uint32_t)(40u + 4u * (b % 7u));
    uint32_t step2 = (uint32_t)(90u + 4u * (b % 5u));

    if (state == 0u) {
        state = 1u;
    }
    for (uint32_t j = 0; j < HALO_BLOCK_SAMPLES; j++) {
        int32_t noise;

        state = xorshift32(state);
        noise = (int32_t)(state >> 27) - 16;
        x[j] = (int16_t)(asr(halo_tri((uint32_t)b * 1237u + j * step1), 3) +
                         asr(halo_tri((uint32_t)b * 4111u + j * step2), 4) + noise);
    }
}