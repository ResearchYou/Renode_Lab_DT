/* The rules trusted nodes and the Python model share: the data of a device and the two CRCs.
 * trusted/model/cg_plan.py has the same three functions; tests/test_native.py compares them.
 */
#ifndef CG_DATA_H
#define CG_DATA_H

#include <stddef.h>
#include <stdint.h>

/* What a device reports for one address in its txn-th transaction. */
static inline uint16_t cg_data_word(uint32_t seed, uint32_t unit, uint32_t addr, uint32_t txn)
{
	const uint32_t in[4] = {seed, unit, addr, txn};
	uint32_t h = 0x811C9DC5u;

	for (int i = 0; i < 4; i++) {
		h = (h ^ in[i]) * 0x01000193u;
	}
	h ^= h >> 16;
	h *= 0x2C1B3C6Du;
	h ^= h >> 12;
	h *= 0x297A2D39u;
	h ^= h >> 15;
	return (uint16_t)h;
}

/* Modbus RTU: 0xA001 reflected, start 0xFFFF, sent low byte first. */
static inline uint16_t cg_crc16(const uint8_t *p, size_t n)
{
	uint16_t crc = 0xFFFF;

	for (size_t i = 0; i < n; i++) {
		crc ^= p[i];
		for (int k = 0; k < 8; k++) {
			crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : crc >> 1;
		}
	}
	return crc;
}

/* The CRC-32 of zlib. */
static inline uint32_t cg_crc32(const uint8_t *p, size_t n)
{
	uint32_t crc = 0xFFFFFFFFu;

	for (size_t i = 0; i < n; i++) {
		crc ^= p[i];
		for (int k = 0; k < 8; k++) {
			crc = (crc & 1) ? (crc >> 1) ^ 0xEDB88320u : crc >> 1;
		}
	}
	return ~crc;
}

#endif
