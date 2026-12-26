#include <string.h>

#include "mbap.h"

static uint16_t be16(const uint8_t *p)
{
	return (uint16_t)((p[0] << 8) | p[1]);
}

int mbap_parse(const uint8_t *buf, size_t n, struct mbap *h)
{
	if (n < 6) {
		return 0;
	}
	h->tid = be16(buf);
	h->proto = be16(buf + 2);
	h->length = be16(buf + 4);
	if (h->length < 2 || h->length > 254) {
		return -1;
	}
	if (n < 6u + h->length) {
		return 0;
	}
	h->unit = buf[6];
	return 6 + h->length;
}

size_t mbap_build(uint8_t *out, const struct mbap *req, const uint8_t *pdu, size_t n)
{
	out[0] = req->tid >> 8;
	out[1] = req->tid & 0xFF;
	out[2] = 0;
	out[3] = 0;
	out[4] = (n + 1) >> 8;
	out[5] = (n + 1) & 0xFF;
	out[6] = req->unit;
	memcpy(out + 7, pdu, n);
	return 7 + n;
}
