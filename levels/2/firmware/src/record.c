/* Power-cut record (include/obc_modules.h), level 2.
 *
 * record_store(r): save the state r (counter, seq, mode) to MRAM copy A and copy B with
 * mram_write before the telemetry packet that shows it is sent. Each copy is a struct obc_record:
 * generation counts up from 1 on every store, reserved is 0 and crc is the CRC-32 (the given
 * crc32) of the 12 bytes before crc. Both copies hold the same new state and generation when the
 * function returns.
 *
 * record_load(r): read copies A and B with mram_read; return false on the first boot when neither
 * copy has a valid CRC. Otherwise copy the valid copy with the higher generation into r (copy A
 * when both are valid and equal) and return true. */
#include "obc_modules.h"

bool record_load(
	struct obc_record *r)
{
	ARG_UNUSED(r);
	return false;
}

void record_store(
	const struct obc_record *r)
{
	ARG_UNUSED(r);
}
