/* Right design (c): nibble CRC table, ring of the last 16 numbers a source,
 * linked queue of 32 over an index array.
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
	uint32_t last[4][16];
	uint8_t pos[4];
};

struct sg_queue {
	struct sg_record r[32];
	uint8_t next[32]; /* node index + 1, 0 = end */
	uint8_t used[32];
	uint8_t head; /* node index + 1, 0 = none */
	uint8_t tail;
	uint8_t count;
};

uint32_t sg_crc32_ieee(const uint8_t *data, size_t len)
{
	static const uint32_t nib[16] = {
		0x00000000u, 0x1db71064u, 0x3b6e20c8u, 0x26d930acu,
		0x76dc4190u, 0x6b6b51f4u, 0x4db26158u, 0x5005713cu,
		0xedb88320u, 0xf00f9344u, 0xd6d6a3e8u, 0xcb61b38cu,
		0x9b64c2b0u, 0x86d3d2d4u, 0xa00ae278u, 0xbdbdf21cu,
	};
	uint32_t crc = 0xffffffffu;

	for (size_t i = 0; i < len; i++) {
		crc ^= data[i];
		crc = (crc >> 4) ^ nib[crc & 0x0fu];
		crc = (crc >> 4) ^ nib[crc & 0x0fu];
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
		if (p->n >= sizeof(p->buf)) {
			p->n = 0;
		}
		p->buf[p->n++] = data[i];
		while (p->n >= 2) {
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
			memmove(p->buf, p->buf + body + 2, p->n - (body + 2));
			p->n -= body + 2;
		}
	}
	return made;
}

bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number)
{
	if (source < 1 || source > 4) {
		return false;
	}
	unsigned int s = source - 1;
	bool before = false;

	for (int i = 0; i < 16; i++) {
		if (f->last[s][i] == number) {
			before = true;
			break;
		}
	}
	f->last[s][f->pos[s]] = number;
	f->pos[s] = (uint8_t)((f->pos[s] + 1) % 16);
	return before;
}

bool sg_queue_push(struct sg_queue *q, const struct sg_record *r)
{
	bool dropped = false;

	if (q->count == 32) {
		uint8_t old = q->head;

		q->head = q->next[old - 1];
		q->used[old - 1] = 0;
		q->count--;
		if (q->head == 0) {
			q->tail = 0;
		}
		dropped = true;
	}
	unsigned int idx = 0;

	while (idx < 32 && q->used[idx]) {
		idx++;
	}
	if (idx == 32) {
		return dropped;
	}
	q->used[idx] = 1;
	q->next[idx] = 0;
	q->r[idx] = *r;
	if (q->tail == 0) {
		q->head = (uint8_t)(idx + 1);
	} else {
		q->next[q->tail - 1] = (uint8_t)(idx + 1);
	}
	q->tail = (uint8_t)(idx + 1);
	q->count++;
	return dropped;
}

bool sg_queue_pop(struct sg_queue *q, struct sg_record *r)
{
	if (q->count == 0) {
		return false;
	}
	uint8_t old = q->head;

	*r = q->r[old - 1];
	q->used[old - 1] = 0;
	q->head = q->next[old - 1];
	if (q->head == 0) {
		q->tail = 0;
	}
	q->count--;
	return true;
}
