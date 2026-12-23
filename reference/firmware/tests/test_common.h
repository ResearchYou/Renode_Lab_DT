#ifndef QUAD_TEST_COMMON_H
#define QUAD_TEST_COMMON_H

#include <math.h>
#include <stdio.h>

extern int tests_run;
extern int tests_failed;

#define CHECK(cond, msg)                                                      \
	do {                                                                  \
		tests_run++;                                                  \
		if (!(cond)) {                                                \
			tests_failed++;                                       \
			printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, (msg)); \
		}                                                             \
	} while (0)

static inline int nearf(float a, float b, float tol)
{
	return fabsf(a - b) <= tol;
}

void run_fusion_tests(void);
void run_control_tests(void);
void run_health_tests(void);

#endif