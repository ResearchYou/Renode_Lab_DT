/* The pure functions of ps_pure.h. */
#include "ps_pure.h"

/* The MPU's smallest region; every other one is a power of two above it. */
#define REGION_MIN 32
/* A short rest before the plugin is started again. */
#define RESTART_MS 10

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
	/* TODO(level 2): keep the fault times, quarantine at the third in the window, back off */
	/* this level never gives up on the plugin, so no history is kept */
	(void)h;
	(void)now_ms;
	return RESTART_MS;
}

void ps_release(struct ps_health *h)
{
	/* TODO(level 2): forget the faults */
	(void)h;
}
