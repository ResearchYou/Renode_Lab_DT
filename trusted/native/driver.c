/* The host suite's calls. No expected value here: the participant's code can read this file. */
#include "labkit_producer.h"

#include "ps_pure.h"

#define GRANTS 4
#define KEEPS 6

static struct ps_health health; /* zero when the process starts; kept between calls, never read */

static void size_of(const lk_args *in)
{
	lk_ret_u64(ps_region_size((uint32_t)lk_int(in, 0)));
}

static void legal(const lk_args *in)
{
	lk_ret_i64(ps_region_legal((uintptr_t)lk_int(in, 0), (uint32_t)lk_int(in, 1)) ? 1 : 0);
}

/* n, m, then n grants and m kept ranges as base and size */
static void layout(const lk_args *in)
{
	struct ps_region grant[GRANTS] = { 0 }, keep[KEEPS] = { 0 };
	int n = (int)lk_int(in, 0), m = (int)lk_int(in, 1), a = 2;

	if (n < 0 || n > GRANTS || m < 0 || m > KEEPS) {
		lk_die("too many regions");
	}
	for (int i = 0; i < n; i++, a += 2) {
		grant[i].base = (uintptr_t)lk_int(in, a);
		grant[i].size = (uint32_t)lk_int(in, a + 1);
	}
	for (int i = 0; i < m; i++, a += 2) {
		keep[i].base = (uintptr_t)lk_int(in, a);
		keep[i].size = (uint32_t)lk_int(in, a + 1);
	}
	lk_ret_i64(ps_layout_ok(grant, n, keep, m) ? 1 : 0);
}

static void classify(const lk_args *in)
{
	lk_ret_i64((int64_t)ps_classify((unsigned int)lk_int(in, 0)));
}

static void after_fault(const lk_args *in)
{
	lk_ret_u64(ps_after_fault(&health, (uint32_t)lk_int(in, 0)));
}

static void release(const lk_args *in)
{
	(void)in;
	ps_release(&health);
}

static const lk_call calls[] = {
	{"size", size_of}, {"legal", legal}, {"layout", layout},
	{"classify", classify}, {"after_fault", after_fault}, {"release", release},
};

int main(void)
{
	return lk_serve(calls, sizeof calls / sizeof calls[0]);
}
