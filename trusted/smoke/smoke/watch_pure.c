/* Smoke firmware, trusted side only: the check value and the boot frame, for the bench's test. */
#include <string.h>
#include <zephyr/sys/crc.h>
#include "watch.h"

uint32_t sw_check(const uint32_t *w, size_t n)
{
	return crc32_ieee((const uint8_t *)w, n * sizeof(uint32_t));
}

void sw_boot_frame(uint8_t f[SW_FRAME_LEN], const uint32_t *rec)
{
	uint8_t c = 0;

	memset(f, 0, SW_FRAME_LEN);
	f[0] = SW_FRAME_SOF;
	f[1] = rec != NULL;
	if (rec != NULL) {
		memcpy(&f[2], rec, SW_REC_WORDS * 4);
	}
	for (int i = 0; i < SW_FRAME_LEN - 1; i++) {
		c ^= f[i];
		for (int b = 0; b < 8; b++) {
			c = (c & 0x80) ? (uint8_t)((c << 1) ^ 0x07) : (uint8_t)(c << 1);
		}
	}
	f[SW_FRAME_LEN - 1] = c;
}
