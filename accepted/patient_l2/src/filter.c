/* Offsets from exchanges in which some messages waited in a queue.
 *
 * Waiting only ever adds delay, so the smallest of the last delays is the true one. At most two of eight
 * messages wait, so at most two of any five offsets are wrong and the middle one is not.
 */
#include <string.h>

#include "sources.h"

static int64_t median(const int64_t *values, int count)
{
	int64_t sorted[OFFSETS];

	for (int i = 0; i < count; i++) {
		int at = i;

		for (; at > 0 && sorted[at - 1] > values[i]; at--) {
			sorted[at] = sorted[at - 1];
		}
		sorted[at] = values[i];
	}
	return sorted[count / 2];
}

bool filter_offset(struct filter *f, const struct sample *in, int32_t asymmetry_ns, int64_t *offset_ns)
{
	f->delays[f->samples % DELAYS] = (in->ms_ns + in->sm_ns) / 2;
	int delays = f->samples < DELAYS ? f->samples + 1 : DELAYS;
	int offsets = f->samples < OFFSETS ? f->samples + 1 : OFFSETS;
	int64_t delay = f->delays[0];

	for (int i = 1; i < delays; i++) {
		if (f->delays[i] < delay) {
			delay = f->delays[i];
		}
	}
	f->offsets[f->samples % OFFSETS] = in->ms_ns - delay - asymmetry_ns;
	f->samples++;
	*offset_ns = median(f->offsets, offsets);
	return true;
}
