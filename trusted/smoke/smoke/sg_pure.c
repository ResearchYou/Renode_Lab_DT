/* Build smoke (not the course reference): the pure functions. */
#include <string.h>

#include <zephyr/sys/byteorder.h>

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

bool sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out, int *why)
{
	int bad = 0;

	if (len != SG_RECORD_LEN) {
		bad = 1;
	} else if (sys_get_be16(raw) != SG_MAGIC) {
		bad = 2;
	} else if (raw[2] != SG_VERSION) {
		bad = 3;
	} else if (raw[3] < 1 || raw[3] > 4) {
		bad = 4;
	} else if (sys_get_be32(raw + SG_DATA_LEN) != sg_crc32_ieee(raw, SG_DATA_LEN)) {
		bad = 5;
	}
	if (why != NULL) {
		*why = bad;
	}
	if (bad != 0) {
		return false;
	}
	out->source = raw[3];
	out->number = sys_get_be32(raw + 4);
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
		size_t body = sys_get_be16(p->buf);

		if (body < 1 || body + 2 > sizeof(p->buf)) {
			p->n = 0;
			continue;
		}
		if (p->n < body + 2) {
			continue;
		}
		if (n_out < max_out && body - 1 <= sizeof(out->body)) {
			out[n_out].type = p->buf[2];
			out[n_out].body_len = (uint16_t)(body - 1);
			memcpy(out[n_out].body, p->buf + 3, body - 1);
			n_out++;
		}
		p->n = 0;
	}
	return (int)n_out;
}

/* true the first time a (source, number) is offered */
bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number)
{
	uint32_t *word = &f->seen[(source - 1) & 3][(number / 32) % 128];
	uint32_t bit = 1u << (number % 32);
	bool first = (*word & bit) == 0;

	*word |= bit;
	return first;
}

bool sg_queue_push(struct sg_queue *q, const struct sg_record *r, bool *dropped)
{
	*dropped = q->count == SG_QUEUE_DEPTH;
	if (*dropped) {
		q->head = (q->head + 1) % SG_QUEUE_DEPTH;
		q->count--;
	}
	q->r[(q->head + q->count) % SG_QUEUE_DEPTH] = *r;
	q->count++;
	return true;
}

bool sg_queue_pop(struct sg_queue *q, struct sg_record *r)
{
	if (q->count == 0) {
		return false;
	}
	*r = q->r[q->head];
	q->head = (q->head + 1) % SG_QUEUE_DEPTH;
	q->count--;
	return true;
}
