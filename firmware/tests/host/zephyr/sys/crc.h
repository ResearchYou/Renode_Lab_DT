/* Host suite only: Zephyr's crc32_ieee (the CRC-32 of zlib). */
#include <stddef.h>
#include <stdint.h>

static inline uint32_t crc32_ieee(const uint8_t *data, size_t len)
{
	uint32_t c = 0xFFFFFFFFu;

	while (len--) {
		c ^= *data++;
		for (int i = 0; i < 8; i++) {
			c = (c >> 1) ^ (0xEDB88320u & -(c & 1u));
		}
	}
	return ~c;
}
