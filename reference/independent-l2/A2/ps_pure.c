/* The pure functions of ps_pure.h. */
#include "ps_pure.h"

#define REGION_MIN 32
#define BACKOFF_MS 100

uint32_t ps_region_size(uint32_t len)
{
	uint32_t size = REGION_MIN;

	while (size < len && size < 0x80000000u) {
		size <<= 1;
	}
	return size;
}

bool ps_region_legal(uintptr_t base, uint32_t size)
{
	if (size < REGION_MIN || (size & (size - 1)) != 0) {
		return false;
	}
	return (base & (uintptr_t)(size - 1)) == 0;
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	for (int i = 0; i < n; i++) {
		if (!ps_region_legal(grant[i].base, grant[i].size)) {
			return false;
		}
		uint64_t gs = grant[i].base;
		uint64_t ge = gs + grant[i].size;

		for (int j = 0; j < m; j++) {
			uint64_t ks = keep[j].base;
			uint64_t ke = ks + keep[j].size;

			if (gs < ke && ks < ge) {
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
	if (reason == 3) {
		return PS_OBJECT;
	}
	if (reason == 2) {
		return PS_STACK;
	}
	return PS_OTHER;
}

uint32_t ps_after_fault(struct ps_health *h, uint32_t now_ms)
{
	bool quarantine = false;

	if (h->n >= 2) {
		uint32_t oldest = (h->n == 2) ? h->at_ms[0] : h->at_ms[1];

		quarantine = (uint32_t)(now_ms - oldest) <= PS_QUAR_WINDOW_MS;
	}
	if (h->n < PS_QUAR_N) {
		h->at_ms[h->n++] = now_ms;
	} else {
		h->at_ms[0] = h->at_ms[1];
		h->at_ms[1] = h->at_ms[2];
		h->at_ms[2] = now_ms;
	}
	return quarantine ? PS_QUARANTINE : BACKOFF_MS;
}

void ps_release(struct ps_health *h)
{
	for (int i = 0; i < PS_QUAR_N; i++) {
		h->at_ms[i] = 0;
	}
	h->n = 0;
}
