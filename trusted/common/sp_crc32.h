/* CRC-32/IEEE (reflected, poly 0xEDB88320, init and xorout 0xFFFFFFFF).
 *
 * Pure C11: nothing here allocates, prints or blocks.
 */
#ifndef SP_CRC32_H
#define SP_CRC32_H

#include <stddef.h>
#include <stdint.h>

#define SP_CRC32_POLY 0xEDB88320u
#define SP_CRC32_INIT 0xFFFFFFFFu
#define SP_CRC32_XOROUT 0xFFFFFFFFu

/* Feed one byte into the running reflected CRC (init SP_CRC32_INIT, no final xor yet). */
uint32_t sp_crc32_update(uint32_t crc, uint8_t byte);

/* CRC-32/IEEE of len bytes; check value 0xCBF43926 for "123456789". */
uint32_t sp_crc32(const uint8_t *buf, size_t len);

#endif