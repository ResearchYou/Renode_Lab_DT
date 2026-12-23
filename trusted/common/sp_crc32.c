#include "sp_crc32.h"

uint32_t sp_crc32_update(uint32_t crc, uint8_t byte)
{
    crc ^= (uint32_t)byte;
    for (int bit = 0; bit < 8; bit++) {
        uint32_t mask = (uint32_t)0u - (crc & 1u);

        crc = (crc >> 1) ^ (SP_CRC32_POLY & mask);
    }
    return crc;
}

uint32_t sp_crc32(const uint8_t *buf, size_t len)
{
    uint32_t crc = SP_CRC32_INIT;

    for (size_t i = 0; i < len; i++) {
        crc = sp_crc32_update(crc, buf[i]);
    }
    return crc ^ SP_CRC32_XOROUT;
}