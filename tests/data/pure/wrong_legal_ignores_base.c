/* WRONG: right_ring.c with a legality that ignores the base (the layout keeps a right one). */
#include "ps_pure.h"

static bool right_legal(uintptr_t base, uint32_t size)
{
	return size >= 32 && (size & (size - 1)) == 0 && base % size == 0;
}

uint32_t ps_region_size(uint32_t len)
{
	return len <= 32u ? 32u : 1u << (32 - __builtin_clz(len - 1u));
}

bool ps_region_legal(uintptr_t base, uint32_t size)
{
	return size >= 32u && (size & (size - 1u)) == 0u && ((void)base, true);
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	for (int i = 0; i < n; i++) {
		if (!right_legal(grant[i].base, grant[i].size)) {
			return false;
		}
		for (int k = 0; k < m; k++) {
			if (grant[i].base < keep[k].base + keep[k].size &&
			    keep[k].base < grant[i].base + grant[i].size) {
				return false;
			}
		}
	}
	return true;
}

enum ps_kind ps_classify(unsigned int reason)
{
	if (reason - 16u < 6u) {
		return PS_MEMORY;
	}
	return reason == 3u ? PS_OBJECT : reason == 2u ? PS_STACK : PS_OTHER;
}

uint32_t ps_after_fault(struct ps_health *h, uint32_t now_ms)
{
#if PS_LEVEL == 2
	/* n: faults since the release, kept below 6 so that n % 3 stays the next slot */
	h->at_ms[h->n % PS_QUAR_N] = now_ms;
	h->n++;
	if (h->n == 2 * PS_QUAR_N) {
		h->n = PS_QUAR_N;
	}
	if (h->n >= PS_QUAR_N && now_ms - h->at_ms[h->n % PS_QUAR_N] <= PS_QUAR_WINDOW_MS) {
		return PS_QUARANTINE;
	}
	return 80u;
#else
	(void)h;
	(void)now_ms;
	return 10u;
#endif
}

void ps_release(struct ps_health *h)
{
	h->n = 0;
}
