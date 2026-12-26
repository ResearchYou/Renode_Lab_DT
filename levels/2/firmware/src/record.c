/* Keeping state over a power cut is level 2: at level 1 nothing is kept. Given at level 1. */
#include "obc_modules.h"

bool record_load(struct obc_record *r)
{
	ARG_UNUSED(r);
	return false;
}

void record_store(const struct obc_record *r)
{
	ARG_UNUSED(r);
}
