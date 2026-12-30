/* The pure functions of ps_pure.h. */
#include "ps_pure.h"

/* The MPU's smallest region; every other one is a power of two above it. */
#define REGION_MIN 32
/* The rest before the plugin is started again. */
#define BACKOFF_MS 80

uint32_t ps_region_size(uint32_t len)
{
	uint32_t size = REGION_MIN;

	while (size < len) {
		size *= 2;
	}
	return size;
}

bool ps_region_legal(uintptr_t base, uint32_t size)
{
	/* a power of two has one bit set, and the MPU wants the base on a multiple of it */
	return size >= REGION_MIN && (size & (size - 1)) == 0 && (base & (size - 1)) == 0;
}

/* Two ranges share a byte when the higher one starts inside the lower one. Subtracting the
 * bases cannot wrap, adding a base and a size can.
 */
static bool overlaps(const struct ps_region *a, const struct ps_region *b)
{
	if (a->base < b->base) {
		return b->base - a->base < a->size;
	}
	return a->base - b->base < b->size;
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	for (int i = 0; i < n; i++) {
		if (!ps_region_legal(grant[i].base, grant[i].size)) {
			return false;
		}
		for (int j = 0; j < m; j++) {
			if (overlaps(&grant[i], &keep[j])) {
				return false;
			}
		}
	}
	return true;
}

enum ps_kind ps_classify(unsigned int reason)
{
	/* 16..21 are the ARM memory management reasons; an oops is a refused system call */
	if (reason >= 16 && reason <= 21) {
		return PS_MEMORY;
	}
	switch (reason) {
	case 3:
		return PS_OBJECT;
	case 2:
		return PS_STACK;
	default:
		return PS_OTHER;
	}
}

uint32_t ps_after_fault(struct ps_health *h, uint32_t now_ms)
{
	/* keep the last PS_QUAR_N faults, oldest first */
	if (h->n == PS_QUAR_N) {
		for (int i = 1; i < PS_QUAR_N; i++) {
			h->at_ms[i - 1] = h->at_ms[i];
		}
		h->n--;
	}
	h->at_ms[h->n++] = now_ms;
	if (h->n == PS_QUAR_N && now_ms - h->at_ms[0] <= PS_QUAR_WINDOW_MS) {
		return PS_QUARANTINE;
	}
	return BACKOFF_MS;
}

void ps_release(struct ps_health *h)
{
	h->n = 0;
}
