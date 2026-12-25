/* The state that must outlive a power cut, in two copies: each has a generation and a CRC. Both
 * copies are written with the same state before the packet that shows it leaves (main.c), so that
 * a damaged copy, or a write that was interrupted, leaves a good one. */
#include <stddef.h>

#include "obc_modules.h"

static uint32_t generation; /* of the newest record */

static uint32_t checksum(const struct obc_record *r)
{
	return crc32(r, offsetof(struct obc_record, crc));
}

static bool read_copy(enum mram_copy c, struct obc_record *r)
{
	mram_read(c, r);
	return r->crc == checksum(r);
}

bool record_load(struct obc_record *r)
{
	struct obc_record a, b;
	bool a_ok = read_copy(MRAM_COPY_A, &a);
	bool b_ok = read_copy(MRAM_COPY_B, &b);

	if (!a_ok && !b_ok) {
		return false; /* the first boot */
	}
	/* an interrupted write leaves A newer than B, or A damaged */
	*r = (a_ok && (!b_ok || a.generation >= b.generation)) ? a : b;
	generation = r->generation;
	return true;
}

void record_store(const struct obc_record *r)
{
	struct obc_record out = *r;

	out.generation = ++generation;
	out.reserved = 0;
	out.crc = checksum(&out);
	mram_write(MRAM_COPY_A, &out);
	mram_write(MRAM_COPY_B, &out);
}
