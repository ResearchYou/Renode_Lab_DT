/* Yours: the pure functions of ps_pure.h. */
#include "ps_pure.h"

/* Missing: every body below returns a placeholder. */

uint32_t ps_region_size(uint32_t len)
{
	return 0;
}

bool ps_region_legal(uintptr_t base, uint32_t size)
{
	return false;
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	return false;
}

enum ps_kind ps_classify(unsigned int reason)
{
	return PS_OTHER;
}

uint32_t ps_after_fault(struct ps_health *h, uint32_t now_ms)
{
	return 0;
}

void ps_release(struct ps_health *h)
{
}
