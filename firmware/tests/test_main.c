#include "test_common.h"

int tests_pass = 0;
int tests_failed = 0;

void check_result(const char *name, int ok)
{
	if (ok) {
		tests_pass++;
		printf("PASS %s\n", name);
	} else {
		tests_failed++;
		printf("FAIL %s\n", name);
	}
}

int main(void)
{
	run_sample_tests();
	printf("SUMMARY pass=%d fail=%d\n", tests_pass, tests_failed);
	return tests_failed ? 1 : 0;
}