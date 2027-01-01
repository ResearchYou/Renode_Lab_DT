/* Right design (b): CRC by a 256-entry table made on first use, filter "highest number",
 * queue of 64 that moves its records down.
 */
#define SG_PURE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "sg.h"

struct sg_parser {
	uint8_t buf[SG_RECORD_LEN * 2];
	size_t n;
};

struct sg_filter {
	uint32_t highest[4];
};

struct sg_queue {
	struct sg_record r[64];
	unsigned int count;
};

static uint32_t crc_table[256];
static bool crc_ready;

static void crc_make(void)
{
	for (uint32_t i = 0; i < 256; i++) {
		uint32_t c = i;

		for (int b = 0; b < 8; b++) {
			c = (c & 1u) ? (c >> 1) ^ 0xedb88320u : c >> 1;
		}
		crc_table[i] = c;
	}
	crc_ready = true;
}

uint32_t sg_crc32_ieee(const uint8_t *data, size_t len)
{
	uint32_t crc = 0xffffffffu;

	if (!crc_ready) {
		crc_make();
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

	while (len > 0) {
		if (p->n < sizeof(p->buf)) {
			p->buf[p->n++] = *data;
		} else {
			p->n = 0;
		}
		data++;
		len--;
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
		if ((size_t)made < max_out) {
			uint8_t type = p->buf[2];

			out[made].type = type;
			out[made].mask = (type == SG_HELLO && body == 2) ? p->buf[3] : 0;
			made++;
		}
		p->n = 0;
	}
	return made;
}

bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number)
{
	if (source < 1 || source > 4) {
		return false;
	}
	bool before = number <= f->highest[source - 1];

	if (number > f->highest[source - 1]) {
		f->highest[source - 1] = number;
	}
	return before;
}

bool sg_queue_push(struct sg_queue *q, const struct sg_record *r)
{
	bool dropped = false;

	if (q->count == 64) {
		memmove(&q->r[0], &q->r[1], 63 * sizeof(q->r[0]));
		q->count = 63;
		dropped = true;
	}
	q->r[q->count++] = *r;
	return dropped;
}

bool sg_queue_pop(struct sg_queue *q, struct sg_record *r)
{
	if (q->count == 0) {
		return false;
	}
	*r = q->r[0];
	memmove(&q->r[0], &q->r[1], (q->count - 1) * sizeof(q->r[0]));
	q->count--;
	return true;
}
