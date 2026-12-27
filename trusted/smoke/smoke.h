/* Shared by the probes: the peer's MARK register (marks mode only). */
#include <zephyr/sys/sys_io.h>

static inline void mark(uint32_t v)
{
	sys_write32(v, 0x50000010u);
}

static inline uint8_t crc8(const uint8_t *p, size_t n)
{
	uint8_t c = 0;

	for (size_t i = 0; i < n; i++) {
		c ^= p[i];
		for (int b = 0; b < 8; b++) {
			c = (c & 0x80) ? (uint8_t)((c << 1) ^ 0x07) : (uint8_t)(c << 1);
		}
	}
	return c;
}
