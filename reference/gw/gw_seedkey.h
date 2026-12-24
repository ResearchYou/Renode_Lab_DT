/* VanGate security access key function (SPEC section 4 item 5).
 * The image build will generate the per-variant constant below; the algorithm is the
 * documented function in problem.md. */
#ifndef GW_SEEDKEY_H
#define GW_SEEDKEY_H

#include <stdint.h>

#ifndef GW_KEY_CONST
#define GW_KEY_CONST 0x5A3C96E1u
#endif

static inline uint32_t gw_seedkey_compute(uint32_t seed)
{
    uint32_t x = (seed * 0x6B43A9B5u) ^ 0x9E3779B9u;
    x ^= x >> 15;
    return (x + GW_KEY_CONST) & 0xFFFFFFFFu;
}

#endif