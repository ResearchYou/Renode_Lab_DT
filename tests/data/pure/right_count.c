/* Accepted design: n counts the faults since the last release; only two times are kept. */
#include "ps_pure.h"

uint32_t ps_region_size(uint32_t len)
{
	uint32_t v = (len < 32u ? 32u : len) - 1u;

	v |= v >> 1;
	v |= v >> 2;
	v |= v >> 4;
	v |= v >> 8;
	v |= v >> 16;
	return v + 1u;
}

bool ps_region_legal(uintptr_t base, uint32_t size)
{
	if (size < 32u || __builtin_popcount(size) != 1) {
		return false;
	}
	return (base / size) * size == base;
}

static bool hits(const struct ps_region *g, const struct ps_region *keep, int m)
{
	if (m == 0) {
		return false;
	}
	if (g->base <= keep->base + (keep->size - 1u) && keep->base <= g->base + (g->size - 1u)) {
		return true;
	}
	return hits(g, keep + 1, m - 1);
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	if (n == 0) {
		return true;
	}
	return ps_region_legal(grant->base, grant->size) && !hits(grant, keep, m) &&
	       ps_layout_ok(grant + 1, n - 1, keep, m);
}

enum ps_kind ps_classify(unsigned int reason)
{
	if (reason == 2u) {
		return PS_STACK;
	}
	if (reason == 3u) {
		return PS_OBJECT;
	}
	return (reason > 15u && reason < 22u) ? PS_MEMORY : PS_OTHER;
}

uint32_t ps_after_fault(struct ps_health *h, uint32_t now_ms)
{
#if PS_LEVEL == 2
	/* at_ms[0]: the fault before last; at_ms[1]: the last one */
	bool quarantine = h->n >= 2 && now_ms - h->at_ms[0] <= PS_QUAR_WINDOW_MS;

	h->at_ms[0] = h->at_ms[1];
	h->at_ms[1] = now_ms;
	if (h->n < UINT8_MAX) {
		h->n++;
	}
	return quarantine ? PS_QUARANTINE : 200u;
#else
	(void)h;
	(void)now_ms;
	return 100u;
#endif
}

void ps_release(struct ps_health *h)
{
	h->n = 0;
}
