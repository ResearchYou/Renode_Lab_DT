/* Yours: the pure functions. They do nothing yet. Missing:
 * the CRC-32 of a datagram and the checks that make one a good record;
 * the parser that finds a client's frames in TCP's byte stream;
 * the repeat filter, and the bounded queue that gives up its oldest record.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "sg.h"

uint32_t sg_crc32_ieee(const uint8_t *data, size_t len)
{
	(void)data;
	(void)len;
	return 0;
}

bool sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out)
{
	(void)raw;
	(void)len;
	(void)out;
	return false;
}

int sg_parser_feed(struct sg_parser *p, const uint8_t *data, size_t len, struct sg_frame *out,
		   size_t max_out)
{
	(void)p;
	(void)data;
	(void)len;
	(void)out;
	(void)max_out;
	return 0;
}

bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number)
{
	(void)f;
	(void)source;
	(void)number;
	return false;
}

bool sg_queue_push(struct sg_queue *q, const struct sg_record *r)
{
	(void)q;
	(void)r;
	return false;
}

bool sg_queue_pop(struct sg_queue *q, struct sg_record *r)
{
	(void)q;
	(void)r;
	return false;
}
