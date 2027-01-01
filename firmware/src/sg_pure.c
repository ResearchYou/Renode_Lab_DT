/* Yours: the pure functions. They do nothing yet. */
#include <zephyr/sys/util.h>

#include "sg.h"

uint32_t sg_crc32_ieee(const uint8_t *data, size_t len)
{
	ARG_UNUSED(data);
	ARG_UNUSED(len);
	return 0;
}

bool sg_check_datagram(const uint8_t *raw, size_t len, struct sg_record *out, int *why)
{
	ARG_UNUSED(raw);
	ARG_UNUSED(len);
	ARG_UNUSED(out);
	ARG_UNUSED(why);
	return false;
}

int sg_parser_feed(struct sg_parser *p, const uint8_t *data, size_t len, struct sg_frame *out,
		   size_t max_out)
{
	ARG_UNUSED(p);
	ARG_UNUSED(data);
	ARG_UNUSED(len);
	ARG_UNUSED(out);
	ARG_UNUSED(max_out);
	return 0;
}

bool sg_filter_seen(struct sg_filter *f, uint8_t source, uint32_t number)
{
	ARG_UNUSED(f);
	ARG_UNUSED(source);
	ARG_UNUSED(number);
	return false;
}

bool sg_queue_push(struct sg_queue *q, const struct sg_record *r, bool *dropped)
{
	ARG_UNUSED(q);
	ARG_UNUSED(r);
	ARG_UNUSED(dropped);
	return false;
}

bool sg_queue_pop(struct sg_queue *q, struct sg_record *r)
{
	ARG_UNUSED(q);
	ARG_UNUSED(r);
	return false;
}
