/* CRC-16/MODBUS used by every Modbus RTU frame (spec section 6). */
#ifndef MB_CRC_H
#define MB_CRC_H

#include <stddef.h>
#include <stdint.h>

/* Poly 0xA001 reflected, init 0xFFFF, no final xor. On the wire the low byte goes first. */
uint16_t mb_crc16(const uint8_t *buf, size_t len);

#endif