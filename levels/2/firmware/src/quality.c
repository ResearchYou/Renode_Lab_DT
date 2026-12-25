/* The claim that goes out with every phasor: is this clock within 1 us? */
#include "sources.h"

#define GOOD_NS 400
#define BAD_NS 800
#define GOOD_IN_A_ROW 8

enum gc_quality quality_update(struct quality *q, int64_t offset_ns)
{
	int64_t size = offset_ns < 0 ? -offset_ns : offset_ns;

	q->good = size < GOOD_NS ? q->good + 1 : 0;
	if (q->good >= GOOD_IN_A_ROW) {
		q->locked = true;
	} else if (size > BAD_NS) {
		q->locked = false;
	}
	return q->locked ? GC_LOCKED : GC_UNSYNC;
}

enum gc_quality quality_lost(struct quality *q)
{
	/* TODO (honest status): the master is gone. */
	(void)q;
	return GC_UNSYNC;
}
