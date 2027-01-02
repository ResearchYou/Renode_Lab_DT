/* The pure functions: what a datagram must be, what TCP's byte stream holds, what has been seen
 * and what waits for a client. No sockets here, so the host suite can ask them everything.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "sg.h"

#define CRC_POLY 0xedb88320u /* IEEE 802.3, bit-reversed */
#define DEPTH(q) (sizeof((q)->r) / sizeof((q)->r[0]))

uint32_t sg_crc32_ieee(const uint8_t *data, size_t len)
{
	uint32_t crc = UINT32_MAX;

	for (size_t i = 0; i < len; i++) {
		crc ^= data[i];
		for (int bit = 0; bit < 8; bit++) {
			crc = (crc >> 1) ^ ((crc & 1u) ? CRC_POLY : 0u);
		}
	}
	return ~crc;
}

bool sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out)
{
	/* the length first: nothing else may be read from a short datagram */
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

/* One byte at a time: a frame may arrive in pieces, and one piece may hold two frames. */
int sg_parser_feed(struct sg_parser *p, const uint8_t *data, size_t len, struct sg_frame *out,
		   size_t max_out)
{
	size_t made = 0;

	for (size_t i = 0; i < len; i++) {
		p->buf[p->n++] = data[i];
		if (p->n < 2) {
			continue;
		}
		size_t total = 2u + sg_get_be16(p->buf);

		/* no client frame has no type or is longer than the buffer: start again */
		if (total < 3 || total > sizeof(p->buf)) {
			p->n = 0;
			continue;
		}
		if (p->n < total) {
			continue;
		}
		if (made < max_out) {
			out[made].type = p->buf[2];
			out[made].mask = p->buf[2] == SG_HELLO ? p->buf[3] : 0;
			made++;
		}
		p->n = 0;
	}
	return (int)made;
}

bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number)
{
	uint32_t *word = &f->seen[source - 1][(number / 32) % 128];
	uint32_t bit = 1u << (number % 32);
	bool seen = (*word & bit) != 0;

	*word |= bit;
	return seen;
}

/* A full queue gives up its oldest record: a client that comes back wants the newest. */
bool sg_queue_push(struct sg_queue *q, const struct sg_record *r)
{
	bool full = q->count == DEPTH(q);

	if (full) {
		q->head = (q->head + 1) % DEPTH(q);
		q->count--;
	}
	q->r[(q->head + q->count) % DEPTH(q)] = *r;
	q->count++;
	return full;
}

bool sg_queue_pop(struct sg_queue *q, struct sg_record *r)
{
	if (q->count == 0) {
		return false;
	}
	*r = q->r[q->head];
	q->head = (q->head + 1) % DEPTH(q);
	q->count--;
	return true;
}
