#include "halo_params.h"

#include "halo_frame.h"

void halo_params_init(uint32_t table[64])
{
    /* The table is all zero at boot (SCENARIO.md section 3). */
    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        table[i] = 0u;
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

uint16_t halo_params_crc(const uint32_t table[64])
{
    uint16_t crc = HALO_CRC_INIT;

    for (uint32_t i = 0; i < HALO_PARAMS_COUNT; i++) {
        for (unsigned shift = 0; shift < 32u; shift += 8u) {
            crc = halo_crc16_update(crc, (uint8_t)(table[i] >> shift));
        }
    }
    return crc;
}