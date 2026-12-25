/* The claim that goes out with every phasor: is this clock within 1 us? */
#include "gridsync.h"

enum gc_quality quality_update(struct quality *q, int64_t offset_ns)
{
	/* TODO (honest status): when may you say GC_LOCKED, and when must you take it back? */
	(void)q;
	(void)offset_ns;
	return GC_UNSYNC;
}
