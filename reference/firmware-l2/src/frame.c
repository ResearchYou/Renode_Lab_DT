/* CRC-16, frame parser and PLAN payload (level 2). */
/* col: bus */
#include <string.h>

#include "corridor.h"

/* col: plan */
#define YELLOW_AND_ALL_RED_MS 800u /* two yellows and two all-reds of a cycle */

/* col: bus */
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

/* col: bus */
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

/* col: plan */
int plan_decode(const struct frame *f, struct plan *p)
{
	uint32_t cycle, main_ms;

	if (f->type != FRAME_TYPE_PLAN || f->len != 12) {
		return -1;
	}
	cycle = be16(f->payload);
	main_ms = be16(f->payload + 2);
	if (cycle < 100 || main_ms >= cycle) {
		return -1;
	}
	p->cycle_ms = cycle;
	p->main_ms = main_ms;
	p->cross_ms = cycle > main_ms + YELLOW_AND_ALL_RED_MS
			      ? cycle - main_ms - YELLOW_AND_ALL_RED_MS : 0;
	for (int i = 0; i < 4; i++) {
		p->offset_ms[i] = be16(f->payload + 4 + 2 * i);
	}
	return 0;
}
