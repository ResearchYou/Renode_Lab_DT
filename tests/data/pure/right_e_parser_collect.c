/* Right design (e): a parser that collects bytes and then cuts frames off. */
#define SG_PURE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "sg.h"

struct sg_parser {
	uint8_t buf[128];
	size_t n;
};

struct sg_filter {
	uint32_t seen[4][128];
};

struct sg_queue {
	struct sg_record r[16];
	unsigned int head;
	unsigned int count;
};

static uint32_t crc_table[256];
static bool crc_ready;

uint32_t sg_crc32_ieee(const uint8_t *data, size_t len)
{
	uint32_t crc = 0xffffffffu;

	if (!crc_ready) {
		for (uint32_t i = 0; i < 256; i++) {
			uint32_t c = i;

			for (int b = 0; b < 8; b++) {
				c = (c & 1u) ? (c >> 1) ^ 0xedb88320u : c >> 1;
			}
			crc_table[i] = c;
		}
		crc_ready = true;
	}
	for (size_t i = 0; i < len; i++) {
		crc = (crc >> 8) ^ crc_table[(crc ^ data[i]) & 0xffu];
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

	while (len > 0 && p->n < sizeof(p->buf)) {
		p->buf[p->n++] = *data++;
		len--;
	}
	for (;;) {
		if (p->n < 2) {
			break;
		}
		size_t body = sg_get_be16(p->buf);

		if (body < 1 || body + 2 > sizeof(p->buf)) {
			p->n = 0;
			break;
		}
		if (p->n < body + 2) {
			break;
		}
		if ((size_t)made < max_out) {
			uint8_t type = p->buf[2];

			out[made].type = type;
			out[made].mask = (type == SG_HELLO && body == 2) ? p->buf[3] : 0;
			made++;
		}
		p->n -= body + 2;
		if (p->n > 0) {
			memmove(p->buf, p->buf + body + 2, p->n);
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
