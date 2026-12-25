/* CCSDS space packets: the 6-byte primary header, big-endian. */
#include <string.h>

#include "obc_modules.h"

static void put_be16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)(v >> 8);
	p[1] = (uint8_t)v;
}

static uint16_t be16(const uint8_t *p)
{
	return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

size_t ccsds_build(uint8_t *out, uint8_t service, const uint8_t *data, size_t n, uint16_t *seq)
{
	/* version 0, type 0 (telemetry), no secondary header */
	put_be16(&out[0], OBC_APID);
	/* sequence flags 3 (unsegmented), 14-bit count */
	put_be16(&out[2], (uint16_t)(0xC000u | (*seq & 0x3FFFu)));
	/* the data field is the service byte and n bytes; the length field is one less */
	put_be16(&out[4], (uint16_t)n);
	out[6] = service;
	memcpy(&out[7], data, n);
	*seq = (uint16_t)((*seq + 1u) & 0x3FFFu);
	return 7u + n;
}

int ccsds_parse(const uint8_t *p, size_t n, struct ccsds_hdr *h)
{
	if (n < 7u) {
		return -1;
	}
	h->version = p[0] >> 5;
	h->type = (p[0] >> 4) & 1u;
	h->sec_hdr = (p[0] >> 3) & 1u;
	h->apid = be16(&p[0]) & 0x7FFu;
	h->seq_flags = p[2] >> 6;
	h->seq_count = be16(&p[2]) & 0x3FFFu;
	h->length = be16(&p[4]);
	return (size_t)h->length + 7u == n ? 0 : -1;
}
