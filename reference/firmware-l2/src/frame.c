/* CRC-16, frame parser and PLAN payload (level 2). */
#include "corridor.h"

int crc16_ccitt_false(const uint8_t *buf, size_t len)
{
	(void)buf;
	(void)len;
	return 0;
}

int frame_parse(const uint8_t *buf, size_t len, struct frame *out)
{
	(void)buf;
	(void)len;
	(void)out;
	return -1;
}

int plan_decode(const struct frame *f, struct plan *p)
{
	(void)f;
	(void)p;
	return -1;
}
