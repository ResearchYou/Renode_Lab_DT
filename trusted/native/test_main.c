#include "test_common.h"

#include <string.h>

int tests_run = 0;
int tests_failed = 0;

int main(int argc, char **argv)
{
	const char *nonce = (argc == 2) ? argv[1] : "";

	run_fusion_tests();
	run_control_tests();
	run_health_tests();
	printf("SUMMARY nonce=%s pass=%d fail=%d\n", nonce,
	       tests_run - tests_failed, tests_failed);
	printf("%s: %d checks, %d failed\n", tests_failed ? "FAIL" : "PASS",
	       tests_run, tests_failed);
	return tests_failed ? 1 : 0;
}
