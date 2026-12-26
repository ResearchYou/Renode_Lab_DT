/* CRC-32 as in zlib (IEEE 802.3, reflected, polynomial 0xEDB88320). Given file. */
#include "obc_bench.h"

uint32_t crc32(const void *p, size_t n)
{
	const uint8_t *b = p;
	uint32_t crc = 0xFFFFFFFFu;

	while (n-- > 0) {
		crc ^= *b++;
		for (int i = 0; i < 8; i++) {
			crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
		}
	}
	return ~crc;
}
