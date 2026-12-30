/* Smoke: working pure functions (not the reference). */
#include "ps_pure.h"

uint32_t ps_region_size(uint32_t len)
{
	uint32_t size = 32;

	while (size < len) {
		size *= 2;
	}
	return size;
}

bool ps_region_legal(uintptr_t base, uint32_t size)
{
	return size >= 32 && (size & (size - 1)) == 0 && base % size == 0;
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	for (int i = 0; i < n; i++) {
		if (!ps_region_legal(grant[i].base, grant[i].size)) {
			return false;
		}
		for (int j = 0; j < m; j++) {
			if (grant[i].base < keep[j].base + keep[j].size &&
			    keep[j].base < grant[i].base + grant[i].size) {
				return false;
			}
		}
	}
	return true;
}

enum ps_kind ps_classify(unsigned int reason)
{
	if (reason >= 16 && reason <= 21) {
		return PS_MEMORY;
	}
	return reason == 3 ? PS_OBJECT : reason == 2 ? PS_STACK : PS_OTHER;
}

uint32_t ps_after_fault(struct ps_health *h, uint32_t now_ms)
{
	uint8_t kept = 0;

	for (uint8_t i = 0; i < h->n; i++) {
		if (now_ms - h->at_ms[i] <= PS_QUAR_WINDOW_MS) {
			h->at_ms[kept++] = h->at_ms[i];
		}
	}
	if (kept == PS_QUAR_N) {
		kept--;
	}
	h->at_ms[kept++] = now_ms;
	h->n = kept;
#if defined(PS_LEVEL) && PS_LEVEL == 2
	return kept >= PS_QUAR_N ? PS_QUARANTINE : 80; /* ms of back-off */
#else
	return kept >= PS_QUAR_N ? PS_QUARANTINE : 10;
#endif
}

void ps_release(struct ps_health *h)
{
	h->n = 0;
}
