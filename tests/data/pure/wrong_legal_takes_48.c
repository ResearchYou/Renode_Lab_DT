/* WRONG: right_backoff.c with no power-of-two test, so 48 is legal (the layout keeps a right one). */
#include "ps_pure.h"

static bool right_legal(uintptr_t base, uint32_t size)
{
	return size >= 32 && (size & (size - 1)) == 0 && base % size == 0;
}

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
	return size >= 32 && base % size == 0;
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	for (const struct ps_region *g = grant; g < grant + n; g++) {
		if (!right_legal(g->base, g->size)) {
			return false;
		}
		for (const struct ps_region *k = keep; k < keep + m; k++) {
			uintptr_t lo = g->base > k->base ? g->base : k->base;
			uintptr_t g_end = g->base + g->size;
			uintptr_t k_end = k->base + k->size;
			uintptr_t hi = g_end < k_end ? g_end : k_end;

			if (lo < hi) {
				return false;
			}
		}
	}
	return true;
}

enum ps_kind ps_classify(unsigned int reason)
{
	enum ps_kind kind = PS_OTHER;

	if (reason >= 16 && reason <= 21) {
		kind = PS_MEMORY;
	} else if (reason == 3) {
		kind = PS_OBJECT;
	} else if (reason == 2) {
		kind = PS_STACK;
	}
	return kind;
}

uint32_t ps_after_fault(struct ps_health *h, uint32_t now_ms)
{
#if PS_LEVEL == 2
	int recent = 1;

	/* at_ms[0] is the newest fault before this one, at_ms[1] the one before it */
	for (int i = 0; i < h->n && i < PS_QUAR_N - 1; i++) {
		if (now_ms - h->at_ms[i] <= PS_QUAR_WINDOW_MS) {
			recent++;
		}
	}
	h->at_ms[1] = h->at_ms[0];
	h->at_ms[0] = now_ms;
	if (h->n < PS_QUAR_N) {
		h->n++;
	}
	if (recent >= PS_QUAR_N) {
		return PS_QUARANTINE;
	}
	return 40u << (recent - 1);
#else
	(void)h;
	(void)now_ms;
	return 40u;
#endif
}

void ps_release(struct ps_health *h)
{
	h->n = 0;
}
