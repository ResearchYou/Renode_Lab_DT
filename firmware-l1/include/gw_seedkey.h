/* VanGate security access key function (SPEC section 4 item 5).
 * The key constant comes from the generated per-image header gw_seedkey_const.h, which the
 * trusted harness copies into include/ before the build; the fallback is only for host
 * builds outside the scenario image. */
#ifndef GW_SEEDKEY_H
#define GW_SEEDKEY_H

#include <stdint.h>

#ifndef GW_KEY_CONST
#if defined(__has_include)
#if __has_include("gw_seedkey_const.h")
#include "gw_seedkey_const.h"
#endif
#endif
#endif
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
