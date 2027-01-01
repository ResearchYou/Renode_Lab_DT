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

void check_value(const char *name, int ok, float measured, const char *unit, const char *limit)
{
	if (ok) {
		tests_pass++;
	} else {
		tests_failed++;
	}
	if (unit != NULL && unit[0] != '\0') {
		printf("%s  %s: %.4g %s, limit %s\n", ok ? "PASS" : "FAIL", name, measured, unit, limit);
	} else {
		printf("%s  %s: %.4g, limit %s\n", ok ? "PASS" : "FAIL", name, measured, limit);
	}
}

int main(void)
{
	run_sample_tests();
	printf("SUMMARY pass=%d fail=%d\n", tests_pass, tests_failed);
	return tests_failed ? 1 : 0;
}