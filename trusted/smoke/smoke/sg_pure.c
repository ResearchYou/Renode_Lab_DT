/* Build smoke (not the course reference): the pure functions. */
#include <string.h>

#include "sg.h"

uint32_t sg_crc32_ieee(const uint8_t *data, size_t len)
{
	uint32_t crc = 0xffffffffu;

	for (size_t i = 0; i < len; i++) {
		crc ^= data[i];
		for (int b = 0; b < 8; b++) {
			crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
		}
	}
	return ~crc;
}

bool sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out)
{
	if (len != SG_RECORD_LEN || sg_get_be16(raw) != SG_MAGIC || raw[2] != SG_VERSION ||
	    raw[3] < 1 || raw[3] > 4 ||
	    sg_get_be32(raw + SG_DATA_LEN) != sg_crc32_ieee(raw, SG_DATA_LEN)) {
		return false;
	}
	out->source = raw[3];
	out->number = sg_get_be32(raw + 4);
	memcpy(out->raw, raw, SG_RECORD_LEN);
	return true;
}

int sg_parser_feed(struct sg_parser *p, const uint8_t *data, size_t len, struct sg_frame *out,
		   size_t max_out)
{
	size_t n_out = 0;

	for (size_t i = 0; i < len; i++) {
		if (p->n < sizeof(p->buf)) {
			p->buf[p->n++] = data[i];
		}
		if (p->n < 2) {
			continue;
		}
		size_t body = sg_get_be16(p->buf);

		if (body < 1 || body + 2 > sizeof(p->buf)) {
			p->n = 0;
			continue;
		}
		if (p->n < body + 2) {
			continue;
		}
		if (n_out < max_out) {
			uint8_t type = p->buf[2];

			out[n_out].type = type;
			out[n_out].mask = (type == SG_HELLO && body == 2) ? p->buf[3] : 0;
			n_out++;
		}
		p->n = 0;
	}
	return (int)n_out;
}

/* true when a (source, number) was seen before */
bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number)
{
	uint32_t *word = &f->seen[(source - 1) & 3][(number / 32) % 128];
	uint32_t bit = 1u << (number % 32);
	bool before = (*word & bit) != 0;

	*word |= bit;
	return before;
}

bool sg_queue_push(struct sg_queue *q, const struct sg_record *r)
{
	bool dropped = q->count == 16;

	if (dropped) {
		q->head = (q->head + 1) % 16;
		q->count--;
	}
	q->r[(q->head + q->count) % 16] = *r;
	q->count++;
	return dropped;
}

bool sg_queue_pop(struct sg_queue *q, struct sg_record *r)
{
	if (q->count == 0) {
		return false;
	}
	*r = q->r[q->head];
	q->head = (q->head + 1) % 16;
	q->count--;
	return true;
}
