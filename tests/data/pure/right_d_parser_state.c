/* Right design (d): a parser as a state machine byte by byte without a buffer. */
#define SG_PURE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "sg.h"

struct sg_parser {
	uint8_t state;
	uint8_t hi;
	uint8_t body;
	uint8_t type;
	uint8_t mask;
	uint8_t have;
};

struct sg_filter {
	uint32_t seen[4][128];
};

struct sg_queue {
	struct sg_record r[16];
	unsigned int head;
	unsigned int count;
};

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
	if (raw == NULL || len != SG_RECORD_LEN || sg_get_be16(raw) != SG_MAGIC ||
	    raw[2] != SG_VERSION || raw[3] < 1 || raw[3] > 4 ||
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
	int made = 0;

	for (size_t i = 0; i < len; i++) {
		uint8_t c = data[i];

		switch (p->state) {
		case 0:
			p->hi = c;
			p->state = 1;
			break;
		case 1:
			p->body = c;
			if (p->hi == 0 && p->body >= 1) {
				p->state = 2;
			} else {
				p->state = 0;
			}
			break;
		case 2:
			p->type = c;
			p->have = 0;
			p->mask = 0;
			if (p->body == 1) {
				if ((size_t)made < max_out) {
					out[made].type = p->type;
					out[made].mask = 0;
					made++;
				}
				p->state = 0;
			} else {
				p->state = 3;
			}
			break;
		default:
			p->have++;
			if (p->have == 1 && p->type == SG_HELLO) {
				p->mask = c;
			}
			if (p->have >= p->body - 1) {
				if ((size_t)made < max_out) {
					out[made].type = p->type;
					out[made].mask = p->type == SG_HELLO ? p->mask : 0;
					made++;
				}
				p->state = 0;
			}
			break;
		}
	}
	return made;
}

bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number)
{
	if (source < 1 || source > 4) {
		return false;
	}
	uint32_t *word = &f->seen[source - 1][(number / 32) % 128];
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
