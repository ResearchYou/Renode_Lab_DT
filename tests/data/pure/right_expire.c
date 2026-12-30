/* Accepted design: faults older than the window are thrown away; three left means quarantine.
 * Overlap is tested by distances, so no address is ever added to.
 */
#include "ps_pure.h"

uint32_t ps_region_size(uint32_t len)
{
	for (int bit = 5; bit < 31; bit++) {
		if (len <= (UINT32_C(1) << bit)) {
			return UINT32_C(1) << bit;
		}
	}
	return UINT32_C(1) << 31;
}

bool ps_region_legal(uintptr_t base, uint32_t size)
{
	uint32_t p;

	for (p = 32; p != 0; p <<= 1) {
		if (p == size) {
			return (base & (uintptr_t)(p - 1u)) == 0;
		}
	}
	return false;
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	while (n-- > 0) {
		if (!ps_region_legal(grant[n].base, grant[n].size)) {
			return false;
		}
		for (int k = 0; k < m; k++) {
			bool clash = keep[k].base >= grant[n].base
				? keep[k].base - grant[n].base < grant[n].size
				: grant[n].base - keep[k].base < keep[k].size;

			if (clash) {
				return false;
			}
		}
	}
	return true;
}

enum ps_kind ps_classify(unsigned int reason)
{
	static const enum ps_kind low[] = { PS_OTHER, PS_OTHER, PS_STACK, PS_OBJECT };

	if (reason < 4u) {
		return low[reason];
	}
	return reason >= 16u && reason <= 21u ? PS_MEMORY : PS_OTHER;
}

uint32_t ps_after_fault(struct ps_health *h, uint32_t now_ms)
{
#if PS_LEVEL == 2
	uint8_t kept = 0;

	for (uint8_t i = 0; i < h->n; i++) {
		if (now_ms - h->at_ms[i] <= PS_QUAR_WINDOW_MS) {
			h->at_ms[kept++] = h->at_ms[i];
		}
	}
	if (kept == PS_QUAR_N) {
		/* only after a quarantine that was not released */
		h->at_ms[0] = h->at_ms[1];
		h->at_ms[1] = h->at_ms[2];
		kept--;
	}
	h->at_ms[kept++] = now_ms;
	h->n = kept;
	return kept == PS_QUAR_N ? PS_QUARANTINE : 120u;
#else
	(void)h;
	(void)now_ms;
	return 0u;
#endif
}

void ps_release(struct ps_health *h)
{
	*h = (struct ps_health){ 0 };
}
