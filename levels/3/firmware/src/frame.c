/* CRC-16, frame parser and PLAN payload. The first two are a level 2 solution; plan_decode
 * builds and decodes nothing yet (statement, section 3). */
#include <string.h>

#include "corridor.h"

int crc16_ccitt_false(const uint8_t *buf, size_t len)
{
	uint16_t crc = 0xFFFF;

	for (size_t i = 0; i < len; i++) {
		crc ^= (uint16_t)(buf[i] << 8);
		for (int k = 0; k < 8; k++) {
			crc = (uint16_t)((crc << 1) ^ ((crc & 0x8000) ? 0x1021 : 0));
		}
	}
	return crc;
}

static uint32_t be16(const uint8_t *b)
{
	return (uint32_t)b[0] << 8 | b[1];
}

int frame_parse(const uint8_t *buf, size_t len, struct frame *out)
{
	if (len < 5 || len > FRAME_MAX_LEN || buf[2] > FRAME_MAX_PAYLOAD || len != 5u + buf[2]) {
		return -1;
	}
	if ((uint32_t)crc16_ccitt_false(buf, len - 2) != be16(buf + len - 2)) {
		return -1;
	}
	out->addr = buf[0];
	out->type = buf[1];
	out->len = buf[2];
	memcpy(out->payload, buf + 3, buf[2]);
	return 0;
}

int plan_decode(const struct frame *f, struct plan *p)
{
	(void)f;
	(void)p;
	return -1;
}
