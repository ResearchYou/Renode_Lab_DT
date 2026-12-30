/* WRONG: right_table.c with a window that starts at its first fault and does not slide. */
#include "ps_pure.h"

static const uint32_t sizes[] = {
	32, 64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536,
	131072, 262144, 524288, 1048576,
};
#define N_SIZES ((int)(sizeof(sizes) / sizeof(sizes[0])))

uint32_t ps_region_size(uint32_t len)
{
	int i = 0;

	while (i < N_SIZES - 1 && sizes[i] < len) {
		i++;
	}
	return sizes[i];
}

bool ps_region_legal(uintptr_t base, uint32_t size)
{
	for (int i = 0; i < N_SIZES; i++) {
		if (sizes[i] == size) {
			return base % size == 0;
		}
	}
	return false;
}

static bool apart(const struct ps_region *a, const struct ps_region *b)
{
	return a->base + a->size <= b->base || b->base + b->size <= a->base;
}

bool ps_layout_ok(const struct ps_region *grant, int n, const struct ps_region *keep, int m)
{
	bool ok = true;

	for (int i = 0; i < n; i++) {
		ok = ok && ps_region_legal(grant[i].base, grant[i].size);
		for (int k = 0; k < m; k++) {
			ok = ok && apart(&grant[i], &keep[k]);
		}
	}
	return ok;
}

enum ps_kind ps_classify(unsigned int reason)
{
	switch (reason) {
	case 16: case 17: case 18: case 19: case 20: case 21:
		return PS_MEMORY;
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
#if PS_LEVEL == 2
	if (h->n == 0 || now_ms - h->at_ms[0] > PS_QUAR_WINDOW_MS) {
		h->at_ms[0] = now_ms;
		h->n = 0;
	}
	h->n++;
	if (h->n >= PS_QUAR_N) {
		return PS_QUARANTINE;
	}
	return 100u;
#else
	(void)h;
	(void)now_ms;
	return 50u;
#endif
}

void ps_release(struct ps_health *h)
{
	h->n = 0;
}
