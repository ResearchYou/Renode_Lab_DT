#include "test_common.h"

int tests_run = 0;
int tests_failed = 0;

int main(void)
{
	run_fusion_tests();
	run_control_tests();
	run_health_tests();
	printf("%s: %d checks, %d failed\n", tests_failed ? "FAIL" : "PASS",
	       tests_run, tests_failed);
	return tests_failed ? 1 : 0;
}