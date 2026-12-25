/* A few samples of what the grader's host suite asks. Add your own. */
#include <stdio.h>

#include "vault.h"

static int failed;

static void expect(const char *what, bool got, bool want)
{
	if (got != want) {
		printf("FAIL %s: got %d, expected %d\n", what, got, want);
		failed++;
	}
}

int main(void)
{
	const uint8_t a[PIN_DIGITS] = {4, 0, 7, 1, 1, 9}, b[PIN_DIGITS] = {4, 0, 7, 1, 1, 8};
	struct policy p;

	expect("a PIN equals itself", pin_equal(a, a), true);
	expect("the last digit counts", pin_equal(a, b), false);

	policy_boot(&p, 0, 5);
	for (int i = 1; i <= 4; i++) {
		policy_wrong(&p, 1000 * i);
	}
	expect("four wrong entries do not lock", policy_locked(&p, 4001), false);
	policy_wrong(&p, 5000);
	expect("the fifth does", policy_locked(&p, 5001), true);
	expect("still locked after 29.999 s", policy_locked(&p, 34999), true);
	expect("open again after 30 s", policy_locked(&p, 35000), false);

	printf("%s\n", failed ? "some samples failed" : "all samples passed");
	return failed != 0;
}
