#include "halo_params.h"

#include "halo_frame.h"

void halo_params_init(uint32_t table[64])
{
    /* The table is all zero at boot (SCENARIO.md section 3). */
    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        table[i] = 0u;
    }
}

void halo_cal_init(uint32_t cal[64])
{
    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        cal[i] = 0u;
    }
}

int halo_params_set(uint32_t table[64], uint32_t arg)
{
    uint32_t index = arg >> 24;

    if (index >= HALO_PARAMS_COUNT) {
        return HALO_PARAMS_SET_BAD_ARG;
    }
    table[index] = arg & 0xFFFFFFu;
    return 0;
}

/* round_half_away(5474.889 * (216.65 / (216.65 + 0.25 i))^34.1632) for i = 0..63
 * (the formula in halo.h); these integers are the same on the BC and in halo_ref.py. */
static const uint32_t cal_base[HALO_PARAMS_COUNT] = {
    5475, 5263, 5060, 4865, 4678, 4498, 4325, 4159,
    4000, 3847, 3700, 3558, 3422, 3292, 3167, 3046,
    2930, 2819, 2712, 2610, 2511, 2416, 2325, 2237,
    2153, 2072, 1994, 1919, 1847, 1778, 1712, 1648,
    1586, 1527, 1470, 1416, 1363, 1312, 1264, 1217,
    1172, 1129, 1087, 1047, 1008, 971, 935, 901,
    868, 836, 806, 776, 748, 721, 694, 669,
    645, 621, 599, 577, 556, 536, 517, 498,
};

void halo_cal_table(int32_t correction, uint32_t cal[64])
{
    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        cal[i] = (uint32_t)(int32_t)((int32_t)cal_base[i] + correction);
    }
}

uint16_t halo_params_crc(const uint32_t table[64], const uint32_t cal[64])
{
    uint16_t crc = HALO_CRC_INIT;

    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        for (unsigned shift = 0; shift < 32u; shift += 8u) {
            crc = halo_crc16_update(crc, (uint8_t)(table[i] >> shift));
        }
    }
    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        for (unsigned shift = 0; shift < 32u; shift += 8u) {
            crc = halo_crc16_update(crc, (uint8_t)(cal[i] >> shift));
        }
    }
    return crc;
}