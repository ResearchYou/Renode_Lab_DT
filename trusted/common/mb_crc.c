#include "mb_crc.h"

#define MB_CRC_POLY 0xA001u

uint16_t mb_crc16(const uint8_t *buf, size_t len)
{
    uint16_t crc = 0xFFFFu;

    for (size_t i = 0; i < len; i++) {
        crc ^= buf[i];
        for (int bit = 0; bit < 8; bit++) {
            if (crc & 1u) {
                crc = (uint16_t)((crc >> 1) ^ MB_CRC_POLY);
            } else {
                crc >>= 1;
            }
        }
    }
    return crc;
}