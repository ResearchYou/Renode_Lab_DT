/* Yours: the state of the parser, the repeat filter and one client's queue.
 * ALL ZERO BYTES IS THE EMPTY STATE of each; there is no init function.
 */
#ifndef SG_PURE_H
#define SG_PURE_H

struct sg_parser {
	uint8_t buf[SG_RECORD_LEN * 2];
	size_t n;
};

struct sg_filter {
	uint32_t seen[4][128]; /* one bit per record number, per source */
};

struct sg_queue {
	struct sg_record r[16];
	unsigned int head;
	unsigned int count;
};

#endif
