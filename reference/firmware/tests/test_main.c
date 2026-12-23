#include "test_common.h"

int tests_run = 0;
int tests_failed = 0;

int main(void)
{
	run_sample_tests();
	printf("%s: %d checks, %d failed\n", tests_failed ? "FAIL" : "PASS",
	       tests_run, tests_failed);
	return tests_failed ? 1 : 0;
}
