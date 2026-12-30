/* PartiSafe sample host suite: known answers for the pure functions of ps_pure.h.
 * The grader's suite asks the same functions with other values.
 * Build and run with firmware/tests/run.sh [FILE.c] [-DPS_LEVEL=2].
 */
#include "ps_pure.h"

#include <stdio.h>

#ifndef PS_LEVEL
#define PS_LEVEL 1
#endif

static int passed, failed;

static void result(const char *name, int ok, const char *want, unsigned long got)
{
	if (ok) {
		passed++;
		printf("ok %s\n", name);
	} else {
		failed++;
		printf("FAIL %s: expected %s, got %lu\n", name, want, got);
	}
}

static void size_is(const char *name, uint32_t len, uint32_t want, const char *text)
{
	uint32_t got = ps_region_size(len);

	result(name, got == want, text, got);
}

static void legal_is(const char *name, uintptr_t base, uint32_t size, bool want)
{
	bool got = ps_region_legal(base, size);

	result(name, got == want, want ? "true" : "false", got);
}

static void layout_is(const char *name, const struct ps_region *grant, int n,
		      const struct ps_region *keep, int m, bool want)
{
	bool got = ps_layout_ok(grant, n, keep, m);

	result(name, got == want, want ? "true" : "false", got);
}

static void kind_is(const char *name, unsigned int reason, enum ps_kind want, const char *text)
{
	enum ps_kind got = ps_classify(reason);

	result(name, got == want, text, (unsigned long)got);
}

/* A fault that must get a wait: 0..100 ms at level 1, 40..200 ms at level 2. */
static void waits(const char *name, struct ps_health *h, uint32_t now_ms)
{
	uint32_t got = ps_after_fault(h, now_ms);

	if (PS_LEVEL == 2) {
		result(name, got >= 40 && got <= 200, "a wait of 40..200 ms", got);
	} else {
		result(name, got <= 100, "a wait of 0..100 ms", got);
	}
}

#if PS_LEVEL == 2
static void quarantines(const char *name, struct ps_health *h, uint32_t now_ms)
{
	uint32_t got = ps_after_fault(h, now_ms);

	result(name, got == PS_QUARANTINE, "PS_QUARANTINE", got);
}
#endif

static void sizes(void)
{
	size_is("size_33", 33, 64, "64");
	size_is("size_100", 100, 128, "128");
	size_is("size_200", 200, 256, "256");
	size_is("size_257", 257, 512, "512");
	size_is("size_1", 1, 32, "32");
	size_is("size_65", 65, 128, "128");
}

static void legality(void)
{
	legal_is("legal_128_at_40", 0x20000040, 128, false);
	legal_is("legal_128_at_80", 0x20000080, 128, true);
	legal_is("legal_1024_at_200", 0x20000200, 1024, false);
	legal_is("legal_16", 0x20000000, 16, false);
	legal_is("legal_48", 0x20000000, 48, false);
}

static void layouts(void)
{
	static const struct ps_region grant = { 0x20002000, 256 };
	static const struct ps_region unaligned = { 0x20002040, 256 };
	static const struct ps_region far = { 0x20006000, 4 };
	static const struct ps_region inside = { 0x20002080, 4 };
	static const struct ps_region next = { 0x20002100, 64 };

	layout_is("layout_clear", &grant, 1, &far, 1, true);
	layout_is("layout_kept_inside", &grant, 1, &inside, 1, false);
	layout_is("layout_touching", &grant, 1, &next, 1, true);
	layout_is("layout_illegal_grant", &unaligned, 1, &far, 1, false);
	layout_is("layout_nothing_kept", &grant, 1, &far, 0, true);
}

static void kinds(void)
{
	kind_is("classify_13", 0x13, PS_MEMORY, "PS_MEMORY (0)");
	kind_is("classify_3", 3, PS_OBJECT, "PS_OBJECT (1)");
	kind_is("classify_2", 2, PS_STACK, "PS_STACK (2)");
	kind_is("classify_4", 4, PS_OTHER, "PS_OTHER (3)");
	kind_is("classify_16", 16, PS_MEMORY, "PS_MEMORY (0)");
	kind_is("classify_21", 21, PS_MEMORY, "PS_MEMORY (0)");
	kind_is("classify_22", 22, PS_OTHER, "PS_OTHER (3)");
}

static void faults(void)
{
	struct ps_health a = { 0 }, b = { 0 };

	waits("fault_a_at_0", &a, 0);
	waits("fault_a_at_400", &a, 400);
#if PS_LEVEL == 2
	quarantines("fault_a_at_800", &a, 800);
#else
	waits("fault_a_at_800", &a, 800);
#endif
	waits("fault_b_at_0", &b, 0);
	waits("fault_b_at_400", &b, 400);
	waits("fault_b_at_1600", &b, 1600);
#if PS_LEVEL == 2
	struct ps_health c = { 0 }, d = { 0 };

	waits("fault_c_at_0", &c, 0);
	waits("fault_c_at_500", &c, 500);
	quarantines("fault_c_at_1000", &c, 1000);
	ps_release(&c);
	waits("fault_c_at_1100_after_release", &c, 1100);

	waits("fault_d_at_0", &d, 0);
	waits("fault_d_at_900", &d, 900);
	waits("fault_d_at_1800", &d, 1800);
	quarantines("fault_d_at_1900", &d, 1900);
#endif
}

int main(void)
{
	sizes();
	legality();
	layouts();
	kinds();
	faults();
	printf("%d cases, %d passed, %d failed\n", passed + failed, passed, failed);
	return failed == 0 ? 0 : 1;
}
