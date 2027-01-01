/* Yours: the state of the repeat filter and of one client's queue. */
#ifndef SG_PURE_H
#define SG_PURE_H

struct sg_filter {
	uint32_t seen[4][128]; /* one bit per record number, per source */
};

struct sg_queue {
	struct sg_record r[SG_QUEUE_DEPTH];
	unsigned int head;
	unsigned int count;
};

#endif
